import frappe


DSA_ROLES = ("DSA Organization Manager", "DSA Staff")


def ensure_dsa_roles() -> None:
    for role_name in DSA_ROLES:
        if frappe.db.exists("Role", role_name):
            continue

        frappe.get_doc(
            {
                "doctype": "Role",
                "role_name": role_name,
                "desk_access": 1,
            }
        ).insert(ignore_permissions=True)
