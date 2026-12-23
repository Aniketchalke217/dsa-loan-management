import frappe
from dsa_loan_management.display import group_titles
from frappe import _

GROUPS = {"Lender": "lender", "Status": "status", "Receiver Entity": "commission_receiver_entity", "Operating Entity": "operating_entity"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	field = GROUPS.get(f.group_by or "Lender", "lender")
	flt = {"status": ("not in", ["Cancelled", "Superseded"])}
	if f.from_date and f.to_date:
		flt["calculation_date"] = ("between", [f.from_date, f.to_date])
	elif f.from_date:
		flt["calculation_date"] = (">=", f.from_date)
	elif f.to_date:
		flt["calculation_date"] = ("<=", f.to_date)
	money = ["gross_commission", "cgst_amount", "sgst_amount", "igst_amount", "gst_amount", "tds_amount", "invoice_total", "received_amount", "tds_deducted", "outstanding_amount"]
	rows = frappe.get_list("DSA Commission", filters=flt, fields=[
            f"{field} as grp",
            {"COUNT": "name", "as": "commissions"},
        ] + [{"SUM": m, "as": m} for m in money],
						   group_by=field, limit_page_length=0, order_by="gross_commission desc")
	for r in rows:
		r["settled_amount"] = (r.received_amount or 0) + (r.tds_deducted or 0)
	cols = [{"fieldname": "grp", "label": _(f.group_by or "Lender"), "fieldtype": "Data", "width": 220}, {"fieldname": "commissions", "label": _("Commissions"), "fieldtype": "Int", "width": 100}]
	labels = {"gross_commission": "Commission Earned", "cgst_amount": "CGST", "sgst_amount": "SGST", "igst_amount": "IGST", "gst_amount": "Total GST", "tds_amount": "Estimated TDS", "invoice_total": "Invoiced Total", "received_amount": "Received", "tds_deducted": "TDS Deducted", "outstanding_amount": "Outstanding", "settled_amount": "Settled"}
	cols += [{"fieldname": k, "label": _(v), "fieldtype": "Currency", "width": 140} for k, v in labels.items()]
	group_titles("DSA Commission", field, cols[0])
	return cols, rows
