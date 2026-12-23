"""Server-side state machine for DSA Loan Application and DSA Application Bank Link.

The Frappe Workflow DocType is not used because transitions here depend on cross-document gates
(documents verified, credit report present, internal approval, sanction, agreement, disbursement totals).
Statuses are read-only on forms; the only write path is transition()/transition_link().
"""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

from dsa_loan_management import aggregate

APP_TRANSITIONS = {
	"Draft": {"Document Collection", "Cancelled"},
	"Document Collection": {"Document Verification", "On Hold", "Cancelled"},
	"Document Verification": {"Credit Verification", "Document Collection", "On Hold", "Cancelled"},
	"Credit Verification": {"Risk Assessment", "Document Collection", "On Hold", "Cancelled"},
	"Risk Assessment": {"Internally Approved", "Internally Rejected", "Document Collection", "Credit Verification",
						"On Hold", "Cancelled"},
	"Internally Approved": {"Lender Submission", "Risk Assessment", "On Hold", "Cancelled"},
	"Internally Rejected": {"Risk Assessment", "Document Collection", "Cancelled"},
	"Lender Submission": {"Sanctioned", "Rejected", "On Hold", "Cancelled"},
	"Sanctioned": {"Agreement Processing", "Lender Submission", "On Hold", "Cancelled"},
	"Agreement Processing": {"Ready for Disbursement", "Sanctioned", "On Hold", "Cancelled"},
	"Ready for Disbursement": {"Partially Disbursed", "Disbursed", "Agreement Processing", "On Hold", "Cancelled"},
	"Partially Disbursed": {"Disbursed", "Ready for Disbursement", "On Hold"},
	"Disbursed": {"Closed", "Partially Disbursed"},
	"Rejected": {"Lender Submission", "Cancelled"},
	"On Hold": {"Document Collection", "Document Verification", "Credit Verification", "Risk Assessment",
				"Internally Approved", "Lender Submission", "Sanctioned", "Agreement Processing",
				"Ready for Disbursement", "Partially Disbursed", "Cancelled"},
	"Closed": set(),
	"Cancelled": set(),
}
# transitions an authorised person may request through the API (the rest are system-driven)
MANUAL_TRANSITIONS = {
	("Draft", "Document Collection"): ("Sales Executive", "Relationship Manager", "Document Executive",
									   "Loan Processing Executive", "Branch Manager", "Sales Manager", "DSA Admin", "DSA Owner"),
	("Document Verification", "Document Collection"): ("Verification Executive", "Credit Manager", "DSA Admin", "DSA Owner"),
	("Internally Rejected", "Risk Assessment"): ("Credit Manager", "DSA Admin", "DSA Owner"),
	("Internally Rejected", "Document Collection"): ("Credit Manager", "DSA Admin", "DSA Owner"),
	("Rejected", "Lender Submission"): ("Loan Processing Executive", "Credit Manager", "DSA Admin", "DSA Owner"),
}
HOLD_CANCEL_ROLES = ("Branch Manager", "Franchise Owner", "Franchise Manager", "Sales Manager", "Credit Manager",
					 "DSA Admin", "DSA Owner")
FINAL_APP = {"Closed", "Cancelled"}

LINK_TRANSITIONS = {
	"Draft": {"Submitted", "Withdrawn"},
	"Submitted": {"Query Raised", "Under Review", "Sanctioned", "Rejected", "Withdrawn"},
	"Query Raised": {"Under Review", "Rejected", "Withdrawn"},
	"Under Review": {"Query Raised", "Sanctioned", "Rejected", "Withdrawn"},
	"Sanctioned": {"Agreement Pending", "Under Review", "Rejected", "Withdrawn"},
	"Agreement Pending": {"Agreement Executed", "Sanctioned", "Withdrawn"},
	"Agreement Executed": {"Partially Disbursed", "Disbursed", "Agreement Pending"},
	"Partially Disbursed": {"Disbursed", "Agreement Executed"},
	"Disbursed": {"Partially Disbursed"},
	"Rejected": set(), "Withdrawn": set(),
}


def _log(app_name: str, frm: str, to: str, remarks: str | None):
	n = frappe.db.count("DSA Application Status Log", {"parent": app_name}) + 1
	row = frappe.get_doc({"doctype": "DSA Application Status Log", "parent": app_name, "parenttype": "DSA Loan Application",
						  "parentfield": "status_log", "idx": n, "from_status": frm, "to_status": to,
						  "changed_by": frappe.session.user, "changed_on": now_datetime(), "remarks": remarks})
	row.name = frappe.generate_hash(length=10)
	row.set_user_and_timestamp()
	row.db_insert()


def control_actions(doc):
	if not doc.has_permission("write"):
		return []
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()).intersection(HOLD_CANCEL_ROLES):
		return []
	edges = APP_TRANSITIONS.get(doc.status, set())
	actions = [s for s in ("On Hold", "Cancelled") if s in edges]
	if doc.status == "On Hold":
		actions.insert(0, "Resume")
		if doc.disbursed_amount:
			actions.remove("Cancelled")
	return actions


def transition(app_name: str, to: str, remarks: str | None = None, system: bool = True, extra: dict | None = None) -> bool:
	"""Move an application. system=True skips the manual-role check (still enforces the edge map)."""
	row = frappe.db.get_value("DSA Loan Application", app_name, "status", for_update=True)
	if row is None:
		frappe.throw(_("Loan Application {0} not found.").format(app_name))
	resume = not system and to == "Resume"
	if resume:
		if row != "On Hold":
			frappe.throw(_("Only a held application can resume."))
		to = frappe.db.get_value("DSA Application Status Log", {"parent": app_name, "to_status": "On Hold"},
								 "from_status", order_by="idx desc", for_update=True)
		if "On Hold" not in APP_TRANSITIONS.get(to, set()):
			frappe.throw(_("No valid previous processing stage was recorded."))
	if to == "Cancelled" and frappe.db.exists("DSA Loan Disbursement", {"application": app_name, "docstatus": 1}):
		frappe.throw(_("Cannot cancel a disbursed application."))
	if row == to:
		return False
	if to not in APP_TRANSITIONS.get(row, set()):
		frappe.throw(_("Cannot move application from {0} to {1}.").format(row, to), frappe.ValidationError)
	if not system:
		roles = set(frappe.get_roles())
		allowed = MANUAL_TRANSITIONS.get((row, to))
		if resume or to in ("On Hold", "Cancelled"):
			allowed = HOLD_CANCEL_ROLES
		if not allowed or not (roles & set(allowed)) and frappe.session.user != "Administrator":
			frappe.throw(_("You are not allowed to change status from {0} to {1}.").format(row, to), frappe.PermissionError)
		if to == "Cancelled" and not remarks:
			frappe.throw(_("A reason is required to cancel an application."), frappe.ValidationError)
	updates = {"status": to, **(extra or {})}
	if row == "Internally Rejected" and to != "Cancelled":
		updates.update(internal_approval_status="Pending", internal_approver=None,
					   internal_approval_date=None, internal_decision_reason=None)
	if to == "Cancelled":
		updates["rejection_reason"] = remarks
	frappe.db.set_value("DSA Loan Application", app_name, updates)
	_log(app_name, row, to, remarks)
	return True


def guard_direct_status_edit(doc) -> None:
	"""validate hook: forbid editing read-only status/approval fields through normal saves."""
	if doc.is_new():
		return
	before = doc.get_doc_before_save()
	if before and before.status != doc.status and not doc.flags.get("dsa_status_ok"):
		frappe.throw(_("Status is managed by the workflow. Use the status actions."), frappe.ValidationError)


def transition_link(link_name: str, to: str, extra: dict | None = None) -> bool:
	cur = frappe.db.get_value("DSA Application Bank Link", link_name, "status", for_update=True)
	if cur == to:
		return False
	if to not in LINK_TRANSITIONS.get(cur, set()):
		frappe.throw(_("Cannot move lender submission from {0} to {1}.").format(cur, to), frappe.ValidationError)
	frappe.db.set_value("DSA Application Bank Link", link_name, {"status": to, **(extra or {})})
	refresh_application(frappe.db.get_value("DSA Application Bank Link", link_name, "application"))
	return True


def refresh_application_from_links(app_name: str):
	"""Backward-compatible alias: parent status is derived from all submissions."""
	refresh_application(app_name)


def _force_status(app_name: str, to: str, remarks: str):
	"""System-only derived status change (aggregation read-model); bypasses the edge map but is always logged."""
	cur = frappe.db.get_value("DSA Loan Application", app_name, "status")
	if cur != to:
		frappe.db.set_value("DSA Loan Application", app_name, "status", to)
		_log(app_name, cur, to, remarks)


def refresh_application(app_name: str) -> None:
	"""Recompute the parent's read-model from its independent lender submissions (policy: dsa_loan_management.aggregate)."""
	links = frappe.get_all("DSA Application Bank Link", filters={"application": app_name},
						   fields=["name", "lender", "status", "disbursement_status"])
	sanctions = frappe.get_all("DSA Loan Sanction", filters={"application": app_name, "docstatus": 1, "status": "Accepted"},
							   fields=["sanctioned_amount"])
	disb = frappe.db.sql("select coalesce(sum(amount),0) from `tabDSA Loan Disbursement` where application=%s and docstatus=1", app_name)[0][0]
	frappe.db.set_value("DSA Loan Application", app_name, {
		"lender_submission_count": len([l for l in links if l.status != "Draft"]),
		"lender_summary": aggregate.summary_text(links), "sanctioned_amount": sum(flt(s.sanctioned_amount) for s in sanctions),
		"disbursed_amount": flt(disb)}, update_modified=False)
	cur = frappe.db.get_value("DSA Loan Application", app_name, "status")
	if cur not in aggregate.AGGREGATED_APP_STATES:
		return
	derived = aggregate.derive_status([dict(l) for l in links])
	if derived and derived != cur:
		_force_status(app_name, derived, "Derived from lender submissions: " + aggregate.summary_text(links))
