import frappe

# Original roles are preserved; the architecture roles are added.
DSA_ROLES = (
	"DSA Organization Manager",
	"DSA Staff",
	"DSA Owner",
	"DSA Admin",
	"Franchise Owner",
	"Franchise Manager",
	"Branch Manager",
	"Sales Manager",
	"Sales Executive",
	"Telecaller",
	"DSA Agent",
	"Document Executive",
	"Verification Executive",
	"Credit Manager",
	"Credit Analyst",
	"Loan Processing Executive",
	"Relationship Manager",
	"Legal Executive",
	"Technical Executive",
	"Accounts Executive",
)

# Role tiers used by dsa_loan_management.permissions for data reach.
ENTITY_WIDE_ROLES = ("DSA Owner", "DSA Admin", "Credit Manager", "Accounts Executive")
UNIT_WIDE_ROLES = (
	"Branch Manager", "Franchise Owner", "Franchise Manager", "Sales Manager", "Document Executive",
	"Verification Executive", "Credit Analyst", "Loan Processing Executive", "Legal Executive",
	"Technical Executive",
)
ASSIGNED_ONLY_ROLES = ("Sales Executive", "Telecaller", "Relationship Manager", "DSA Agent")

# Role Profiles bundle the standard roles CRM / ERPNext need with the DSA role.
ROLE_PROFILES = {
	"DSA Sales Executive": ("Sales Executive", "Sales User", "Employee"),
	"DSA Telecaller": ("Telecaller", "Sales User", "Employee"),
	"DSA Relationship Manager": ("Relationship Manager", "Sales User", "Employee"),
	"DSA Sales Manager": ("Sales Manager", "Employee"),
	"DSA Branch Manager": ("Branch Manager", "Sales User", "Employee"),
	"DSA Credit Manager": ("Credit Manager", "Credit Analyst", "Employee"),
	"DSA Accounts Executive": ("Accounts Executive", "Accounts User", "Employee"),
}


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
