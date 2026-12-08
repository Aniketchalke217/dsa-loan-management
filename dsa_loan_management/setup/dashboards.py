"""Number Cards, Dashboard Charts and the DSA workspace. Counts go through frappe.get_list, so every user sees
only what permissions.py allows. Idempotent."""
import json

import frappe

CARDS = [
	("DSA Total Leads", "CRM Lead", "Count", None, []),
	("DSA Qualified Leads", "CRM Lead", "Count", None, [["CRM Lead", "status", "=", "Qualified"]]),
	("DSA Active Applications", "DSA Loan Application", "Count", None, [["DSA Loan Application", "status", "not in", ["Closed", "Cancelled", "Rejected", "Internally Rejected"]]]),
	("DSA Rejected Applications", "DSA Loan Application", "Count", None, [["DSA Loan Application", "status", "in", ["Rejected", "Internally Rejected"]]]),
	("DSA Pending Approvals", "DSA Loan Application", "Count", None, [["DSA Loan Application", "status", "=", "Risk Assessment"]]),
	("DSA Applications With Pending Documents", "DSA Loan Application", "Count", None, [["DSA Loan Application", "pending_mandatory_documents", ">", 0]]),
	("DSA Sanctioned Amount", "DSA Loan Sanction", "Sum", "sanctioned_amount", [["DSA Loan Sanction", "docstatus", "=", 1], ["DSA Loan Sanction", "status", "in", ["Active", "Accepted"]]]),
	("DSA Disbursed Amount", "DSA Loan Disbursement", "Sum", "amount", [["DSA Loan Disbursement", "docstatus", "=", 1]]),
	("DSA Commission Earned", "DSA Commission", "Sum", "gross_commission", [["DSA Commission", "status", "!=", "Cancelled"]]),
	("DSA Commission Outstanding", "DSA Commission", "Sum", "outstanding_amount", [["DSA Commission", "status", "!=", "Cancelled"]]),
	("DSA Commission Received", "DSA Commission", "Sum", "received_amount", [["DSA Commission", "status", "!=", "Cancelled"]]),
]
CHARTS = [
	("DSA Applications by Status", "DSA Loan Application", "status", "Donut"),
	("DSA Lender Submissions by Status", "DSA Application Bank Link", "status", "Bar"),
	("DSA Applications by Lender", "DSA Application Bank Link", "lender", "Bar"),
	("DSA Commission by Status", "DSA Commission", "status", "Donut"),
]


def ensure_dashboards():
	for dt in ("Number Card", "Dashboard Chart", "Workspace"):
		if not frappe.db.exists("DocType", dt):
			return
	for label, dtype, fn, field, filters in CARDS:
		if not frappe.db.exists("DocType", dtype) or frappe.db.exists("Number Card", label):
			continue
		doc = {"doctype": "Number Card", "name": label, "label": label, "document_type": dtype, "function": fn, "type": "Document Type",
			   "is_public": 1, "show_percentage_stats": 0, "module": "DSA", "filters_json": json.dumps(filters)}
		if field:
			doc["aggregate_function_based_on"] = field
		frappe.get_doc(doc).insert(ignore_permissions=True)
	for label, dtype, field, kind in CHARTS:
		if frappe.db.exists("Dashboard Chart", label):
			continue
		frappe.get_doc({"doctype": "Dashboard Chart", "chart_name": label, "chart_type": "Group By", "document_type": dtype,
						"group_by_type": "Count", "group_by_based_on": field, "type": kind, "is_public": 1, "module": "DSA",
						"filters_json": "[]", "number_of_groups": 0}).insert(ignore_permissions=True)
	if not frappe.db.exists("Workspace", "DSA"):
		content = [{"id": "h1", "type": "header", "data": {"text": "<span class=\"h4\">DSA Loan Management</span>", "col": 12}}]
		for i, (label, *_r) in enumerate(CARDS):
			content.append({"id": f"nc{i}", "type": "number_card", "data": {"number_card_name": label, "col": 3}})
		for i, (label, *_r) in enumerate(CHARTS):
			content.append({"id": f"ch{i}", "type": "chart", "data": {"chart_name": label, "col": 6}})
		shortcuts = [("Loan Application", "DSA Loan Application"), ("Bank Link", "DSA Application Bank Link"), ("Commission", "DSA Commission"),
					 ("Lender", "DSA Lender"), ("Organizational Unit", "DSA Organizational Unit")]
		for i, (label, dt) in enumerate(shortcuts):
			content.append({"id": f"sc{i}", "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})
		frappe.get_doc({"doctype": "Workspace", "name": "DSA", "title": "DSA", "label": "DSA", "module": "DSA", "public": 1,
						"content": json.dumps(content),
						"number_cards": [{"number_card_name": c[0], "label": c[0]} for c in CARDS],
						"charts": [{"chart_name": c[0], "label": c[0]} for c in CHARTS],
						"shortcuts": [{"label": l, "type": "DocType", "link_to": dt, "doc_view": "List"} for l, dt in shortcuts]}
					   ).insert(ignore_permissions=True)
