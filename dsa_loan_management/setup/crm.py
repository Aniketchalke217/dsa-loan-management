"""Merge DSA sections into the site's CRM layouts without replacing user customizations."""
import json

import frappe

from dsa_loan_management import qualification, display, engagement

INFO = ["dsa_business_model", "dsa_business_owner", "dsa_operating_entity", "dsa_assigned_unit",
		"dsa_assigned_employee", "dsa_origin_unit", "dsa_lead_generating_employee",
		"dsa_origin_franchise", "dsa_origin_agent"]
ROLES = ("DSA Owner", "DSA Admin", "Branch Manager", "Sales Manager", "Sales Executive",
		 "Relationship Manager", "Franchise Owner", "Franchise Manager", "Loan Processing Executive",
		 "Credit Manager", "Credit Analyst")


def merge_layout(layout, kind):
	sections = layout[0]["sections"] if layout and "sections" in layout[0] else layout
	groups = [tab["sections"] for tab in layout] if sections is not layout else [sections]
	# CRM renders read-only links as raw IDs. Use computed titles in the sidebar
	# and keep the original link controls in the editable full form.
	info = INFO
	if kind == "Side Panel":
		def shown(key):
			return key + "_display" if key in display.CRM_NAMES else key

		info = [shown(key) for key in INFO]
		for section in sections:
			if section.get("name") == "dsa_info_section":
				for column in section["columns"]:
					column["fields"] = [shown(key) for key in column["fields"]]
	seen = {field for group in groups for s in group for col in s.get("columns", []) for field in col["fields"]}
	if kind == "Quick Entry":
		if "source" not in seen:
			target = next(col for s in sections for col in s.get("columns", []) if "status" in col["fields"])
			target["fields"].append("source")
		return
	for name, label, keys in [
		("dsa_info_section", "DSA Information", info),
		("dsa_review_section", "Lead Qualification", ["dsa_" + row[0] for row in qualification.FIELDS]),
	]:
		missing = [k for k in keys if k not in seen]
		if not missing:
			continue
		target = next((s for group in groups for s in group if s.get("name") == name), None)
		if not target:
			target = dict(name=name, label=label, opened=True, columns=[dict(name=name + "_column", fields=[])])
			sections.append(target)
		target["columns"][0]["fields"].extend(missing)


def configure():
	from frappe.permissions import add_permission, update_permission_property

	engagement.configure_views()
	for dt in ("CRM Lead", "CRM Deal"):
		for role in ROLES:
			if not frappe.db.exists("Role", role):
				continue
			if not frappe.db.exists("Custom DocPerm", dict(parent=dt, role=role, permlevel=qualification.LEVEL)):
				add_permission(dt, role, qualification.LEVEL)
				for action in ("read", "write"):
					update_permission_property(dt, role, qualification.LEVEL, action, 1)
		for kind in ("Quick Entry", "Side Panel", "Data Fields"):
			if kind == "Quick Entry" and dt != "CRM Lead":
				continue
			name = frappe.db.exists("CRM Fields Layout", dict(dt=dt, type=kind))
			if not name:
				continue
			doc = frappe.get_doc("CRM Fields Layout", name)
			layout = json.loads(doc.layout)
			merge_layout(layout, kind)
			if dt == "CRM Lead":
				engagement.add_details(layout, kind)
			if layout != json.loads(doc.layout):
				doc.layout = json.dumps(layout)
				doc.save(ignore_permissions=True)
