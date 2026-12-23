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
	("DSA Commission Earned", "DSA Commission", "Sum", "gross_commission", [["DSA Commission", "status", "not in", ["Cancelled", "Superseded"]]]),
	("DSA Commission Outstanding", "DSA Commission", "Sum", "outstanding_amount", [["DSA Commission", "status", "not in", ["Cancelled", "Superseded"]]]),
	("DSA Commission Received", "DSA Commission", "Sum", "received_amount", [["DSA Commission", "status", "not in", ["Cancelled", "Superseded"]]]),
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


# =============================================================================================================== role dashboards
# Everything below is generated from dsa_loan_management.dashboards.definitions (single source of truth) and is idempotent.
STD_CARD_FIXES = {
	**{label: ([["DSA Commission", "status", "!=", "Cancelled"]], filters)
	   for label, dt, _, _, filters in CARDS if dt == "DSA Commission"},
	# existing standard cards whose definition counted the wrong things; fixed in place ONLY if still exactly as originally installed
	"DSA Applications With Pending Documents": (
		[["DSA Loan Application", "pending_mandatory_documents", ">", 0]],
		[["DSA Loan Application", "pending_mandatory_documents", ">", 0], ["DSA Loan Application", "status", "in", ["Draft", "Document Collection", "Document Verification"]]]),
	"DSA Sanctioned Amount": (
		[["DSA Loan Sanction", "docstatus", "=", 1], ["DSA Loan Sanction", "status", "in", ["Active", "Accepted"]]],
		[["DSA Loan Sanction", "docstatus", "=", 1], ["DSA Loan Sanction", "status", "=", "Accepted"]]),
}
# standard cards / charts that remain correct and are reused in the matching workspaces
# Standard (Document Type) Number Cards / Group-By charts answer an unauthorised user with 0 / empty instead of access-denied, so they are NOT
# placed on role workspaces. Role workspaces use the Custom cards below (they raise PermissionError); the legacy DSA workspace keeps the old ones.
REUSED_CARDS: dict = {}
REUSED_CHARTS: dict = {}
WS_PREFIX = "DSA "


def reconcile_standard_cards(commission_only=False):
	"""Fix known-wrong standard card filters in place, only when the stored filters equal the original installed value."""
	log = []
	for name, (orig, fixed) in STD_CARD_FIXES.items():
		if commission_only and orig[0][0] != "DSA Commission":
			continue
		if not frappe.db.exists("Number Card", name):
			continue
		cur = frappe.db.get_value("Number Card", name, "filters_json")
		try:
			cur_f = json.loads(cur or "[]")
		except ValueError:
			cur_f = None
		if cur_f == orig:
			frappe.db.set_value("Number Card", name, "filters_json", json.dumps(fixed))
			log.append(f"fixed {name}")
		elif cur_f != fixed:
			log.append(f"left {name} unchanged (customised)")
	return log


def _custom_card_name(key, label):
	return f"DSA KPI - {label}"


def ensure_custom_cards():
	from dsa_loan_management.dashboards import metrics
	from dsa_loan_management.dashboards.definitions import DASHBOARDS
	used = {k for d in DASHBOARDS.values() for k in d["kpis"]}
	names = {}
	for key in sorted(used):
		m = metrics.KPIS[key]
		name = _custom_card_name(key, m["label"])
		names[key] = name
		vals = {"label": name, "type": "Custom", "method": "dsa_loan_management.dashboards.api.card", "filters_json": json.dumps({"metric": key}),
				"is_public": 1, "show_percentage_stats": 0, "module": "DSA"}
		if frappe.db.exists("Number Card", name):
			doc = frappe.get_doc("Number Card", name)
			if any(doc.get(k) != v for k, v in vals.items()):
				doc.update(vals); doc.save(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "Number Card", "name": name, **vals}).insert(ignore_permissions=True)
	return names


def _block(kind, i, data):
	return {"id": f"{kind}{i}", "type": kind, "data": data}


def ensure_workspaces(card_names):
	from dsa_loan_management.dashboards.definitions import DASHBOARDS
	made = []
	for key, d in DASHBOARDS.items():
		title = WS_PREFIX + d["title"]
		cards = [(card_names[k], metrics_label(k)) for k in d["kpis"]]
		cards += [(c, c) for c in REUSED_CARDS.get(key, []) if frappe.db.exists("Number Card", c)]
		charts = [c for c in REUSED_CHARTS.get(key, []) if frappe.db.exists("Dashboard Chart", c)]
		shortcuts = [{"label": "Open Full Dashboard", "type": "URL", "url": f"/app/dsa-dashboard/{key}", "color": "blue"}]
		shortcuts += [{"label": l, "type": "DocType", "link_to": r[1], "doc_view": "List"} for l, r in d["links"] if r[0] == "List" and frappe.db.exists("DocType", r[1])]
		content = [_block("header", 0, {"text": f'<span class="h4">{d["title"]}</span>', "col": 12}),
				   _block("paragraph", 1, {"text": d["description"], "col": 12}),
				   _block("shortcut", 2, {"shortcut_name": "Open Full Dashboard", "col": 3})]
		content += [_block("number_card", 10 + i, {"number_card_name": n, "col": 3}) for i, (n, _l) in enumerate(cards)]
		content += [_block("chart", 40 + i, {"chart_name": c, "col": 6}) for i, c in enumerate(charts)]
		content += [_block("shortcut", 60 + i, {"shortcut_name": s["label"], "col": 3}) for i, s in enumerate(shortcuts[1:])]
		vals = {"title": title, "label": title, "module": "DSA", "public": 1, "indicator_color": d["color"].lower() if d["color"].lower() in ("blue", "green", "orange", "purple", "red", "gray", "cyan") else "blue", "content": json.dumps(content),
				"roles": [{"role": r} for r in d["roles"]],
				"number_cards": [{"number_card_name": n, "label": l} for n, l in cards], "charts": [{"chart_name": c, "label": c} for c in charts], "shortcuts": shortcuts}
		if frappe.db.exists("Workspace", title):
			doc = frappe.get_doc("Workspace", title)
			if doc.module != "DSA":
				continue  # never overwrite a workspace that is not ours
			doc.update(vals)
			doc.save(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "Workspace", "name": title, **vals}).insert(ignore_permissions=True)
		made.append(title)
	return made


def metrics_label(key):
	from dsa_loan_management.dashboards import metrics
	return metrics.KPIS[key]["label"]


def restrict_common_workspace():
	"""The pre-existing common 'DSA' workspace was public to everyone: limit it to users holding a DSA role (only if no roles are set)."""
	from dsa_loan_management.dashboards.definitions import ALL_ROLES
	from dsa_loan_management.roles import DSA_ROLES
	if frappe.db.exists("Workspace", "DSA") and not frappe.db.count("Has Role", {"parent": "DSA", "parenttype": "Workspace"}):
		doc = frappe.get_doc("Workspace", "DSA")
		for r in sorted(set(DSA_ROLES) | set(ALL_ROLES)):
			if frappe.db.exists("Role", r):
				doc.append("roles", {"role": r})
		doc.save(ignore_permissions=True)
		return True
	return False


def ensure_workbench_workspace():
	"""A small workspace so the Workbench is discoverable from the desk sidebar (restricted to DSA roles)."""
	from dsa_loan_management.roles import DSA_ROLES
	# Desk resolves workspace names before Pages, even on nested routes.
	title = "DSA Workbench Home"
	legacy = "DSA Workbench"
	if frappe.db.exists("Workspace", legacy):
		doc = frappe.get_doc("Workspace", legacy)
		if doc.module != "DSA" or not doc.public or frappe.db.exists("Workspace", title):
			frappe.throw("Resolve the DSA Workbench workspace name conflict before continuing.")
		doc.title = doc.label = title
		for shortcut in doc.shortcuts:
			if (shortcut.url or "").split("/")[0:3] == ["", "app", "dsa-workbench"]:
				shortcut.url = shortcut.url.replace("/app/", "/desk/", 1)
		doc.save(ignore_permissions=True)
		from frappe.model.rename_doc import rename_doc

		rename_doc("Workspace", legacy, title, force=True, ignore_permissions=True, show_alert=False)
		return title
	content = [{"id": "h", "type": "header", "data": {"text": '<span class="h4">DSA Workbench</span>', "col": 12}},
			   {"id": "p", "type": "paragraph", "data": {"text": "Guided loan applications, the Application 360 view, document upload and verification, lender actions and the accounts console.", "col": 12}},
			   {"id": "s0", "type": "shortcut", "data": {"shortcut_name": "Open Workbench", "col": 3}}, {"id": "s1", "type": "shortcut", "data": {"shortcut_name": "New Loan Application", "col": 3}},
			   {"id": "s2", "type": "shortcut", "data": {"shortcut_name": "Accounts Console", "col": 3}}]
	vals = {"title": title, "label": title, "module": "DSA", "public": 1, "content": json.dumps(content), "roles": [{"role": r} for r in DSA_ROLES if frappe.db.exists("Role", r)],
			"shortcuts": [{"label": "Open Workbench", "type": "URL", "url": "/desk/dsa-workbench"}, {"label": "New Loan Application", "type": "URL", "url": "/desk/dsa-workbench/new-application"},
						  {"label": "Accounts Console", "type": "URL", "url": "/desk/dsa-workbench/accounts"}]}
	if frappe.db.exists("Workspace", title):
		doc = frappe.get_doc("Workspace", title)
		if doc.module != "DSA":
			return None
		doc.update(vals); doc.save(ignore_permissions=True)
	else:
		frappe.get_doc({"doctype": "Workspace", "name": title, **vals}).insert(ignore_permissions=True)
	return title


def ensure_role_dashboards():
	for dt in ("Number Card", "Workspace", "Page"):
		if not frappe.db.exists("DocType", dt):
			return {}
	out = {"reconciled": reconcile_standard_cards()}
	names = ensure_custom_cards()
	out["workspaces"] = ensure_workspaces(names)
	out["common_workspace_restricted"] = restrict_common_workspace()
	out["workbench_workspace"] = ensure_workbench_workspace()
	return out
