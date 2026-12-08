"""Move legacy flat accounting fields of DSA Settings into the per-company table. Never overwrites an existing row."""
import frappe


def execute():
    if not frappe.db.exists("DocType", "DSA Settings"):
        return

    fields = (
        "commission_expense_account",
        "cost_center",
        "sales_taxes_template",
        "tds_receivable_account",
    )

    legacy = {}
    for field in fields:
        result = frappe.db.sql(
            """
            SELECT value
            FROM `tabSingles`
            WHERE doctype = %s AND field = %s
            LIMIT 1
            """,
            ("DSA Settings", field),
            as_list=True,
        )
        legacy[field] = result[0][0] if result else None

    company = frappe.db.get_single_value("DSA Settings", "default_company")
    if not company or not any(legacy.values()):
        return

    s = frappe.get_doc("DSA Settings")
    if any(r.company == company for r in s.accounting):
        return

    s.append("accounting", {"company": company, **{k: v for k, v in legacy.items() if v}})
    try:
        s.save(ignore_permissions=True)
    except frappe.ValidationError:
        frappe.log_error(title="DSA patch: legacy accounting values belong to a different company; configure manually")
