import frappe
from dsa_loan_management.display import group_titles
from frappe import _


def execute(filters=None):
	f = frappe._dict(filters or {})
	by = f.group_by or "Status"
	flt = {}
	if f.from_date: flt["creation"] = (">=", f.from_date)
	if f.to_date: flt["creation"] = ("<=", f.to_date)
	if by == "Lender":
		dt, field, label = "DSA Application Bank Link", "lender", _("Lender")
	else:
		dt, field, label = "DSA Loan Application", {"Status": "status", "Loan Product": "loan_product", "Operating Entity": "operating_entity"}[by], _(by)
	# frappe.get_list applies role + organisation (permission_query_conditions) restrictions
	rows = frappe.get_list(dt, filters=flt, fields=[f"{field} as grp", {"COUNT": "name", "as": "applications"}] +
						   ([{"SUM": "requested_amount", "as": "requested_amount"}, {"SUM": "sanctioned_amount", "as": "sanctioned_amount"}, {"SUM": "disbursed_amount", "as": "disbursed_amount"}] if dt == "DSA Loan Application" else []),
						   group_by=field, limit_page_length=0, order_by="applications desc")
	cols = [{"fieldname": "grp", "label": label, "fieldtype": "Data", "width": 220}, {"fieldname": "applications", "label": _("Count"), "fieldtype": "Int", "width": 100}]
	if dt == "DSA Loan Application":
		cols += [{"fieldname": k, "label": _(k.replace("_", " ").title()), "fieldtype": "Currency", "width": 150} for k in ("requested_amount", "sanctioned_amount", "disbursed_amount")]
	group_titles(dt, field, cols[0])
	return cols, rows
