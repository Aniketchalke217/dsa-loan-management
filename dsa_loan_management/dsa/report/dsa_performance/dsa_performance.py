import frappe
from dsa_loan_management.display import group_titles
from frappe import _

# Attribution is measured on ORIGIN fields: who generated the business, regardless of later reassignment.
DIMENSIONS = {"Branch / Unit": "dsa_origin_unit", "Franchise": "dsa_origin_franchise", "Employee": "dsa_lead_generating_employee",
			  "Agent": "dsa_origin_agent", "Lead Source": "lead_source"}


def execute(filters=None):
	f = frappe._dict(filters or {})
	dim = f.dimension or "Branch / Unit"
	field = DIMENSIONS[dim]
	flt = {field: ("is", "set")}
	if f.from_date: flt["creation"] = (">=", f.from_date)
	if f.to_date: flt["creation"] = ("<=", f.to_date)
	apps = frappe.get_list("DSA Loan Application", filters=flt, fields=[f"{field} as grp", {"COUNT": "name", "as": "applications"}, {"SUM": "requested_amount", "as": "requested_amount"},
						   {"SUM": "sanctioned_amount", "as": "sanctioned_amount"}, {"SUM": "disbursed_amount", "as": "disbursed_amount"}], group_by=field, limit_page_length=0)
	by = {r.grp: r for r in apps}
	# commission attributed to the same ORIGIN dimension; both queries are permission-scoped (get_list) and unlimited
	if dim != "Lender Source" and dim != "Lead Source":
		origin = {r.name: r.get(field) for r in frappe.get_list("DSA Loan Application", filters=flt, fields=["name", field], limit_page_length=0)}
		for c in frappe.get_list("DSA Commission", filters={"status": ("not in", ["Cancelled", "Superseded"])}, fields=["application", "gross_commission", "outstanding_amount"], limit_page_length=0):
			g = origin.get(c.application)
			if g in by:
				by[g]["commission_earned"] = (by[g].get("commission_earned") or 0) + (c.gross_commission or 0)
				by[g]["commission_outstanding"] = (by[g].get("commission_outstanding") or 0) + (c.outstanding_amount or 0)
	cols = [{"fieldname": "grp", "label": _(dim), "fieldtype": "Data", "width": 220}, {"fieldname": "applications", "label": _("Applications"), "fieldtype": "Int", "width": 110}]
	cols += [{"fieldname": k, "label": _(k.replace("_", " ").title()), "fieldtype": "Currency", "width": 140}
			 for k in ("requested_amount", "sanctioned_amount", "disbursed_amount", "commission_earned", "commission_outstanding")]
	group_titles("DSA Loan Application", field, cols[0])
	return cols, list(by.values())
