import frappe
from frappe import _


def execute(filters=None):
	f = frappe._dict(filters or {})
	flt = {k: f[k] for k in ("franchise_entity", "status") if f.get(k)}
	rows = frappe.get_list("DSA Franchise Settlement", filters=flt, fields=["name", "franchise_entity", "company", "period_from", "period_to", "status", "gross_share",
						   "clawback_deductions", "other_deductions", "tds_amount", "net_payable", "paid_amount", "outstanding_amount", "purchase_invoice"],
						   order_by="modified desc", limit_page_length=0)
	cols = [("name", "Settlement", "Link/DSA Franchise Settlement", 150), ("franchise_entity", "Franchise", "Link/DSA Entity", 150), ("company", "Company", "Link/Company", 130),
			("period_from", "From", "Date", 90), ("period_to", "To", "Date", 90), ("status", "Status", "Data", 110), ("gross_share", "Gross Share", "Currency", 120),
			("clawback_deductions", "Clawbacks", "Currency", 110), ("other_deductions", "Other Deductions", "Currency", 120), ("tds_amount", "TDS", "Currency", 100),
			("net_payable", "Net Payable", "Currency", 120), ("paid_amount", "Paid", "Currency", 110), ("outstanding_amount", "Outstanding", "Currency", 120),
			("purchase_invoice", "Purchase Invoice", "Link/Purchase Invoice", 140)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": (c.split("/") + [None])[1], "width": d} for a, b, c, d in cols], rows
