"""Shared helpers for the seed package: reporting, idempotent creation, private PDF files, dates, contacts."""
from __future__ import annotations

import hashlib
import re
import traceback
from contextlib import contextmanager
from datetime import datetime, timedelta

import frappe
from frappe.utils import add_days, getdate, nowdate

PASSWORD = "Sahyadri@Dsa#2026"
DOMAIN_E1 = "sahyadrifinserv.example"


class Report:
	def __init__(self):
		self.created, self.skipped, self.failures, self.notes = {}, {}, [], []

	def made(self, dt, n=1):
		self.created[dt] = self.created.get(dt, 0) + n

	def skip(self, dt, n=1):
		self.skipped[dt] = self.skipped.get(dt, 0) + n

	def fail(self, label, exc):
		self.failures.append((label, f"{type(exc).__name__}: {str(exc)[:400]}"))

	def note(self, msg):
		self.notes.append(msg)


REPORT = Report()
_SP = [0]


def reset_report():
	global REPORT
	REPORT = Report()
	import dsa_loan_management.seed.core as me
	me.REPORT = REPORT
	return REPORT


@contextmanager
def guarded(label):
	"""Run a block inside a savepoint; on any error roll the block back, record it and carry on."""
	_SP[0] += 1
	sp = f"seed_sp_{_SP[0]}"
	created_before = REPORT.created.copy()
	skipped_before = REPORT.skipped.copy()
	notes_before = len(REPORT.notes)
	frappe.db.savepoint(sp)
	try:
		yield
	except Exception as e:  # noqa: BLE001 - the seeder must keep going and report
		trace = traceback.format_exc()
		frappe.db.rollback(save_point=sp)
		REPORT.created = created_before
		REPORT.skipped = skipped_before
		del REPORT.notes[notes_before:]
		REPORT.fail(label, e)
		frappe.log_error(message=trace, title=f"DSA seed: {label}"[:140])


def make(doctype, values, key=None):
	"""Insert unless `key` (a name or filters dict) already matches. Returns the document name."""
	if key is not None:
		existing = frappe.db.get_value(doctype, key, "name")
		if existing:
			REPORT.skip(doctype)
			return existing
	doc = frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)
	REPORT.made(doctype)
	return doc.name


# ------------------------------------------------------------------ dates
def today():
	return getdate(nowdate())


def ago(days):
	return str(add_days(nowdate(), -int(days)))


def ago_dt(days, hour=11, minute=0):
	d = getdate(add_days(nowdate(), -int(days)))
	return datetime(d.year, d.month, d.day, hour, minute, 0)


def clamp_dt(dt):
	return min(dt, datetime.now() - timedelta(minutes=5))


def backdate(doctype, filters, when):
	when = clamp_dt(when)
	frappe.db.set_value(doctype, filters, {"creation": when, "modified": when}, update_modified=False)


def setv(doctype, name_or_filters, values: dict):
	frappe.db.set_value(doctype, name_or_filters, values, update_modified=False)


# ------------------------------------------------------------------ deterministic synthetic identifiers
_USED = set()


def _h(seed: str) -> int:
	return int(hashlib.md5(seed.encode()).hexdigest(), 16)


def mobile(seed: str) -> str:
	n = _h("mob:" + seed)
	while True:
		m = str(6 + n % 4) + str((n // 7) % 10**9).zfill(9)
		if m not in _USED:
			_USED.add(m)
			return m
		n += 1


def pan(first: str, last: str, seed: str) -> str:
	"""Syntactically valid synthetic PAN: AAAP + surname initial + 4 digits + check letter."""
	n = _h("pan:" + seed)
	letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
	a = "".join(letters[(n >> (5 * i)) % len(letters)] for i in range(3))
	return f"{a}P{last[0].upper()}{str(n % 9000 + 1000)}{letters[(n >> 20) % len(letters)]}"


def digits(seed: str, n: int) -> str:
	return str(_h("dig:" + seed) % 10**n).zfill(n)


# ------------------------------------------------------------------ files
def _clean(s):
	return (s or "").replace("\u2013", "-").replace("\u2014", "-").replace("\u20b9", "Rs.").replace("\u2019", "'")


def pdf_bytes(title, lines):
	esc = lambda s: _clean(s).replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
	c = ["BT", "/F1 15 Tf", "56 790 Td", f"({esc(title)}) Tj", "/F1 10 Tf", "0 -30 Td", "15 TL"]
	for ln in lines:
		c += [f"({esc(ln)}) Tj", "T*"]
	c.append("ET")
	stream = "\n".join(c).encode("latin-1", "replace")
	objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
			b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
			b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
			b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
	out, offs = bytearray(b"%PDF-1.4\n"), []
	for i, o in enumerate(objs, 1):
		offs.append(len(out))
		out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
	xref = len(out)
	out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
	for o in offs:
		out += b"%010d 00000 n \n" % o
	out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
	return bytes(out)


def private_file(file_name, title, lines):
	"""Create a PRIVATE File record with a small, valid PDF. Returns its file_url."""
	safe = re.sub(r"[^A-Za-z0-9._-]+", "_", file_name)
	f = frappe.get_doc({"doctype": "File", "file_name": safe, "is_private": 1,
						"content": pdf_bytes(title, lines)}).insert(ignore_permissions=True)
	REPORT.made("File")
	return f.file_url


def fix_attachment(doctype, name, field):
	"""Make sure the private File behind an Attach field is attached to the document (download permission follows it)."""
	url = frappe.db.get_value(doctype, name, field)
	if not url or frappe.db.exists("File", {"file_url": url, "attached_to_doctype": doctype, "attached_to_name": name}):
		return
	loose = frappe.db.get_value("File", {"file_url": url, "attached_to_name": ("is", "not set")}, "name")
	if loose:
		setv("File", loose, {"attached_to_doctype": doctype, "attached_to_name": name, "attached_to_field": field})


# ------------------------------------------------------------------ master links used everywhere
def ensure_link(doctype, name_field, value, extra=None):
	if frappe.db.exists(doctype, value):
		return value
	frappe.get_doc({"doctype": doctype, name_field: value, **(extra or {})}).insert(ignore_permissions=True)
	REPORT.made(doctype)
	return value


def make_contact(first, last, mobile_no=None, email=None, designation=None, company_name=None):
	if email:
		hit = frappe.db.get_value("Contact Email", {"email_id": email, "parenttype": "Contact"}, "parent")
		if hit:
			return hit
	doc = frappe.get_doc({
		"doctype": "Contact", "first_name": first, "last_name": last or None, "designation": designation,
		"company_name": company_name,
		"email_ids": [{"email_id": email, "is_primary": 1}] if email else [],
		"phone_nos": [{"phone": mobile_no, "is_primary_mobile_no": 1}] if mobile_no else []}).insert(ignore_permissions=True)
	REPORT.made("Contact")
	return doc.name


def default_company():
	return (frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name"))
