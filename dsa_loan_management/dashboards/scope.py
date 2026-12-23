"""Permission-aware query layer for dashboards.

Rules (enforced here, not in the browser):
  * every business query is frappe.get_list(...) WITHOUT ignore_permissions, so permission_query_conditions and DocType
    permissions of permissions.py always apply; a DocType the caller may not read yields 'no access', never data;
  * entity / unit filters are validated against the caller's own scope before use (a forged filter raises PermissionError);
  * Administrator has no business dashboard (technical account), System Manager alone has none either (no DSA role);
  * only explicitly whitelisted aggregate fields are queried: never PAN, Aadhaar, income, bank or bureau fields.
"""
from __future__ import annotations

from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from dsa_loan_management import permissions

from . import calc

MAX_ROWS = 10000  # python-side aggregations are capped and the cap is reported to the UI


class Ctx:
	def __init__(self, user, roles, scope, today, date_from, date_to, preset, entity, unit, unit_set):
		self.user, self.roles, self.scope, self.today = user, roles, scope, today
		self.date_from, self.date_to, self.preset = date_from, date_to, preset
		self.entity, self.unit, self.unit_set = entity, unit, unit_set
		self.truncated: list[str] = []
		self.denied: set[str] = set()
		self.errors: list[str] = []

	@property
	def employee(self):
		return self.scope.get("employee")

	@property
	def agent(self):
		return self.scope.get("agent")


def _parse(filters) -> dict:
	if isinstance(filters, str):
		filters = frappe.parse_json(filters) if filters else {}
	return dict(filters or {})


def assert_business_user(user=None):
	user = user or frappe.session.user
	if user in ("Guest",) or not user:
		frappe.throw(_("Please log in."), frappe.PermissionError)
	if user == "Administrator":
		frappe.throw(_("Administrator is a technical account and has no business dashboard. Sign in as a DSA business user."), frappe.PermissionError)


def allowed_units(scope) -> set:
	"""Units the caller may choose in a filter: own units (+descendants) and every unit of entities where they are entity-wide."""
	units = set(scope["units"])
	if scope["entity_wide"]:
		units |= set(frappe.get_all("DSA Organizational Unit", filters={"entity": ("in", list(scope["entity_wide"]))}, pluck="name"))
	return units


def build_ctx(filters=None) -> Ctx:
	assert_business_user()
	f = _parse(filters)
	user = frappe.session.user
	scope = permissions.get_scope(user)
	today = getdate(nowdate())
	try:
		d_from = getdate(f["date_from"]) if f.get("date_from") else None
		d_to = getdate(f["date_to"]) if f.get("date_to") else None
		a, b = calc.period_bounds(f.get("period"), today, d_from, d_to)
	except (ValueError, TypeError) as e:
		frappe.throw(_("Invalid period: {0}").format(e), frappe.ValidationError)
	entity, unit, unit_set = f.get("entity") or None, f.get("unit") or None, None
	if entity and entity not in scope["entities"]:
		frappe.throw(_("You are not authorised to view data of entity {0}.").format(entity), frappe.PermissionError)
	if unit:
		ok = allowed_units(scope)
		if unit not in ok:
			frappe.throw(_("You are not authorised to view data of unit {0}.").format(unit), frappe.PermissionError)
		if entity and frappe.db.get_value("DSA Organizational Unit", unit, "entity") != entity:
			frappe.throw(_("The selected unit does not belong to the selected entity."), frappe.ValidationError)
		unit_set = permissions.descendant_units(unit) & ok
	label = f.get("period") if f.get("period") and not (d_from or d_to) else ("Custom" if (d_from or d_to) else "This Financial Year")
	return Ctx(user, set(scope["roles"]), scope, today, a, b, label, entity, unit, unit_set)


def _scope_filters(ctx: Ctx, doctype: str):
	"""Optional UI narrowing (entity / unit) using the same columns permissions.py uses for that DocType."""
	spec = permissions.SCOPED.get(doctype)
	if not spec:
		return [], []
	meta = frappe.get_meta(doctype)
	has = lambda c: bool(c) and (c in ("owner", "name") or meta.has_field(c))
	f, of = [], []
	if ctx.entity:
		cols = [c for c in spec.get("entities", ()) if has(c)]
		of += [[doctype, c, "=", ctx.entity] for c in cols]
	if ctx.unit_set and has(spec.get("unit")):
		f.append([doctype, spec["unit"], "in", sorted(ctx.unit_set)])
	return f, of


def lget(ctx: Ctx, doctype, filters=None, or_filters=None, fields=None, group_by=None, order_by=None, limit=0, date_field=None,
		 date_is_datetime=False, narrow=True):
	f, of = list(filters or []), list(or_filters or [])
	if narrow:
		sf, so = _scope_filters(ctx, doctype)
		f += sf; of += so
	if date_field:
		lo, hi = ctx.date_from, ctx.date_to
		if lo:
			f.append([doctype, date_field, ">=", f"{lo} 00:00:00" if date_is_datetime else str(lo)])
		if hi:
			f.append([doctype, date_field, "<=", f"{hi} 23:59:59" if date_is_datetime else str(hi)])
	try:
		rows = frappe.get_list(doctype, filters=f, or_filters=of or None, fields=fields, group_by=group_by, order_by=order_by,
							   limit_page_length=(limit + 1) if limit else 0)
	except frappe.PermissionError:
		ctx.denied.add(doctype)
		return []
	if limit and len(rows) > limit:
		rows = rows[:limit]
		ctx.truncated.append(doctype)
	return rows


def count(ctx, doctype, filters=None, **kw) -> int:
	rows = lget(ctx, doctype, filters, fields=[{"COUNT": "name", "as": "c"}], **kw)
	return int(rows[0].c) if rows else 0


def total(ctx, doctype, field, filters=None, **kw) -> float:
	rows = lget(ctx, doctype, filters, fields=[{"SUM": field, "as": "s"}], **kw)
	return float(rows[0].s or 0) if rows else 0.0


def group(ctx, doctype, field, filters=None, **kw):
	return lget(ctx, doctype, filters, fields=[f"{field} as k", {"COUNT": "name", "as": "c"}], group_by=field, **kw)


def has_read(doctype: str) -> bool:
	return bool(frappe.has_permission(doctype, "read"))


def labels(doctype: str, ids, field: str) -> dict:
	"""Display names for ids that came out of PERMITTED rows (names only; no other fields)."""
	ids = [i for i in set(ids) if i]
	if not ids:
		return {}
	return dict(frappe.db.get_values(doctype, {"name": ("in", ids)}, ["name", field]))


# --- isolated, identity-based aggregates (own earnings / own referrals) -----------------------------------------------
def own_commission_shares(ctx: Ctx):
	"""The caller's OWN commission shares (as DSA Agent or Employee beneficiary). Authorised by identity, not by doc-level
	permission: agents/executives get no read access to whole commission documents (that would reveal gross commission and other
	parties' shares), only to their own earnings. Returns [] when the caller is neither."""
	who = []
	if ctx.agent:
		who.append(("DSA Agent", ctx.agent))
	if ctx.employee:
		who.append(("Employee", ctx.employee))
	rows = []
	for doctype, name in who:
		rows += frappe.get_all("DSA Commission Share", filters={"beneficiary_doctype": doctype, "beneficiary": name,
							   "status": ("not in", ["Cancelled", "Superseded"]), "parenttype": "DSA Commission"},
							   fields=["amount", "paid_amount", "outstanding_amount"], limit_page_length=MAX_ROWS)
	return rows


def own_referral_leads(ctx: Ctx, status=None) -> int:
	"""Leads originated by the caller's DSA Agent record (count only; no lead data is returned)."""
	if not ctx.agent or not frappe.db.exists("DocType", "CRM Lead"):
		return 0
	f = {"dsa_origin_agent": ctx.agent}
	if status:
		f["status"] = status
	return frappe.db.count("CRM Lead", f)
