"""Create lender-specific checklist records for lender submissions that pre-date the per-lender checklist design. Idempotent."""
import frappe

from dsa_loan_management import checklist


def execute():
	for link in frappe.get_all("DSA Application Bank Link", pluck="name"):
		try:
			checklist.generate_submission_checklist(link)
		except Exception:
			frappe.log_error(title=f"DSA patch: lender checklist backfill failed for {link}")
