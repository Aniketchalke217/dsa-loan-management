"""Default receiver per unit. An application can carry an explicit receiver override."""
import frappe
from frappe import _
from frappe.utils import getdate


def execute(filters=None):
	frappe.has_permission("DSA Settings", "read", throw=True)
	settings = frappe.get_cached_doc("DSA Settings")
	configs = {c.company: c for c in settings.accounting}
	companies = {r.name: r.company for r in frappe.get_list("DSA Entity", fields=["name", "company"], limit_page_length=0)}
	rows = []
	for unit in frappe.get_list("DSA Organizational Unit", fields=["name", "unit_name", "state", "business_model",
			"commission_arrangement", "entity", "business_owner", "operating_entity"], limit_page_length=0, order_by="unit_name"):
		mode = unit.commission_arrangement or settings.default_commission_arrangement or "Centralized"
		receiver = (unit.operating_entity if mode == "Direct" else unit.business_owner) or unit.entity
		company = companies.get(receiver)
		cfg = configs.get(company)
		profiles = {p.lender for p in settings.gst_profiles if p.company == company and
			(not p.assigned_unit or p.assigned_unit == unit.name) and getdate(p.effective_from) <= getdate()}
		if not company:
			status = _("Check receiver company mapping or access")
		elif not cfg:
			status = _("Configure company accounting")
		elif not profiles and not cfg.sales_taxes_template:
			status = _("Confirm tax treatment and add lender profiles")
		elif not settings.gst_enabled:
			status = _("Commission GST switched off")
		else:
			status = _("Check coverage for each lender and branch")
		rows.append(dict(unit=unit.unit_name, state=unit.state, model=unit.business_model, arrangement=mode,
			receiver=receiver, company=company, profiles=len(profiles), status=status))
	return [dict(fieldname=k, label=_(label), fieldtype=t, width=w) for k, label, t, w in [
		("unit", "Operating Unit", "Data", 245), ("state", "Unit State", "Data", 125),
		("arrangement", "Arrangement", "Data", 120), ("company", "Default Billing Company", "Data", 220),
		("status", "Sales GST Review", "Data", 310), ("profiles", "Lenders with Profiles", "Int", 155),
		("receiver", "Receiver Entity", "Data", 160), ("model", "Business Model", "Data", 245)]], rows
