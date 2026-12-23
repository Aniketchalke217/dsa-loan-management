"""Origin attribution vs. current ownership.

Origin fields (dsa_origin_*, dsa_lead_generating_*) are stamped once and are immutable: reassigning a lead,
deal, customer or application only changes the *current* fields.
"""
from __future__ import annotations

import frappe
from frappe import _

ORIGIN_FIELDS = ("dsa_origin_business_owner", "dsa_origin_operating_entity", "dsa_lead_generating_entity",
				 "dsa_lead_generating_employee", "dsa_origin_unit", "dsa_origin_franchise", "dsa_origin_agent")

# current-ownership field names per doctype
CURRENT = {
	"DSA Loan Application": dict(business_owner="business_owner", operating_entity="operating_entity",
								 unit="assigned_unit", employee="assigned_employee",
								 relationship_owner="customer_relationship_owner"),
	"CRM Lead": dict(business_owner="dsa_business_owner", operating_entity="dsa_operating_entity",
					 unit="dsa_assigned_unit", employee="dsa_assigned_employee"),
	"CRM Deal": dict(business_owner="dsa_business_owner", operating_entity="dsa_operating_entity",
					 unit="dsa_assigned_unit", employee="dsa_assigned_employee"),
}
SCOPE_FIELDS = ("business_owner", "operating_entity", "assigned_unit", "assigned_employee")
SCOPE_FIELDS_APP = SCOPE_FIELDS


def unit_ownership(unit: str) -> dict:
	"""Resolve business owner / operating entity and nearest franchise unit for a unit."""
	if not unit:
		return {}
	u = frappe.db.get_value("DSA Organizational Unit", unit,
							["entity", "business_owner", "operating_entity", "unit_type", "parent_unit",
							 "commission_arrangement"], as_dict=True)
	if not u:
		return {}
	franchise, cur, guard = None, unit, 0
	while cur and guard < 20:
		row = frappe.db.get_value("DSA Organizational Unit", cur, ["unit_type", "parent_unit"], as_dict=True)
		if row and row.unit_type == "Franchise":
			franchise = cur
			break
		cur, guard = row and row.parent_unit, guard + 1
	return dict(entity=u.entity, business_owner=u.business_owner or u.entity,
				operating_entity=u.operating_entity or u.entity, franchise=franchise,
				commission_arrangement=u.commission_arrangement)


def user_context(user: str | None = None) -> dict:
	"""Primary unit / employee / agent of a user, used to stamp origin on creation."""
	user = user or frappe.session.user
	ctx = dict(employee=None, unit=None, agent=None)
	employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
	if employee:
		ctx["employee"] = employee
		m = frappe.get_all("DSA Unit Membership", filters={"employee": employee, "status": "Active"},
						   fields=["organizational_unit", "is_primary"], order_by="is_primary desc, creation asc", limit=1)
		if m:
			ctx["unit"] = m[0].organizational_unit
	agent = frappe.db.get_value("DSA Agent", {"user": user, "status": "Active"},
								["name", "organizational_unit", "entity"], as_dict=True)
	if agent:
		ctx["agent"] = agent.name
		ctx["unit"] = ctx["unit"] or agent.organizational_unit
	return ctx


def stamp_origin(doc, user: str | None = None) -> None:
	"""Stamp origin + initial current ownership on a new Lead / Deal / Application (never overwrites origin)."""
	if doc.get("dsa_origin_unit") or doc.get("dsa_lead_generating_entity"):
		return  # already stamped (e.g. copied from lead)
	ctx = user_context(user)
	if not ctx["unit"]:
		return
	own = unit_ownership(ctx["unit"])
	if not own:
		return
	doc.dsa_origin_unit = ctx["unit"]
	doc.dsa_origin_business_owner = own["business_owner"]
	doc.dsa_origin_operating_entity = own["operating_entity"]
	doc.dsa_lead_generating_entity = own["operating_entity"]
	doc.dsa_lead_generating_employee = ctx["employee"]
	doc.dsa_origin_franchise = own["franchise"]
	doc.dsa_origin_agent = ctx["agent"]
	apply_current(doc, unit=ctx["unit"], employee=ctx["employee"], only_blank=True, own=own)


def apply_current(doc, unit=None, employee=None, only_blank=False, own=None):
	m = CURRENT.get(doc.doctype)
	if not m:
		return
	own = own or unit_ownership(unit)
	vals = {"unit": unit, "employee": employee}
	if own:
		vals.update(business_owner=own["business_owner"], operating_entity=own["operating_entity"])
		if m.get("relationship_owner"):
			vals["relationship_owner"] = own["operating_entity"]
	for key, value in vals.items():
		fn = m.get(key)
		if fn and value and not (only_blank and doc.get(fn)):
			doc.set(fn, value)


def complete_scope(doc) -> list[str]:
	"""FILL-ONLY completion of current ownership from the assigned unit: business owner / operating entity (and customer relationship
	owner on applications) are derived when blank. Explicit values are never overwritten. Returns the fields that were filled.
	Without this, a record created by a script / import / admin session with an assigned unit but no owner fields is invisible to every
	scoped user (permissions.py filters on those columns)."""
	m = CURRENT.get(doc.doctype)
	if not m or not doc.get(m["unit"]):
		return []
	own = unit_ownership(doc.get(m["unit"]))
	if not own:
		return []
	filled = []
	for key, value in (("business_owner", own.get("business_owner")), ("operating_entity", own.get("operating_entity")),
					   ("relationship_owner", own.get("operating_entity"))):
		fn = m.get(key)
		if fn and value and not doc.get(fn):
			doc.set(fn, value)
			filled.append(fn)
	return filled


def copy_origin(source, target) -> None:
	for fn in ORIGIN_FIELDS:
		if source.get(fn) and not target.get(fn):
			target.set(fn, source.get(fn))


def assert_origin_unchanged(doc) -> None:
	"""doc_events validate hook for CRM Lead/Deal (custom fields) and a belt-and-braces guard for Applications."""
	if doc.is_new():
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	for fn in ORIGIN_FIELDS:
		if (before.get(fn) or None) != (doc.get(fn) or None) and before.get(fn):
			frappe.throw(_("Original source attribution ({0}) cannot be changed. Reassign using the current-ownership fields.")
						 .format(frappe.bold(fn)), frappe.ValidationError)


def sync_scope_from_application(doc) -> None:
	"""Child transactional docs inherit scope from their application (server-side, not user editable)."""
	app = doc.get("application")
	if not app:
		return
	vals = frappe.db.get_value("DSA Loan Application", app, list(SCOPE_FIELDS), as_dict=True)
	if vals:
		for fn in SCOPE_FIELDS:
			doc.set(fn, vals.get(fn))


SCOPED_CHILDREN = ["DSA Loan Document", "DSA Lender Submission Document", "DSA Document Verification", "DSA Credit Bureau Request",
				   "DSA Credit Bureau Report", "DSA Risk Assessment", "DSA Application Bank Link", "DSA Loan Sanction",
				   "DSA Loan Agreement", "DSA Loan Disbursement", "DSA Commission", "DSA Commission Ledger",
				   "DSA Commission Settlement"]


def propagate_scope(application: str) -> None:
	vals = frappe.db.get_value("DSA Loan Application", application, list(SCOPE_FIELDS), as_dict=True)
	for dt in SCOPED_CHILDREN:
		meta = frappe.get_meta(dt)
		if meta.has_field("application"):
			frappe.db.set_value(dt, {"application": application}, vals, update_modified=False)
