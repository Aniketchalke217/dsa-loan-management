"""Customer creation / linking and duplicate prevention.

Identity (mobile, email, PAN) is registered in `DSA Customer Identity`, whose primary key is the identity itself, so
uniqueness is enforced by the DATABASE for every creation path (API, CRM lead conversion, manual Customer form,
Contact edits). PAN is stored only as a keyed HMAC. Policy decision (needs business confirmation): one mobile / email /
PAN identifies one customer system-wide.
"""
from __future__ import annotations

import hashlib
import hmac
import re

import frappe
from frappe import _


class DuplicateCustomerError(frappe.ValidationError):
	pass


def normalize_mobile(v):
	digits = re.sub(r"\D", "", v or "")
	return digits[-10:] if len(digits) >= 10 else digits


def normalize_email(v):
	return (v or "").strip().lower()


def normalize_pan(v):
	return re.sub(r"\s", "", (v or "")).upper()


def validate_pan(pan):
	if pan and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan):
		frappe.throw(_("Invalid PAN format."), frappe.ValidationError)


def hash_pan(pan: str) -> str:
	from frappe.utils.password import get_encryption_key
	return hmac.new(get_encryption_key().encode(), normalize_pan(pan).encode(), hashlib.sha256).hexdigest()


def identity_keys(mobile=None, email=None, pan=None) -> list[tuple[str, str]]:
	keys = []
	if normalize_mobile(mobile) and len(normalize_mobile(mobile)) == 10:
		keys.append(("Mobile", "M:" + normalize_mobile(mobile)))
	if normalize_email(email):
		keys.append(("Email", "E:" + normalize_email(email)))
	if normalize_pan(pan):
		keys.append(("PAN", "P:" + hash_pan(pan)))
	return keys


def find_duplicates(mobile_no=None, pan_number=None, email_id=None, exclude_customer=None) -> list[dict]:
	found: dict[str, set] = {}
	for typ, key in identity_keys(mobile_no, email_id, pan_number):
		row = frappe.db.get_value("DSA Customer Identity", key, "customer")
		if row and row != exclude_customer:
			found.setdefault(row, set()).add(typ.lower())
	return [dict(customer=c, matched_on=sorted(m), relationship_owner=frappe.db.get_value(
		"Customer", c, "dsa_customer_relationship_owner")) for c, m in found.items()]


def register_identities(customer: str, keys) -> None:
	"""Idempotent per customer; raises DuplicateCustomerError if another customer already owns an identity."""
	for typ, key in keys:
		owner = frappe.db.get_value("DSA Customer Identity", key, "customer")
		if owner == customer:
			continue
		if owner:
			raise DuplicateCustomerError(_("A customer with the same {0} already exists.").format(typ))
		try:
			frappe.get_doc({"doctype": "DSA Customer Identity", "identity_key": key, "identity_type": typ,
							"customer": customer}).insert(ignore_permissions=True)
		except frappe.DuplicateEntryError:
			raise DuplicateCustomerError(_("A customer with the same {0} already exists.").format(typ)) from None


def _drop_stale_identities(customer: str, keep_keys: set[str]) -> None:
	for name in frappe.get_all("DSA Customer Identity", filters={"customer": customer}, pluck="name"):
		if name not in keep_keys:
			frappe.delete_doc("DSA Customer Identity", name, ignore_permissions=True, force=True)


def get_or_create_customer(full_name, mobile_no=None, email_id=None, pan_number=None, ownership: dict | None = None,
						   origin: dict | None = None) -> str:
	"""Link an existing in-scope customer or create one. A match owned by another organisation is rejected without
	disclosing anything about it."""
	ownership = ownership or {}
	pan = normalize_pan(pan_number)
	validate_pan(pan)
	keys = identity_keys(mobile_no, email_id, pan)
	if not keys:
		frappe.throw(_("A valid 10-digit mobile, email or PAN is required to identify the customer."), frappe.ValidationError)
	owner = ownership.get("relationship_owner")
	dups = find_duplicates(mobile_no, pan, email_id)
	same = [d for d in dups if d["relationship_owner"] in (owner, None, "")]
	if same:
		if len({d["customer"] for d in dups}) > 1:
			raise DuplicateCustomerError(_("The supplied identifiers match more than one existing customer. Contact a DSA Admin."))
		return same[0]["customer"]
	if dups and frappe.db.get_single_value("DSA Settings", "block_cross_org_duplicates") != 0:
		raise DuplicateCustomerError(_("This customer already exists in another organization. Contact a DSA Admin to resolve ownership."))
	sp = "dsa_cust_create"
	frappe.db.savepoint(sp)
	try:
		name = _create_customer(full_name, normalize_mobile(mobile_no), normalize_email(email_id), pan, ownership, origin or {})
		return name
	except DuplicateCustomerError:
		frappe.db.rollback(save_point=sp)  # lost a race: the other transaction's customer wins
		again = find_duplicates(mobile_no, pan, email_id)
		if again and again[0]["relationship_owner"] in (owner, None, ""):
			return again[0]["customer"]
		raise


def _create_customer(full_name, mobile, email, pan, ownership, origin) -> str:
	defaults = frappe.get_cached_doc("Selling Settings") if frappe.db.exists("DocType", "Selling Settings") else None
	doc = frappe.get_doc({
		"doctype": "Customer", "customer_name": full_name, "customer_type": "Individual",
		"customer_group": (defaults and defaults.customer_group) or frappe.db.get_value("Customer Group", {"is_group": 0}, "name"),
		"territory": (defaults and defaults.territory) or frappe.db.get_value("Territory", {"is_group": 0}, "name"),
		"dsa_customer_relationship_owner": ownership.get("relationship_owner"),
		"dsa_mobile_normalized": mobile or None, "dsa_email_normalized": email or None,
		"dsa_pan_hash": hash_pan(pan) if pan else None, "dsa_pan_masked": ("XXXXXX" + pan[-4:]) if pan else None,
		**{k: v for k, v in origin.items() if k.startswith("dsa_")},
	})
	doc.insert(ignore_permissions=True)  # validate/after_insert hooks register identities
	if mobile or email:
		frappe.get_doc({"doctype": "Contact", "first_name": full_name,
						"phone_nos": [{"phone": mobile, "is_primary_mobile_no": 1}] if mobile else [],
						"email_ids": [{"email_id": email, "is_primary": 1}] if email else [],
						"links": [{"link_doctype": "Customer", "link_name": doc.name}]}).insert(ignore_permissions=True)
	return doc.name


# ---- doc_events (every creation path) ------------------------------------------------------------------
def _doc_keys(doc):
	mobile = doc.get("dsa_mobile_normalized") or doc.get("mobile_no")
	email = doc.get("dsa_email_normalized") or doc.get("email_id")
	pan = doc.get("pan") or None
	keys = identity_keys(mobile, email, pan)
	if doc.get("dsa_pan_hash"):
		keys.append(("PAN", "P:" + doc.dsa_pan_hash))
	return list(dict.fromkeys(keys))


def customer_validate(doc, method=None):
	if doc.get("dsa_mobile_normalized"):
		doc.dsa_mobile_normalized = normalize_mobile(doc.dsa_mobile_normalized)
	if doc.get("pan") and not doc.get("dsa_pan_hash"):
		pan = normalize_pan(doc.pan); validate_pan(pan)
		doc.dsa_pan_hash, doc.dsa_pan_masked = hash_pan(pan), "XXXXXX" + pan[-4:]
	for typ, key in _doc_keys(doc):
		owner = frappe.db.get_value("DSA Customer Identity", key, "customer")
		if owner and owner != doc.name:
			frappe.throw(_("A customer with the same {0} already exists.").format(typ), DuplicateCustomerError)


def customer_after_save(doc, method=None):
	keys = _doc_keys(doc)
	register_identities(doc.name, keys)
	_drop_stale_identities(doc.name, {k for _t, k in keys})


def customer_on_trash(doc, method=None):
	_drop_stale_identities(doc.name, set())


def contact_after_save(doc, method=None):
	"""Contacts linked to a Customer feed the identity registry (covers ERPNext's own customer creation path)."""
	for link in doc.get("links") or []:
		if link.link_doctype != "Customer":
			continue
		mobile = next((p.phone for p in doc.get("phone_nos") or [] if p.is_primary_mobile_no), None) or doc.get("mobile_no")
		email = next((e.email_id for e in doc.get("email_ids") or [] if e.is_primary), None) or doc.get("email_id")
		register_identities(link.link_name, identity_keys(mobile, email, None))
