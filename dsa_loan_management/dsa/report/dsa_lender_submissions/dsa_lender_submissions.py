import frappe
from frappe import _

LIMIT = 5000


def execute(filters=None):
	f = frappe._dict(filters or {})
	flt = {"status": ("!=", "Draft")}
	if f.lender: flt["lender"] = f.lender
	if f.status: flt["status"] = f.status
	rows = frappe.get_list("DSA Application Bank Link", filters=flt, fields=["name", "application", "customer_name", "lender", "scheme_name", "lender_branch",
						   "lender_reference", "requested_amount", "sanctioned_amount", "total_disbursed", "status", "agreement_status", "disbursement_status",
						   "pending_lender_documents", "submission_date"], order_by="modified desc", limit_page_length=LIMIT + 1)
	msg = None
	if len(rows) > LIMIT:
		rows, msg = rows[:LIMIT], _("Showing the first {0} submissions only. Narrow the filters to see the rest.").format(LIMIT)
	cols = [("name", "Submission", "Link/DSA Application Bank Link", 150), ("application", "Application", "Link/DSA Loan Application", 150), ("customer_name", "Customer", "Data", 150),
			("lender", "Lender", "Link/DSA Lender", 130), ("scheme_name", "Scheme", "Data", 110), ("lender_branch", "Branch", "Data", 100), ("lender_reference", "External Ref", "Data", 120),
			("status", "Status", "Data", 120), ("requested_amount", "Requested", "Currency", 120), ("sanctioned_amount", "Sanctioned", "Currency", 120),
			("total_disbursed", "Disbursed", "Currency", 120), ("agreement_status", "Agreement", "Data", 100), ("disbursement_status", "Disbursement", "Data", 130),
			("pending_lender_documents", "Pending Lender Docs", "Int", 80), ("submission_date", "Submitted", "Date", 100)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": (c.split("/") + [None])[1], "width": d} for a, b, c, d in cols], rows, msg
