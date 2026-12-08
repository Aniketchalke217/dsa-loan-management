"""Assignment automation: least-loaded ACTIVE sales/relationship member of the unit (or its sub-units) with an enabled user."""
import frappe

ASSIGNABLE = ("Sales Executive", "Relationship Manager")
OPEN_EXCLUDED = ("Closed", "Cancelled", "Rejected", "Internally Rejected", "Disbursed")


def pick_employee(unit: str):
	from dsa_loan_management.permissions import descendant_units
	units = list(descendant_units(unit))
	members = frappe.get_all("DSA Unit Membership", filters={"organizational_unit": ("in", units), "status": "Active",
							 "membership_role": ("in", ASSIGNABLE)}, pluck="employee")
	eligible = []
	for e in set(members):
		emp = frappe.db.get_value("Employee", e, ["status", "user_id"], as_dict=True)
		if emp and emp.status == "Active" and emp.user_id and frappe.db.get_value("User", emp.user_id, "enabled"):
			eligible.append(e)
	if not eligible:
		return None
	load = {e: frappe.db.count("DSA Loan Application", {"assigned_employee": e, "status": ("not in", OPEN_EXCLUDED)}) for e in eligible}
	return sorted(load, key=lambda e: (load[e], e))[0]


def auto_assign_application(doc) -> None:
	if doc.assigned_employee or not doc.assigned_unit:
		return
	if not frappe.db.get_single_value("DSA Settings", "auto_assign_enabled"):
		return
	emp = pick_employee(doc.assigned_unit)
	if emp:
		doc.assigned_employee = emp


def add_todo(doc, employee, description):
	user = employee and frappe.db.get_value("Employee", employee, "user_id")
	if not user:
		return
	from frappe.desk.form.assign_to import add
	try:
		add({"assign_to": [user], "doctype": doc.doctype, "name": doc.name, "description": description})
	except Exception:
		frappe.log_error(title="DSA assignment ToDo failed")
