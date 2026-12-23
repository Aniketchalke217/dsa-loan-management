"""READ-ONLY inspection of the live site (run it; it changes nothing):

    bench --site dsa-management.localhost execute dsa_loan_management.dashboards.diagnostics.run

Answers: are scope fields populated, can blanks be inherited from parents, why do users see zero CRM leads / commissions,
which workspaces / cards / charts exist and whether their definitions are correct.
"""
from __future__ import annotations

import frappe

from dsa_loan_management import permissions

APP = "DSA Loan Application"
SCOPE_FIELDS = ("business_owner", "operating_entity", "assigned_unit", "assigned_employee")
CHILDREN = ["DSA Loan Document", "DSA Document Verification", "DSA Credit Bureau Request", "DSA Credit Bureau Report", "DSA Risk Assessment", "DSA Application Bank Link",
			"DSA Lender Submission Document", "DSA Loan Sanction", "DSA Loan Agreement", "DSA Loan Disbursement", "DSA Commission"]
CRM_FIELDS = ("dsa_business_owner", "dsa_operating_entity", "dsa_assigned_unit", "dsa_assigned_employee")
PROBE = ["DSA Loan Application", "DSA Application Bank Link", "DSA Loan Document", "DSA Loan Sanction", "DSA Loan Disbursement", "DSA Commission", "CRM Lead", "CRM Deal"]


def _blank(v):
	return v in (None, "")


def parent_child_scope():
	"""For each child DocType: rows, rows with blank scope fields, how many of those the parent could fill, and conflicts."""
	apps = {r.name: r for r in frappe.get_all(APP, fields=["name", *SCOPE_FIELDS], limit_page_length=0)}
	out = {}
	for dt in CHILDREN:
		if not frappe.db.exists("DocType", dt):
			continue
		meta = frappe.get_meta(dt)
		cols = [f for f in SCOPE_FIELDS if meta.has_field(f)]
		rows = frappe.get_all(dt, fields=["name", "application", *cols], limit_page_length=0)
		blank = fillable = conflict = orphan = 0
		for r in rows:
			p = apps.get(r.application)
			if not p:
				orphan += 1
				continue
			b = [c for c in cols if _blank(r.get(c))]
			blank += bool(b)
			fillable += bool(b) and any(not _blank(p.get(c)) for c in b)
			conflict += any(not _blank(r.get(c)) and not _blank(p.get(c)) and r.get(c) != p.get(c) for c in cols)
		out[dt] = {"rows": len(rows), "blank_scope": blank, "parent_can_fill": fillable, "explicit_differs_from_parent": conflict, "orphans": orphan, "fields_missing_on_doctype": [f for f in SCOPE_FIELDS if f not in cols]}
	return out


def crm_scope():
	out = {}
	for dt in ("CRM Lead", "CRM Deal"):
		if not frappe.db.exists("DocType", dt):
			out[dt] = "doctype missing"; continue
		meta = frappe.get_meta(dt)
		missing_fields = [f for f in CRM_FIELDS if not meta.has_field(f)]
		rows = frappe.get_all(dt, fields=["name", *[f for f in CRM_FIELDS if meta.has_field(f)], "owner"], limit_page_length=0)
		res = {"rows": len(rows), "custom_fields_missing": missing_fields}
		for f in CRM_FIELDS:
			if meta.has_field(f):
				res[f"blank_{f}"] = sum(1 for r in rows if _blank(r.get(f)))
		owner_field = "lead_owner" if dt == "CRM Lead" else "deal_owner"
		if meta.has_field(owner_field):
			res["owner_field_blank"] = frappe.db.count(dt, {owner_field: ("is", "not set")})
		out[dt] = res
	return out


def commission_scope():
	meta = frappe.get_meta("DSA Commission")
	cols = ["business_owner", "operating_entity", "commission_receiver_entity", "assigned_unit", "assigned_employee"]
	rows = frappe.get_all("DSA Commission", fields=["name", "application", *cols], limit_page_length=0)
	return {"rows": len(rows), **{f"blank_{c}": sum(1 for r in rows if _blank(r.get(c))) for c in cols}}


def visibility_matrix(limit_users=None):
	"""Per user: roles, entity/unit scope, and what permission-aware get_list returns (Administrator baseline included)."""
	from dsa_loan_management.dashboards.definitions import dashboards_for
	users = frappe.get_all("User", filters={"enabled": 1, "name": ("not in", ["Administrator", "Guest"])}, pluck="name")
	rows = []
	prev = frappe.session.user
	base = {dt: frappe.db.count(dt) for dt in PROBE if frappe.db.exists("DocType", dt)}
	try:
		for u in users:
			roles = set(frappe.get_roles(u))
			if not (roles & set(permissions.ENTITY_WIDE_ROLES) | roles & set(permissions.UNIT_WIDE_ROLES) | roles & set(permissions.ASSIGNED_ONLY_ROLES)
					| {"DSA Organization Manager", "DSA Staff"} & roles):
				continue
			frappe.set_user(u)
			frappe.local.flags.pop("dsa_scope_cache", None)
			sc = permissions.get_scope(u)
			counts = {}
			for dt in base:
				try:
					counts[dt] = len(frappe.get_list(dt, pluck="name", limit_page_length=0))
				except frappe.PermissionError:
					counts[dt] = "no-role-perm"
			rows.append({"user": u, "level": sc["level"], "entities": sorted(sc["entities"]), "entity_wide": sorted(sc["entity_wide"]), "units": len(sc["units"]),
						 "employee": sc["employee"], "agent": sc["agent"], "dsa_roles": sorted(r for r in roles if r in _dsa_roles()),
						 "dashboards": dashboards_for(roles), "counts": counts})
			if limit_users and len(rows) >= limit_users:
				break
	finally:
		frappe.set_user(prev)
		frappe.local.flags.pop("dsa_scope_cache", None)
	return {"administrator_baseline": base, "users": rows}


def _dsa_roles():
	from dsa_loan_management.roles import DSA_ROLES
	return set(DSA_ROLES)


def lead_visibility_reasons():
	"""Why would a user see (or not see) leads: which permission path matches how many leads."""
	if not frappe.db.exists("DocType", "CRM Lead"):
		return {}
	leads = frappe.get_all("CRM Lead", fields=["name", "owner", "lead_owner", *[f for f in CRM_FIELDS if frappe.get_meta("CRM Lead").has_field(f)]], limit_page_length=0)
	out = {}
	for u in frappe.get_all("User", filters={"enabled": 1, "name": ("not in", ["Administrator", "Guest"])}, pluck="name"):
		sc = permissions.get_scope(u)
		if not (sc["entities"] or sc["employee"] or sc["agent"]):
			continue
		paths = {"owner_or_lead_owner": sum(1 for l in leads if u in (l.owner, l.lead_owner)),
				 "entity_wide_match": sum(1 for l in leads if sc["entity_wide"] and (l.get("dsa_business_owner") in sc["entity_wide"] or l.get("dsa_operating_entity") in sc["entity_wide"])),
				 "unit_match": sum(1 for l in leads if sc["level"] in ("unit", "entity") and l.get("dsa_assigned_unit") in sc["units"]),
				 "employee_match": sum(1 for l in leads if sc["employee"] and l.get("dsa_assigned_employee") == sc["employee"])}
		out[u] = paths
	frappe.local.flags.pop("dsa_scope_cache", None)
	return out


def dashboard_inventory():
	ws = frappe.get_all("Workspace", fields=["name", "module", "public", "is_hidden"], limit_page_length=0)
	dsa_ws = [w for w in ws if w.module == "DSA" or w.name.startswith("DSA")]
	cards = frappe.get_all("Number Card", filters={"module": "DSA"}, fields=["name", "type", "document_type", "function", "aggregate_function_based_on", "filters_json", "is_public"], limit_page_length=0)
	charts = frappe.get_all("Dashboard Chart", filters={"module": "DSA"}, fields=["name", "chart_type", "document_type", "group_by_based_on", "filters_json", "is_public"], limit_page_length=0)
	return {"workspaces_total": len(ws), "dsa_workspaces": [{**w, "roles": frappe.get_all("Has Role", filters={"parent": w.name, "parenttype": "Workspace"}, pluck="role")} for w in dsa_ws],
			"cards": cards, "charts": charts, "page_exists": bool(frappe.db.exists("Page", "dsa-dashboard"))}


def run(users_limit=None):
	import json
	rep = {"parent_child_scope": parent_child_scope(), "crm": crm_scope(), "commission": commission_scope(), "lead_visibility_paths": lead_visibility_reasons(),
		   "visibility": visibility_matrix(users_limit), "inventory": dashboard_inventory()}
	print(json.dumps(rep, indent=1, default=str))
	return rep
