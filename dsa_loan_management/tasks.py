"""Scheduler jobs. Every notification is scoped to the owning entity/unit and de-duplicated via DSA Automation Log."""
import frappe
from frappe.utils import add_days, nowdate

from dsa_loan_management import automation, workflow
from dsa_loan_management.notifications import employee_user, notify, recipients_for


def _days(field, default):
	return int(frappe.db.get_single_value("DSA Settings", field) or default)


def daily():
	for job in (remind_pending_documents, remind_pending_approvals, remind_open_queries, expire_sanctions, retry_commissions):
		try:
			job()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"DSA scheduler job failed: {job.__name__}")


def retry_commissions():
	from dsa_loan_management import commission
	commission.retry_missing_commissions()


def _remind(kind, dt, row, subject, users):
	if users and automation.should_remind(kind, dt, row.name):
		notify(users, subject, dt, row.name)


def remind_pending_documents():
	cutoff = add_days(nowdate(), -_days("document_reminder_days", 3))
	rows = frappe.get_all("DSA Loan Application", filters={"status": ("in", ("Document Collection", "Document Verification")),
						  "pending_mandatory_documents": (">", 0), "modified": ("<", cutoff)},
						  fields=["name", "assigned_employee", "operating_entity", "assigned_unit", "pending_mandatory_documents"])
	for a in rows:
		users = [employee_user(a.assigned_employee)] if a.assigned_employee else []
		_remind("docs", "DSA Loan Application", a, f"{a.name}: {a.pending_mandatory_documents} mandatory document(s) pending",
				[u for u in users if u] or recipients_for(a.operating_entity, a.assigned_unit, ["Document Executive", "Sales Manager"]))


def remind_pending_approvals():
	cutoff = add_days(nowdate(), -_days("approval_reminder_days", 2))
	for a in frappe.get_all("DSA Loan Application", filters={"status": "Risk Assessment", "modified": ("<", cutoff)},
							fields=["name", "business_owner", "operating_entity", "assigned_unit"]):
		_remind("approval", "DSA Loan Application", a, f"{a.name} awaits internal credit decision",
				recipients_for(a.business_owner or a.operating_entity, a.assigned_unit, ["Credit Manager"]))


def remind_open_queries():
	cutoff = add_days(nowdate(), -_days("query_reminder_days", 3))
	for l in frappe.get_all("DSA Application Bank Link", filters={"status": "Query Raised", "modified": ("<", cutoff)},
							fields=["name", "assigned_employee", "operating_entity", "assigned_unit", "lender"]):
		users = [employee_user(l.assigned_employee)] if l.assigned_employee else []
		_remind("query", "DSA Application Bank Link", l, f"Open query from {l.lender} on {l.name}",
				[u for u in users if u] or recipients_for(l.operating_entity, l.assigned_unit, ["Loan Processing Executive"]))


def expire_sanctions():
	"""Un-accepted sanctions past validity expire; the lender submission is withdrawn and the parent re-derived."""
	for s in frappe.get_all("DSA Loan Sanction", filters={"docstatus": 1, "status": "Active", "valid_till": ("<", nowdate())},
							fields=["name", "bank_link", "application"]):
		if frappe.db.exists("DSA Loan Agreement", {"sanction": s.name, "status": ("!=", "Cancelled")}):
			continue
		frappe.db.set_value("DSA Loan Sanction", s.name, "status", "Expired")
		try:
			workflow.transition_link(s.bank_link, "Withdrawn", {"rejection_reason": "Sanction expired"})
		except frappe.ValidationError:
			workflow.refresh_application(s.application)
