import frappe
from frappe import _

LIMIT = 5000


def execute(filters=None):
	f = frappe._dict(filters or {})
	flt = {"docstatus": 1}
	if f.application: flt["application"] = f.application
	rows = frappe.get_list("DSA Loan Disbursement", filters=flt, fields=["name", "application", "lender", "sanction", "tranche_no", "amount", "disbursement_date",
						   "utr_number", "sanctioned_amount", "balance_after", "is_final_tranche", "reconciled"], order_by="disbursement_date desc", limit_page_length=LIMIT + 1)
	msg = None
	if len(rows) > LIMIT:
		rows, msg = rows[:LIMIT], _("Showing the first {0} rows only. Filter by application.").format(LIMIT)
	if f.only_partial:
		rows = [r for r in rows if (r.balance_after or 0) > 0.005]
	cols = [("name", "Disbursement", "Link/DSA Loan Disbursement", 150), ("application", "Application", "Link/DSA Loan Application", 150), ("lender", "Lender", "Link/DSA Lender", 130),
			("sanction", "Sanction", "Link/DSA Loan Sanction", 140), ("tranche_no", "Tranche", "Int", 70), ("amount", "Amount", "Currency", 120), ("disbursement_date", "Date", "Date", 100),
			("utr_number", "UTR", "Data", 130), ("sanctioned_amount", "Sanctioned", "Currency", 120), ("balance_after", "Balance After", "Currency", 120),
			("is_final_tranche", "Final", "Check", 60), ("reconciled", "Reconciled", "Check", 80)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": (c.split("/") + [None])[1], "width": d} for a, b, c, d in cols], rows, msg
