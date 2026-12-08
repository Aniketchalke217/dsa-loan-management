"""Document checklists.

Two independent layers:
  * DSA Loan Document             - application-level requirements (from the Loan Product) -> internal DSA verification.
  * DSA Lender Submission Document - one requirement record PER lender submission (from the Lender Loan Product rules).
    A physical file may be reused (`source_document` / copied `file`), but status, verification, rejection and
    resubmission are tracked per lender requirement and are never shared between lenders.
"""
from __future__ import annotations

import frappe
from frappe.utils import getdate, nowdate

from dsa_loan_management import workflow

ROLE_TABLES = (("applicants", "Applicant"), ("co_applicants", "Co-Applicant"), ("guarantors", "Guarantor"))


def effective_rules(rules, on=None):
	on = getdate(on or nowdate())
	out = []
	for r in rules:
		if not r.get("is_active", 1):
			continue
		if r.get("effective_from") and on < getdate(r.effective_from):
			continue
		if r.get("effective_to") and on > getdate(r.effective_to):
			continue
		out.append(r)
	return out


def _applies(rule, party_role, employment_type):
	if rule.applies_to not in (None, "", "All", party_role):
		return False
	return rule.employment_type in (None, "", "Any", employment_type)


def _parties(app):
	for table, role in ROLE_TABLES:
		for party in app.get(table) or []:
			yield role, party


# ---------------------------------------------------------------- application level
def generate_checklist(app_name: str) -> int:
	app = frappe.get_doc("DSA Loan Application", app_name)
	rules = effective_rules(frappe.get_doc("DSA Loan Product", app.loan_product).required_documents)
	created = 0
	for role, party in _parties(app):
		for rule in rules:
			if not _applies(rule, role, party.employment_type):
				continue
			key = {"application": app.name, "document_type": rule.document_type, "party_role": role, "party_name": party.full_name}
			existing = frappe.db.get_value("DSA Loan Document", key, ["name", "is_mandatory"], as_dict=True)
			if existing:
				if rule.is_mandatory and not existing.is_mandatory:
					frappe.db.set_value("DSA Loan Document", existing.name, "is_mandatory", 1)
				continue
			frappe.get_doc({"doctype": "DSA Loan Document", **key, "is_mandatory": rule.is_mandatory, "status": "Pending"}).insert(ignore_permissions=True)
			created += 1
	update_progress(app_name)
	return created


def update_progress(app_name: str) -> None:
	"""Recompute pending mandatory application-level documents; auto-advance/regress stages before Risk Assessment."""
	docs = frappe.get_all("DSA Loan Document", filters={"application": app_name}, fields=["status", "is_mandatory"])
	mandatory = [d for d in docs if d.is_mandatory]
	pending = [d for d in mandatory if d.status not in ("Verified", "Waived")]
	frappe.db.set_value("DSA Loan Application", app_name, "pending_mandatory_documents", len(pending), update_modified=False)
	status = frappe.db.get_value("DSA Loan Application", app_name, "status")
	if not mandatory:
		return
	uploaded_all = all(d.status in ("Uploaded", "Verified", "Waived") for d in mandatory)
	try:
		if status == "Document Collection" and uploaded_all:
			workflow.transition(app_name, "Document Verification", "All mandatory documents uploaded")
			status = "Document Verification"
		if status == "Document Verification" and not pending:
			workflow.transition(app_name, "Credit Verification", "All mandatory documents verified")
		elif status in ("Document Verification", "Credit Verification", "Risk Assessment") and not uploaded_all:
			workflow.transition(app_name, "Document Collection", "A mandatory document is missing or rejected")
	except frappe.ValidationError:
		pass


# ---------------------------------------------------------------- lender level
def generate_submission_checklist(bank_link: str) -> int:
	"""Create one requirement record per (lender submission, rule, party). Reuses an uploaded application document's
	file when one exists, without copying any verification outcome."""
	link = frappe.db.get_value("DSA Application Bank Link", bank_link, ["application", "lender_loan_product", "creation"], as_dict=True)
	app = frappe.get_doc("DSA Loan Application", link.application)
	rules = effective_rules(frappe.get_doc("DSA Lender Loan Product", link.lender_loan_product).required_documents)
	created = 0
	for role, party in _parties(app):
		for rule in rules:
			if not _applies(rule, role, party.employment_type):
				continue
			key = {"bank_link": bank_link, "document_type": rule.document_type, "party_role": role, "party_name": party.full_name}
			existing = frappe.db.get_value("DSA Lender Submission Document", key, ["name", "is_mandatory"], as_dict=True)
			if existing:
				if rule.is_mandatory and not existing.is_mandatory:
					frappe.db.set_value("DSA Lender Submission Document", existing.name, "is_mandatory", 1)
				continue
			doc = {"doctype": "DSA Lender Submission Document", **key, "rule_row": rule.name, "is_mandatory": rule.is_mandatory, "status": "Pending"}
			src = frappe.db.get_value("DSA Loan Document", {"application": app.name, "document_type": rule.document_type,
									  "party_role": role, "party_name": party.full_name}, ["name", "file", "uploaded_by", "uploaded_on"], as_dict=True)
			if src and src.file:
				doc.update(source_document=src.name, file=src.file, status="Uploaded", uploaded_by=src.uploaded_by, uploaded_on=src.uploaded_on)
			elif src:
				doc["source_document"] = src.name
			frappe.get_doc(doc).insert(ignore_permissions=True)
			created += 1
	update_submission_progress(bank_link)
	return created


def update_submission_progress(bank_link: str) -> int:
	n = frappe.db.count("DSA Lender Submission Document", {"bank_link": bank_link, "is_mandatory": 1, "status": ("not in", ("Verified", "Waived"))})
	frappe.db.set_value("DSA Application Bank Link", bank_link, "pending_lender_documents", n, update_modified=False)
	return n


def lender_documents_ready(bank_link: str) -> list[str]:
	rows = frappe.get_all("DSA Lender Submission Document", filters={"bank_link": bank_link, "is_mandatory": 1,
						  "status": ("not in", ("Verified", "Waived"))}, fields=["document_type", "party_name", "status"])
	return [f"{r.document_type} ({r.party_name}: {r.status})" for r in rows]


def refresh_from_source(loan_document: str) -> None:
	"""When an application-level file is (re)uploaded, offer it to lender requirements that still need a file.
	Lender requirements that are Verified/Under Verification keep the file they were verified against."""
	src = frappe.db.get_value("DSA Loan Document", loan_document, ["file", "uploaded_by", "uploaded_on"], as_dict=True)
	if not src or not src.file:
		return
	for r in frappe.get_all("DSA Lender Submission Document", filters={"source_document": loan_document, "status": ("in", ("Pending", "Rejected"))},
							pluck="name"):
		d = frappe.get_doc("DSA Lender Submission Document", r)
		d.file = src.file
		d.save(ignore_permissions=True)
