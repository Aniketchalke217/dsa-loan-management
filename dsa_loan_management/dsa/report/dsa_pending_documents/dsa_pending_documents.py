import frappe
from frappe import _


LIMIT = 5000


def execute(filters=None):
	f = frappe._dict(filters or {})
	flt = {"is_mandatory": 1, "status": ("in", ("Pending", "Uploaded", "Rejected"))}
	if f.application: flt["application"] = f.application
	rows = frappe.get_list("DSA Loan Document", filters=flt, fields=["application", "customer_name", "party_role", "party_name", "document_type", "status", "assigned_employee", "modified"],
						   order_by="modified asc", limit_page_length=LIMIT + 1)
	msg = None
	if len(rows) > LIMIT:
		rows, msg = rows[:LIMIT], _("Showing the first {0} rows only. Filter by application to see more.").format(LIMIT)
	cols = [("application", "Application", "Link/DSA Loan Application", 160), ("customer_name", "Customer", "Data", 160), ("party_role", "Party", "Data", 100),
			("party_name", "Party Name", "Data", 140), ("document_type", "Document", "Link/DSA Document Type", 160), ("status", "Status", "Data", 90),
			("assigned_employee", "Assigned To", "Link/Employee", 120), ("modified", "Last Update", "Datetime", 140)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": c.split("/")[1] if "/" in c else None, "width": d} for a, b, c, d in cols], rows, msg
