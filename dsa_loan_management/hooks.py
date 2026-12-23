app_name = "dsa_loan_management"
app_title = "DSA"
app_publisher = "Aniket"
app_description = "DSA loan management system "
app_email = "aniket@gmail.com"
app_license = "mit"

required_apps = ["frappe", "erpnext", "crm"]

# Roles must exist before DocType permissions are synced (original behaviour preserved).
before_install = "dsa_loan_management.roles.ensure_dsa_roles"
before_migrate = [
    "dsa_loan_management.roles.ensure_dsa_roles",
    "dsa_loan_management.setup.install.ensure_custom_fields",
]
after_install = "dsa_loan_management.setup.install.after_install"
after_migrate = ["dsa_loan_management.setup.install.after_migrate"]

# Client scripts on standard (CRM) doctypes
doctype_js = {"CRM Deal": "public/js/crm_deal.js"}

# -- Server-side data isolation (see dsa_loan_management/permissions.py) -------------------------------
_scoped = [
	"DSA Loan Application", "DSA Loan Document", "DSA Document Verification", "DSA Credit Bureau Request",
	"DSA Credit Bureau Report", "DSA Risk Assessment", "DSA Application Bank Link", "DSA Loan Sanction", "DSA Loan Agreement",
	"DSA Loan Disbursement", "DSA Commission", "DSA Commission Ledger", "DSA Commission Settlement", "DSA Lender Submission Document",
	"DSA Commission Invoice", "DSA Lender Payout Statement", "DSA Commission Clawback", "DSA Commission Adjustment", "DSA Franchise Settlement", "CRM Lead", "CRM Deal",
	"Customer", "DSA Team", "DSA Agent", "DSA Entity", "DSA Organizational Unit", "DSA Unit Membership",
]
_slug = lambda dt: dt.lower().replace(" ", "_")
permission_query_conditions = {dt: f"dsa_loan_management.permissions.qc_{_slug(dt)}" for dt in _scoped}
has_permission = {dt: f"dsa_loan_management.permissions.hp_{_slug(dt)}" for dt in _scoped}

doc_events = {
	"CRM Lead": {"before_validate": "dsa_loan_management.events.stamp_lead_or_deal", "validate": "dsa_loan_management.events.validate_lead"},
	"CRM Deal": {"before_validate": "dsa_loan_management.events.stamp_lead_or_deal", "validate": "dsa_loan_management.events.validate_deal"},
	"Customer": {"validate": "dsa_loan_management.customers.customer_validate", "after_insert": "dsa_loan_management.customers.customer_after_save",
				 "on_update": "dsa_loan_management.customers.customer_after_save", "on_trash": "dsa_loan_management.customers.customer_on_trash"},
	"Contact": {"after_insert": "dsa_loan_management.customers.contact_after_save", "on_update": "dsa_loan_management.customers.contact_after_save"},
	"Sales Invoice": {"before_cancel": "dsa_loan_management.events.guard_dsa_voucher_cancel",
					  "on_submit": "dsa_loan_management.events.sales_invoice_on_submit", "on_trash": "dsa_loan_management.events.sales_invoice_on_trash"},
	"Purchase Invoice": {"before_cancel": "dsa_loan_management.events.guard_dsa_voucher_cancel"},
	"Payment Entry": {"before_cancel": "dsa_loan_management.events.guard_dsa_voucher_cancel"},
	"Journal Entry": {"before_cancel": "dsa_loan_management.events.guard_dsa_voucher_cancel"},
}

scheduler_events = {"daily": ["dsa_loan_management.tasks.daily"]}

# Extension points (empty by default; other apps register providers here)
# dsa_credit_bureau_providers = {"my_cibil": "my_app.cibil.MyCibilProvider"}
# dsa_lender_providers = {"hdfc_api": "my_app.hdfc.HdfcProvider"}
# Apps screen entry for the DSA business workbench
add_to_apps_screen = [
    {
        "name": "dsa_loan_management",
        "logo": "/assets/frappe/images/frappe-framework-logo.svg",
        "title": "DSA Loan Management",
        "route": "/desk/dsa-workbench",
        "has_permission": "dsa_loan_management.workbench.has_workbench_access",
    }
]
extend_doctype_class = {
	"CRM Lead": ["dsa_loan_management.display.CRMDisplay", "dsa_loan_management.engagement.LeadViews"],
	"CRM Deal": ["dsa_loan_management.display.CRMDisplay"],
}

boot_session = "dsa_loan_management.display.boot_titles"
app_include_js = ["/assets/dsa_loan_management/js/link_titles.js"]
