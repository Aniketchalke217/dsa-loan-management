"""Frappe CRM leads / deals. CRM v16 field names are assumed; every call is guarded so a mismatch never blocks the loan data."""
from __future__ import annotations

import frappe

from . import core, org
from .core import REPORT, ago_dt, guarded, mobile


def _ownership(unit_key):
	u = org.UNITS[unit_key]
	own, op = org.entity(u[4]), org.entity(u[5])
	fr, cur = None, unit_key
	while cur:
		if org.UNITS[cur][2] == "Franchise":
			fr = org.unit(cur)
			break
		cur = org.UNITS[cur][3]
	return own, op, fr


def dsa_fields(unit_key, by_key, agent=None):
	own, op, fr = _ownership(unit_key)
	emp = org.emp_of(by_key)
	return {"dsa_origin_business_owner": own, "dsa_origin_operating_entity": op, "dsa_lead_generating_entity": op,
			"dsa_lead_generating_employee": emp, "dsa_origin_unit": org.unit(unit_key), "dsa_origin_franchise": fr,
			"dsa_origin_agent": agent, "dsa_business_owner": own, "dsa_operating_entity": op, "dsa_assigned_unit": org.unit(unit_key),
			"dsa_assigned_employee": emp}


def _exists(doctype, name):
	return bool(name) and frappe.db.exists(doctype, name)

def _lost_reason_fields(status, status_doctype):
	if not status or frappe.db.get_value(status_doctype, status, "type") != "Lost":
		return {}
	reason = frappe.db.get_value("CRM Lost Reason", {"lost_reason": "Budget Constraints"}, "name")
	reason = reason or frappe.db.get_value("CRM Lost Reason", {"lost_reason": ("!=", "Other")}, "name")
	if reason:
		return {"lost_reason": reason}
	other = frappe.db.get_value("CRM Lost Reason", {"lost_reason": "Other"}, "name")
	if other:
		return {"lost_reason": other, "lost_notes": "Demo record marked lost."}
	frappe.throw("A CRM Lost Reason is required to seed a Lost record.")


def create_lead(first, last, email, mob, unit_key, by_key, source, status, employer=None, agent=None, age=30, note=None):
	"""Returns the CRM Lead name or None."""
	hit = frappe.db.get_value("CRM Lead", {"mobile_no": mob}, "name")
	if hit:
		REPORT.skip("CRM Lead")
		return hit
	vals = {"doctype": "CRM Lead", "first_name": first, "last_name": last, "email": email, "mobile_no": mob,
			"lead_owner": org.email_of(by_key), **dsa_fields(unit_key, by_key, agent)}
	if _exists("CRM Lead Source", source):
		vals["source"] = source
	if _exists("CRM Lead Status", status):
		vals["status"] = status
	vals.update(_lost_reason_fields(status, "CRM Lead Status"))
	if employer:
		vals["organization"] = employer
	out = [None]
	with guarded(f"CRM Lead {first} {last}"):
		doc = frappe.get_doc(vals).insert(ignore_permissions=True)
		REPORT.made("CRM Lead")
		core.backdate("CRM Lead", doc.name, ago_dt(age + 5, 10, 30))
		core.setv("CRM Lead", doc.name, {"owner": org.email_of(by_key)})
		out[0] = doc.name
	return out[0]


def create_deal(lead, unit_key, by_key, source, status, employer=None, agent=None, age=30):
	if not lead:
		return None
	hit = frappe.db.get_value("CRM Deal", {"lead": lead}, "name")
	if hit:
		REPORT.skip("CRM Deal")
		return hit
	vals = {"doctype": "CRM Deal", "lead": lead, "deal_owner": org.email_of(by_key), **dsa_fields(unit_key, by_key, agent)}
	if _exists("CRM Lead Source", source):
		vals["source"] = source
	if _exists("CRM Deal Status", status):
		vals["status"] = status
	vals.update(_lost_reason_fields(status, "CRM Deal Status"))
	if employer:
		with guarded(f"CRM Organization {employer}"):
			if not frappe.db.exists("CRM Organization", employer):
				frappe.get_doc({"doctype": "CRM Organization", "organization_name": employer}).insert(ignore_permissions=True)
				REPORT.made("CRM Organization")
		if frappe.db.exists("CRM Organization", employer):
			vals["organization"] = employer
	out = [None]
	with guarded(f"CRM Deal for {lead}"):
		doc = frappe.get_doc(vals).insert(ignore_permissions=True)
		REPORT.made("CRM Deal")
		core.backdate("CRM Deal", doc.name, ago_dt(age + 2, 15, 0))
		core.setv("CRM Deal", doc.name, {"owner": org.email_of(by_key)})
		out[0] = doc.name
	return out[0]


def seed_extra_leads():
	from .data_scenarios import EXTRA_LEADS
	for i, (name, src, ukey, by, status, note) in enumerate(EXTRA_LEADS):
		first, last = name.split(" ", 1)
		create_lead(first, last, f"{first}.{last}@inbox.example.in".lower(), mobile(f"lead:{name}"), ukey, by, src, status, age=4 + i * 5)
