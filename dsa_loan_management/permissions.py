"""Server-side data isolation for the DSA app.

Reach is computed from active DSA Unit Memberships (Employee -> units) plus Frappe roles:
  entity-wide  : every record whose business owner / operating entity / relationship owner is one of the
                 user's entities (DSA Owner, DSA Admin, Credit Manager, Accounts Executive, or an Owner/Admin membership)
  unit-wide    : records assigned to the user's unit or any descendant unit (managers and processing roles)
  assigned-only: records assigned to the user's Employee, owned by the user, or (agents) tied to their DSA Agent
Administrator and System Manager bypass isolation (technical role) but get no sensitive field access.
Both list queries (permission_query_conditions) and single documents (has_permission) use the same rules.
"""
from __future__ import annotations

import frappe

from dsa_loan_management.roles import ASSIGNED_ONLY_ROLES, ENTITY_WIDE_ROLES, UNIT_WIDE_ROLES

# doctype -> column map. Missing keys are skipped.
SCOPED = {
	"DSA Loan Application": dict(entities=("business_owner", "operating_entity", "customer_relationship_owner"),
								 unit="assigned_unit", employee="assigned_employee", agent="dsa_agent"),
	"DSA Loan Document": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Document Verification": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Credit Bureau Request": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Credit Bureau Report": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Risk Assessment": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Application Bank Link": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Loan Sanction": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Loan Agreement": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Loan Disbursement": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Commission": dict(entities=("business_owner", "operating_entity", "commission_receiver_entity"),
						   unit="assigned_unit", employee="assigned_employee"),
	"DSA Commission Ledger": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Commission Settlement": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"CRM Lead": dict(entities=("dsa_business_owner", "dsa_operating_entity"), unit="dsa_assigned_unit",
					 employee="dsa_assigned_employee", user="lead_owner"),
	"CRM Deal": dict(entities=("dsa_business_owner", "dsa_operating_entity"), unit="dsa_assigned_unit",
					 employee="dsa_assigned_employee", user="deal_owner"),
	"Customer": dict(entities=("dsa_customer_relationship_owner",)),
	"DSA Lender Submission Document": dict(entities=("business_owner", "operating_entity"), unit="assigned_unit", employee="assigned_employee"),
	"DSA Commission Invoice": dict(entities=("receiver_entity",)),
	"DSA Lender Payout Statement": dict(entities=("receiver_entity",)),
	"DSA Commission Clawback": dict(entities=("business_owner", "operating_entity")),
	"DSA Commission Adjustment": dict(entities=("business_owner", "operating_entity")),
	"DSA Franchise Settlement": dict(entities=("franchise_entity", "receiver_entity")),
	# organisation structure: users see only their own entity's structure
	"DSA Team": dict(entities=("entity",), unit="organizational_unit"),
	"DSA Agent": dict(entities=("entity",), unit="organizational_unit", user="user"),
	"DSA Organizational Unit": dict(entities=("entity",), unit="name"),
	"DSA Entity": dict(entities_any=("name",)),
	"DSA Unit Membership": dict(entities=("entity",), unit="organizational_unit", employee="employee"),
}
# Customer is shared with ERPNext: only DSA-tagged customers are restricted, others fall through.
FALLTHROUGH_WHEN_UNTAGGED = {"Customer"}
LEGACY_GLOBAL_ORG_ROLES = ("DSA Organization Manager", "DSA Staff")  # preserved pre-existing org-structure visibility
ORG_STRUCTURE = {"DSA Entity", "DSA Organizational Unit", "DSA Unit Membership", "DSA Team", "DSA Agent"}


# System Manager is a technical role: it may administer configuration but must NOT be able to read customer financial
# or identity data just by holding that role. For these doctypes only real DSA scope grants access.
SENSITIVE_DOCTYPES = {
	"DSA Loan Document", "DSA Lender Submission Document", "DSA Document Verification", "DSA Credit Bureau Request",
	"DSA Credit Bureau Report", "DSA Risk Assessment", "DSA Loan Sanction", "DSA Loan Agreement", "DSA Loan Application",
	"DSA Commission Clawback", "DSA Lender Payout Statement",
}


def _bypass(user, doctype=None) -> bool:
	if user == "Administrator":
		return True
	if doctype in SENSITIVE_DOCTYPES:
		return False
	return "System Manager" in frappe.get_roles(user)


def get_scope(user: str | None = None) -> dict:
	"""Return {employee, agent, entities(set), entity_wide(set), units(set)} for the user (cached per request)."""
	user = user or frappe.session.user
	cache = frappe.local.flags.setdefault("dsa_scope_cache", {})
	if user in cache:
		return cache[user]
	roles = set(frappe.get_roles(user))
	scope = dict(user=user, employee=None, agent=None, entities=set(), entity_wide=set(), units=set(), roles=roles)
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
	scope["employee"] = employee
	if frappe.db.exists("DocType", "DSA Agent") and frappe.db.table_exists("DSA Agent"):
		scope["agent"] = frappe.db.get_value("DSA Agent", {"user": user, "status": "Active"}, "name")
		agent_entity = scope["agent"] and frappe.db.get_value("DSA Agent", scope["agent"], "entity")
		if agent_entity:
			scope["entities"].add(agent_entity)
	if employee:
		for m in frappe.get_all("DSA Unit Membership", filters={"employee": employee, "status": "Active"},
								fields=["entity", "organizational_unit", "membership_role"]):
			scope["entities"].add(m.entity)
			scope["units"].update(descendant_units(m.organizational_unit))
			if m.membership_role in ("Owner", "Admin"):
				scope["entity_wide"].add(m.entity)
	if roles & set(ENTITY_WIDE_ROLES):
		scope["entity_wide"].update(scope["entities"])
	if roles & {"Franchise Owner", "Franchise Manager"}:  # franchise-type entities are their own organisation
		scope["entity_wide"].update(e for e in scope["entities"] if frappe.db.get_value("DSA Entity", e, "entity_type") == "Franchise")
	scope["level"] = ("entity" if scope["entity_wide"] else
					  "unit" if roles & set(UNIT_WIDE_ROLES) else
					  "assigned" if roles & set(ASSIGNED_ONLY_ROLES) else "none")
	cache[user] = scope
	return scope


def descendant_units(unit: str) -> set:
	seen, frontier = {unit}, [unit]
	while frontier:
		children = frappe.get_all("DSA Organizational Unit", filters={"parent_unit": ("in", frontier)}, pluck="name")
		frontier = [c for c in children if c not in seen]
		seen.update(frontier)
	return seen


def _sql_in(table, col, values):
	return "`tab{0}`.`{1}` in ({2})".format(table, col, ", ".join(frappe.db.escape(v) for v in sorted(values)))


def build_conditions(doctype: str, user: str | None = None) -> str:
	user = user or frappe.session.user
	if _bypass(user, doctype):
		return ""
	spec = SCOPED[doctype]
	scope = get_scope(user)
	if doctype in ORG_STRUCTURE and set(LEGACY_GLOBAL_ORG_ROLES) & scope["roles"]:
		return ""
	meta = frappe.get_meta(doctype)
	has = lambda c: bool(c) and (c in ("owner", "name") or meta.has_field(c))
	parts = []
	for c in spec.get("entities_any", ()):
		if scope["entities"]:
			parts.append(_sql_in(doctype, c, scope["entities"]))
	ent_cols = [c for c in spec.get("entities", ()) if has(c)]
	if scope["entity_wide"] and ent_cols:
		parts += [_sql_in(doctype, c, scope["entity_wide"]) for c in ent_cols]
	if scope["level"] in ("unit", "entity") and has(spec.get("unit")) and scope["units"]:
		parts.append(_sql_in(doctype, spec["unit"], scope["units"]))
	if scope["employee"] and has(spec.get("employee")):
		parts.append("`tab{0}`.`{1}` = {2}".format(doctype, spec["employee"], frappe.db.escape(scope["employee"])))
	if scope["agent"] and has(spec.get("agent")):
		parts.append("`tab{0}`.`{1}` = {2}".format(doctype, spec["agent"], frappe.db.escape(scope["agent"])))
	if spec.get("user") and has(spec["user"]):
		parts.append("`tab{0}`.`{1}` = {2}".format(doctype, spec["user"], frappe.db.escape(user)))
	parts.append("`tab{0}`.`owner` = {1}".format(doctype, frappe.db.escape(user)))
	cond = "(" + " or ".join(parts) + ")"
	if doctype in FALLTHROUGH_WHEN_UNTAGGED:
		col = ent_cols[0] if ent_cols else None
		if col:
			cond = "(ifnull(`tab{0}`.`{1}`, '') = '' or {2})".format(doctype, col, cond)
	return cond


def doc_allowed(doc, user: str | None = None) -> bool:
	user = user or frappe.session.user
	doctype = doc.doctype
	if _bypass(user, doctype):
		return True
	spec, scope = SCOPED[doctype], get_scope(user)
	if doctype in ORG_STRUCTURE and set(LEGACY_GLOBAL_ORG_ROLES) & scope["roles"]:
		return True
	if doc.get("owner") == user:
		return True
	if any(doc.get(c) in scope["entities"] for c in spec.get("entities_any", ())):
		return True
	ents = [doc.get(c) for c in spec.get("entities", ()) if doc.get(c)]
	if doctype in FALLTHROUGH_WHEN_UNTAGGED and not ents:
		return True
	if scope["entity_wide"] and any(e in scope["entity_wide"] for e in ents):
		return True
	if scope["level"] in ("unit", "entity") and spec.get("unit") and doc.get(spec["unit"]) in scope["units"]:
		return True
	if scope["employee"] and spec.get("employee") and doc.get(spec["employee"]) == scope["employee"]:
		return True
	if scope["agent"] and spec.get("agent") and doc.get(spec["agent"]) == scope["agent"]:
		return True
	if spec.get("user") and doc.get(spec["user"]) == user:
		return True
	return False


def _make(doctype):
	def query_conditions(user=None):
		return build_conditions(doctype, user)

	def has_permission(doc, user=None, ptype=None, permission_type=None, **kwargs):
		if doc.get("__islocal") or not doc.get("name"):
			return True  # creation is governed by role permissions + validate-time scope stamping
		return doc_allowed(doc, user)
	return query_conditions, has_permission


def _slug(dt):
	return dt.lower().replace(" ", "_")


for _dt in SCOPED:  # exposes qc_<doctype> / hp_<doctype> for hooks.py
	_qc, _hp = _make(_dt)
	globals()["qc_" + _slug(_dt)] = _qc
	globals()["hp_" + _slug(_dt)] = _hp


def assert_role(*roles, throw=True) -> bool:
	"""Server-side role gate for whitelisted methods."""
	user = frappe.session.user
	ok = user == "Administrator" or bool(set(frappe.get_roles(user)) & set(roles))
	if not ok and throw:
		frappe.throw(frappe._("You do not have the required role for this action."), frappe.PermissionError)
	return ok


def mask(value: str | None, keep: int = 4) -> str:
	"""Mask all but the last `keep` characters; short values are fully masked (never echoed back)."""
	if not value:
		return ""
	value = str(value)
	if len(value) <= keep:
		return "X" * len(value)
	return "X" * (len(value) - keep) + value[-keep:]
