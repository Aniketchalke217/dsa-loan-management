import frappe
from frappe import _

GROUPS = {"Lender": "lender", "Status": "status", "Receiver Entity": "commission_receiver_entity", "Operating Entity": "operating_entity"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	field = GROUPS.get(f.group_by or "Lender", "lender")
	flt = {"status": ("!=", "Cancelled")} if field != "status" else {}
	if f.from_date: flt["creation"] = (">=", f.from_date)
	if f.to_date: flt["creation"] = ("<=", f.to_date)
	money = ["gross_commission", "invoice_total", "received_amount", "tds_deducted", "outstanding_amount"]
	rows = frappe.get_list("DSA Commission", filters=flt, fields=[f"{field} as grp", "count(name) as commissions"] + [f"sum({m}) as {m}" for m in money],
						   group_by=field, limit_page_length=0, order_by="gross_commission desc")
	for r in rows:
		r["settled_amount"] = (r.received_amount or 0) + (r.tds_deducted or 0)
	cols = [{"fieldname": "grp", "label": _(f.group_by or "Lender"), "fieldtype": "Data", "width": 220}, {"fieldname": "commissions", "label": _("Commissions"), "fieldtype": "Int", "width": 100}]
	labels = {"gross_commission": "Commission Earned", "invoice_total": "Invoiced Total", "received_amount": "Received", "tds_deducted": "TDS Deducted", "outstanding_amount": "Outstanding", "settled_amount": "Settled"}
	cols += [{"fieldname": k, "label": _(v), "fieldtype": "Currency", "width": 140} for k, v in labels.items()]
	return cols, rows
