"""Whitelisted dashboard API. Authorisation: (1) business user (never Administrator), (2) role allows the dashboard,
(3) filters validated against the caller's scope, (4) every number comes from permission-aware queries (scope.py)."""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime

from dsa_loan_management import permissions

from . import calc, metrics
from .definitions import DASHBOARDS, dashboards_for
from .scope import Ctx, allowed_units, assert_business_user, build_ctx

FMT_FIELDTYPE = {"int": "Int", "currency": "Currency", "percent": "Percent", "days": "Float"}


def _allowed_keys():
	assert_business_user()
	return dashboards_for(frappe.get_roles())


def _assert_allowed(key):
	if key not in DASHBOARDS or key not in _allowed_keys():
		frappe.throw(_("You are not authorised to view this dashboard."), frappe.PermissionError)


@frappe.whitelist()
def get_dashboards():
	"""Dashboards the current user may open (based on ALL their roles)."""
	if frappe.session.user == "Administrator":
		return {"dashboards": [], "message": _("Administrator is a technical account and has no business dashboard. Sign in as a DSA business user.")}
	return {"dashboards": [{"key": k, "title": DASHBOARDS[k]["title"], "description": DASHBOARDS[k]["description"], "color": DASHBOARDS[k]["color"]}
						   for k in _allowed_keys()], "presets": list(calc.PRESETS)}


@frappe.whitelist()
def get_filter_options():
	"""Entities and units the caller may choose (derived from their own scope, not from a global list)."""
	assert_business_user()
	scope = permissions.get_scope()
	entities = frappe.get_all("DSA Entity", filters={"name": ("in", list(scope["entities"]) or [""])}, fields=["name", "entity_name", "entity_type"], order_by="entity_name")
	ids = sorted(allowed_units(scope))
	units = frappe.get_all("DSA Organizational Unit", filters={"name": ("in", ids or [""]), "status": "Active"}, fields=["name", "unit_name", "entity", "unit_type"], order_by="unit_name")
	return {"entities": entities, "units": units, "presets": list(calc.PRESETS)}


def _run(fn, ctx: Ctx, doctype=None):
	"""Run one widget; a failure in one widget never breaks the dashboard, and 'no access' is reported honestly."""
	try:
		out = fn(ctx)
	except frappe.PermissionError:
		return None, True, None
	except Exception:
		frappe.log_error(title=f"DSA dashboard widget failed: {getattr(fn, '__name__', fn)}")
		return None, False, _("Could not be calculated")
	return out, bool(doctype and doctype in ctx.denied), None


@frappe.whitelist()
def get_dashboard(key: str, filters=None):
	_assert_allowed(key)
	ctx = build_ctx(filters)
	d = DASHBOARDS[key]
	kpis, charts, tables, lists = [], [], [], []
	for k in d["kpis"]:
		m = metrics.KPIS[k]
		v, denied, err = _run(m["fn"], ctx, m["doctype"])
		kpis.append({"key": k, "label": m["label"], "fmt": m["fmt"], "value": None if denied or err else v, "denied": denied, "error": err,
					 "hint": m["hint"], "period": m["period"], "route": m["route"] or None})
	for k in d["charts"]:
		m = metrics.CHARTS[k]
		v, denied, err = _run(m["fn"], ctx, m["doctype"])
		charts.append({"key": k, "title": m["title"], "kind": m["kind"], "hint": m["hint"], "denied": denied, "error": err, **(v or {"labels": [], "datasets": []})})
	for k in d["tables"]:
		m = metrics.TABLES[k]
		v, denied, err = _run(m["fn"], ctx, m["doctype"])
		tables.append({"key": k, "title": m["title"], "denied": denied, "error": err, "columns": [list(c) for c in (v or {}).get("columns", [])], "rows": (v or {}).get("rows", [])})
	for k in d["lists"]:
		m = metrics.LISTS[k]
		v, denied, err = _run(m["fn"], ctx, m["doctype"])
		lists.append({"key": k, "title": m["title"], "denied": denied, "error": err, "items": v or []})
	links = [{"label": l, "route": r} for l, r in d["links"] if frappe.has_permission(r[1], "read")]
	return {"key": key, "title": d["title"], "description": d["description"], "color": d["color"], "generated_at": str(now_datetime()),
			"filters": {"period": ctx.preset, "date_from": str(ctx.date_from) if ctx.date_from else None, "date_to": str(ctx.date_to) if ctx.date_to else None,
						"entity": ctx.entity, "unit": ctx.unit},
			"kpis": kpis, "charts": charts, "tables": tables, "lists": lists, "links": links,
			"notes": ([_("Some figures were limited to the first {0} records: {1}").format(10000, ", ".join(sorted(set(ctx.truncated))))] if ctx.truncated else [])}


@frappe.whitelist()
def card(filters=None, **kwargs):
	"""Number Card (type Custom) endpoint. filters = {"metric": "<kpi key>"}; uses the caller's own permission scope."""
	f = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
	key = f.get("metric")
	m = metrics.KPIS.get(key)
	if not m:
		frappe.throw(_("Unknown dashboard metric."), frappe.ValidationError)
	assert_business_user()
	roles_for_metric = {r for d in DASHBOARDS.values() if key in d["kpis"] for r in d["roles"]}
	if not set(frappe.get_roles()) & roles_for_metric:
		frappe.throw(_("You are not authorised to view this metric."), frappe.PermissionError)
	ctx = build_ctx({"period": "This Financial Year"})
	value = m["fn"](ctx)
	if m["doctype"] in ctx.denied or (m["doctype"] and not frappe.has_permission(m["doctype"], "read")):
		frappe.throw(_("You do not have access to {0}.").format(m["doctype"]), frappe.PermissionError)  # never a misleading 0
	res = {"value": value or 0, "fieldtype": FMT_FIELDTYPE[m["fmt"]]}
	if m["route"].get("doctype"):
		res["route"] = ["List", m["route"]["doctype"]]
		res["route_options"] = m["route"].get("filters") or {}
	return res
