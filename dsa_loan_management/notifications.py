import frappe


def unit_chain(unit):
	"""The unit and its ancestors (a branch manager above the unit is a legitimate recipient)."""
	chain, cur, guard = [], unit, 0
	while cur and guard < 25:
		chain.append(cur)
		cur, guard = frappe.db.get_value("DSA Organizational Unit", cur, "parent_unit"), guard + 1
	return chain


def recipients_for(entity, unit, roles) -> list[str]:
	"""Enabled users holding one of `roles` who belong to the right organisation:
	entity-wide members of `entity`, or active members of `unit` / one of its ancestors. Never other entities."""
	if not entity:
		return []
	chain = unit_chain(unit) if unit else []
	members = frappe.get_all("DSA Unit Membership", filters={"entity": entity, "status": "Active"},
							 fields=["employee", "organizational_unit", "membership_role"])
	employees = {m.employee for m in members if m.membership_role in ("Owner", "Admin") or m.organizational_unit in chain}
	if not employees:
		return []
	users = {u for u in frappe.get_all("Employee", filters={"name": ("in", list(employees))}, pluck="user_id") if u}
	with_role = set(frappe.get_all("Has Role", filters={"role": ("in", list(roles)), "parenttype": "User", "parent": ("in", list(users) or [""])}, pluck="parent"))
	return sorted(u for u in with_role if frappe.db.get_value("User", u, "enabled") and u not in ("Administrator", "Guest"))


def notify(users, subject, doctype, name, message=None):
	"""In-app notification via Notification Log; failures are logged, never raised into business flows."""
	users = [u for u in set(users or []) if u]
	if not users:
		return
	try:
		from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
		enqueue_create_notification(users, {"type": "Alert", "document_type": doctype, "document_name": name,
											"subject": subject, "email_content": message or subject,
											"from_user": frappe.session.user})
	except Exception:
		frappe.log_error(title="DSA notify failed")


def employee_user(employee):
	return employee and frappe.db.get_value("Employee", employee, "user_id")
