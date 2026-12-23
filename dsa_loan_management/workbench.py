"""DSA Workbench backend: role-aware navigation, Application 360 view and guided task APIs.

Design rules
  * Frappe remains the single backend. Every write goes through the existing DocTypes and their controllers (validation, workflow, maker-checker).
  * No ignore_permissions on user data: document and field-level (permlevel) permissions are enforced by Frappe itself.
  * Money is never accepted from the browser except values a user legitimately types (requested amount); every derived amount (EMI, FOIR,
    commission, GST, totals) is calculated by the controllers.
  * Idempotent creation: repeated calls with the same idempotency key return the original record.
"""
from __future__ import annotations

import json

import frappe
from frappe import _
from dsa_loan_management.display import add_names
from frappe.utils import flt

from dsa_loan_management import api as app_api
from dsa_loan_management import attribution, automation, customers, permissions, workflow
from dsa_loan_management.dashboards.definitions import DASHBOARDS, dashboards_for

APP = "DSA Loan Application"
TERMINAL = ("Closed", "Cancelled", "Rejected", "Internally Rejected")
STAGES = ["Document Collection", "Document Verification", "Credit Verification", "Risk Assessment", "Internally Approved", "Lender Submission", "Sanctioned",
		  "Agreement Processing", "Ready for Disbursement", "Disbursed", "Closed"]
STAGE_ALIAS = {"Partially Disbursed": "Disbursed", "Internally Rejected": "Risk Assessment", "Rejected": "Lender Submission"}
LOAN_FIELDS = {"loan_product", "requested_amount", "tenure_months", "purpose", "property_value", "property_city", "property_state", "property_pincode"}
PARTY_FIELDS = {"full_name", "relationship", "mobile_no", "email_id", "date_of_birth", "pan_number", "aadhaar_last4", "employment_type", "employer_name",
				"employment_years", "monthly_income", "existing_monthly_emi", "residential_address", "city", "state", "pincode"}
SENSITIVE = {"pan_number", "aadhaar_last4", "monthly_income", "existing_monthly_emi", "applicant_pan", "verified_monthly_income"}

NAV = [  # (group, label, doctype or None, route, new_route)
	("Home", "Dashboards", None, ["dsa-dashboard"], None),
	("Sales", "Leads", "CRM Lead", ["List", "CRM Lead"], ["Form", "CRM Lead", "new"]),
	("Sales", "Deals", "CRM Deal", ["List", "CRM Deal"], None),
	("Sales", "Customers", "Customer", ["List", "Customer"], None),
	("Sales", "Follow-ups (tasks)", "CRM Task", ["List", "CRM Task"], None),
	("Loan Applications", "All Applications", APP, ["List", APP], None),
	("Loan Applications", "New Application (guided)", APP, ["dsa-workbench", "new-application"], None),
	("Documents", "Loan Documents", "DSA Loan Document", ["List", "DSA Loan Document"], None),
	("Documents", "Lender Requirements", "DSA Lender Submission Document", ["List", "DSA Lender Submission Document"], None),
	("Documents", "Verifications", "DSA Document Verification", ["List", "DSA Document Verification"], None),
	("Credit & Risk", "Bureau Requests", "DSA Credit Bureau Request", ["List", "DSA Credit Bureau Request"], ["Form", "DSA Credit Bureau Request", "new"]),
	("Credit & Risk", "Bureau Reports", "DSA Credit Bureau Report", ["List", "DSA Credit Bureau Report"], None),
	("Credit & Risk", "Risk Assessments", "DSA Risk Assessment", ["List", "DSA Risk Assessment"], ["Form", "DSA Risk Assessment", "new"]),
	("Lenders", "Lenders", "DSA Lender", ["List", "DSA Lender"], None),
	("Lenders", "Lender Products", "DSA Lender Loan Product", ["List", "DSA Lender Loan Product"], None),
	("Lenders", "Lender Submissions", "DSA Application Bank Link", ["List", "DSA Application Bank Link"], None),
	("Lenders", "Sanctions", "DSA Loan Sanction", ["List", "DSA Loan Sanction"], None),
	("Lenders", "Agreements", "DSA Loan Agreement", ["List", "DSA Loan Agreement"], None),
	("Lenders", "Disbursements", "DSA Loan Disbursement", ["List", "DSA Loan Disbursement"], None),
	("Commission & Accounts", "Commissions", "DSA Commission", ["List", "DSA Commission"], None),
	("Commission & Accounts", "Commission Rules", "DSA Commission Rule", ["List", "DSA Commission Rule"], None),
	("Commission & Accounts", "Commission Invoices", "DSA Commission Invoice", ["List", "DSA Commission Invoice"], ["Form", "DSA Commission Invoice", "new"]),
	("Commission & Accounts", "Lender Payout Statements", "DSA Lender Payout Statement", ["List", "DSA Lender Payout Statement"], ["Form", "DSA Lender Payout Statement", "new"]),
	("Commission & Accounts", "Clawbacks", "DSA Commission Clawback", ["List", "DSA Commission Clawback"], None),
	("Commission & Accounts", "Adjustments", "DSA Commission Adjustment", ["List", "DSA Commission Adjustment"], None),
	("Commission & Accounts", "Franchise Settlements", "DSA Franchise Settlement", ["List", "DSA Franchise Settlement"], ["Form", "DSA Franchise Settlement", "new"]),
	("Commission & Accounts", "Agent / Employee Payouts", "DSA Commission Settlement", ["List", "DSA Commission Settlement"], None),
	("Commission & Accounts", "Accounts Console", "DSA Commission", ["dsa-workbench", "accounts"], None),
	("Organisation", "Entities", "DSA Entity", ["List", "DSA Entity"], None),
	("Organisation", "Units & Branches", "DSA Organizational Unit", ["List", "DSA Organizational Unit"], None),
	("Organisation", "Memberships", "DSA Unit Membership", ["List", "DSA Unit Membership"], None),
	("Organisation", "Teams", "DSA Team", ["List", "DSA Team"], None),
	("Organisation", "Agents", "DSA Agent", ["List", "DSA Agent"], None),
	("Organisation", "Users", "User", ["List", "User"], None),
	("Settings", "DSA Settings", "DSA Settings", ["Form", "DSA Settings"], None),
	("Settings", "Notifications", "Notification Log", ["List", "Notification Log"], None),
]


def _can(doctype, ptype="read"):
	try:
		return bool(frappe.has_permission(doctype, ptype))
	except Exception:  # unknown DocType on this site (e.g. CRM not installed)
		return False


@frappe.whitelist()
def get_navigation():
	"""Menu entries the caller may open. Visibility = real DocType permission; hiding is convenience, the server enforces access."""
	if frappe.session.user in ("Guest",):
		frappe.throw(_("Please log in."), frappe.PermissionError)
	groups: dict[str, list] = {}
	for group, label, dt, route, new_route in NAV:
		if route[0] == "dsa-dashboard":
			if not dashboards_for(frappe.get_roles()) or frappe.session.user == "Administrator":
				continue
		elif dt and not _can(dt):
			continue
		item = {"label": label, "route": route}
		if new_route and dt and _can(dt, "create"):
			item["new_route"] = new_route
		groups.setdefault(group, []).append(item)
	reports = []
	roles = set(frappe.get_roles())
	for r in frappe.get_all("Report", filters={"module": "DSA", "disabled": 0}, fields=["name", "ref_doctype", "report_type"], order_by="name"):
		allowed = set(frappe.get_all("Has Role", filters={"parent": r.name, "parenttype": "Report"}, pluck="role"))
		if (not allowed or allowed & roles) and _can(r.ref_doctype):
			reports.append({"label": r.name, "route": ["query-report", r.name]})
	if reports:
		groups["Reports"] = reports
	return {"groups": [{"name": g, "items": i} for g, i in groups.items()], "user": frappe.session.user, "full_name": frappe.utils.get_fullname()}


def has_workbench_access() -> bool:
	"""Apps-screen visibility hook: any DSA role (Administrator keeps the technical desk, not the business workbench)."""
	from dsa_loan_management.roles import DSA_ROLES
	return frappe.session.user != "Administrator" and bool(set(frappe.get_roles()) & set(DSA_ROLES))


# --------------------------------------------------------------------------------------------------------- Application 360
def _stage_tracker(status, prior=None):
	"""Lifecycle stepper. Parallel states are mapped to the stage they sit at; a held / cancelled case shows the stage it was at."""
	cur = status if status in STAGES else STAGE_ALIAS.get(status)
	flag = None
	if status in ("On Hold", "Cancelled"):
		cur, flag = (prior if prior in STAGES else STAGE_ALIAS.get(prior)), status
	elif status in ("Internally Rejected", "Rejected"):
		flag = status
	pos = STAGES.index(cur) if cur in STAGES else -1
	out = []
	for i, s_ in enumerate(STAGES):
		state = "done" if status == "Closed" or i < pos else ("current" if i == pos else "todo")
		out.append({"stage": s_, "state": state})
	if status == "Draft":
		out[0]["state"] = "next"
	return {"stages": out, "flag": flag}


def _actions(doc):
	s = doc.status
	acts = []
	if s == "Draft":
		acts += [{"key": "start_processing", "label": "Start Processing", "style": "primary"}]
	if s in ("Document Collection", "Document Verification", "Credit Verification", "Risk Assessment"):
		acts.append({"key": "generate_checklist", "label": "Refresh Document Checklist"})
	if s == "Credit Verification":
		acts.append({"key": "new_bureau_request", "label": "New Bureau Request"})
	if s == "Risk Assessment":
		acts.append({"key": "new_risk_assessment", "label": "New Risk Assessment", "style": "primary"})
	if s in ("Internally Approved", "Lender Submission", "Rejected", "Sanctioned", "Agreement Processing", "Ready for Disbursement", "Partially Disbursed"):
		acts.append({"key": "new_lender_submission", "label": "Add Lender Submission"})
	if s == "Disbursed":
		acts.append({"key": "close", "label": "Close Application"})
	if s == "Internally Rejected":
		acts.append({"key": "reopen_risk", "label": "Re-open Risk Assessment"})
	for action in workflow.control_actions(doc):
		key, label = {"On Hold": ("hold", "Put On Hold"), "Resume": ("resume", "Resume"),
					  "Cancelled": ("cancel", "Cancel Application")}[action]
		acts.append({"key": key, "label": label, "style": "danger" if key == "cancel" else ""})
	return acts


def _link_actions(status):
	return {"Draft": ["submit_to_lender", "withdraw"], "Submitted": ["raise_query", "mark_under_review", "record_rejection", "new_sanction", "withdraw"],
			"Under Review": ["raise_query", "record_rejection", "new_sanction", "withdraw"], "Query Raised": ["respond_query", "record_rejection", "withdraw"],
			"Sanctioned": ["new_agreement", "withdraw"], "Agreement Pending": ["open_agreement"], "Agreement Executed": ["new_disbursement"],
			"Partially Disbursed": ["new_disbursement"]}.get(status, [])


def _safe_versions(doc):
	"""Audit trail from Frappe's Version log; values of sensitive fields are never shown."""
	out = []
	for v in frappe.get_all("Version", filters={"ref_doctype": doc.doctype, "docname": doc.name}, fields=["creation", "owner", "data"], order_by="creation desc", limit_page_length=40):
		try:
			data = json.loads(v.data or "{}")
		except ValueError:
			continue
		for f, old, new in data.get("changed", []):
			if f in ("modified", "modified_by", "lender_summary", "lender_submission_count", "pending_mandatory_documents"):
				continue
			hide = f in SENSITIVE
			out.append({"when": str(v.creation), "who": v.owner, "text": f"{frappe.unscrub(f)} changed" + ("" if hide else f": {old or '-'} -> {new or '-'}")})
	return out[:60]


def _rows(ctx_doctype, filters, fields, order="creation asc", limit=200):
	if not _can(ctx_doctype):
		return {"denied": True, "rows": []}
	return {"denied": False, "rows": frappe.get_list(ctx_doctype, filters=filters, fields=fields, order_by=order, limit_page_length=limit)}


@frappe.whitelist()
def get_application_360(name: str):
	doc = frappe.get_doc(APP, name)
	doc.check_permission("read")  # same rule as the hooks: out-of-scope records raise PermissionError
	d = frappe.get_doc(APP, name)
	d.apply_fieldlevel_read_permissions()
	labels = lambda dt, ids, fld: dict(frappe.db.get_values(dt, {"name": ("in", [i for i in ids if i] or [""])}, ["name", fld]))
	emp = labels("Employee", [d.assigned_employee], "employee_name")
	unit = labels("DSA Organizational Unit", [d.assigned_unit], "unit_name")
	parties = []
	for table in ("applicants", "co_applicants", "guarantors"):
		for r in d.get(table) or []:
			parties.append({"role": r.party_role, "name": r.full_name, "relationship": r.relationship, "employment": r.employment_type, "employer": r.employer_name,
							"city": r.city, "pan": permissions.mask(r.pan_number) if r.get("pan_number") else None,
							"income": r.get("monthly_income") if r.get("monthly_income") is not None else None, "sensitive_visible": r.get("pan_number") is not None})
	links = _rows("DSA Application Bank Link", {"application": name}, ["name", "lender", "scheme_name", "lender_branch", "status", "lender_reference",
							"requested_amount", "submission_date", "sanctioned_amount", "total_disbursed", "disbursement_status", "agreement_status", "pending_lender_documents", "sanction", "agreement", "rejection_reason"])["rows"]
	for l in links:
		ldoc = frappe.get_doc("DSA Application Bank Link", l.name)
		l["queries"] = [{"row": q.name, "query": q.query, "status": q.status, "response": q.response, "raised_on": str(q.raised_on or "")} for q in ldoc.queries]
		l["actions"] = _link_actions(l.status)
	docs = _rows("DSA Loan Document", {"application": name}, ["name", "document_type", "party_role", "party_name", "status", "is_mandatory", "file", "uploaded_on", "rejection_reason"], "is_mandatory desc, creation asc")
	ldocs = _rows("DSA Lender Submission Document", {"application": name}, ["name", "bank_link", "lender", "document_type", "party_name", "status", "is_mandatory", "file", "attempt_no", "rejection_reason"], "bank_link, creation asc", 500)
	sanctions = _rows("DSA Loan Sanction", {"application": name, "docstatus": ("<", 2)}, ["name", "lender", "status", "sanctioned_amount", "interest_rate", "tenure_months", "emi", "valid_till", "disbursed_amount", "pending_amount"])
	agreements = _rows("DSA Loan Agreement", {"application": name}, ["name", "lender", "status", "agreement_number", "agreement_date"])
	disb = _rows("DSA Loan Disbursement", {"application": name, "docstatus": ("<", 2)}, ["name", "lender", "tranche_no", "amount", "disbursement_date", "status", "utr_number", "reconciled"], "tranche_no asc, creation asc")
	coms = _rows("DSA Commission", {"application": name, "status": ("not in", ["Cancelled", "Superseded"])}, ["name", "lender", "status", "disbursed_amount", "gross_commission", "invoice_total", "received_amount", "outstanding_amount", "sales_invoice"])
	add_names(links + [r for section in (ldocs, sanctions, agreements, disb, coms)
						for r in section.get("rows", [])], "lender", "DSA Lender")
	add_names(docs.get("rows", []) + ldocs.get("rows", []), "document_type", "DSA Document Type")
	ownership = {key: d.get(key) for key in ("business_owner", "operating_entity", "loan_product", "dsa_agent")}
	for key, dt in (("business_owner", "DSA Entity"), ("operating_entity", "DSA Entity"),
					("loan_product", "DSA Loan Product"), ("dsa_agent", "DSA Agent")):
		add_names([ownership], key, dt)
	ownership["business_model"] = frappe.db.get_value("DSA Organizational Unit", d.assigned_unit, "business_model") if d.assigned_unit else None
	cb = [{"stage": h.to_status, "from": h.from_status, "by": h.changed_by, "when": str(h.changed_on), "remarks": h.remarks} for h in d.status_log]
	comments = frappe.get_all("Comment", filters={"reference_doctype": APP, "reference_name": name, "comment_type": "Comment"}, fields=["owner", "creation", "content"], order_by="creation desc", limit_page_length=30)
	return {
		"name": d.name, "status": d.status, "tracker": _stage_tracker(d.status, (d.status_log[-2].to_status if d.status in ("On Hold", "Cancelled") and len(d.status_log) > 1 else None)), "actions": _actions(d),
		"summary": {**ownership, "customer": d.customer, "customer_name": d.customer_name, "loan_product": d.loan_product, "loan_type": d.loan_type, "requested_amount": d.requested_amount,
					"tenure_months": d.tenure_months, "purpose": d.purpose, "property_value": d.property_value, "property_city": d.property_city, "property_state": d.property_state,
					"lead_source": d.lead_source, "crm_lead": d.crm_lead, "crm_deal": d.crm_deal, "assigned_employee": emp.get(d.assigned_employee, d.assigned_employee),
					"assigned_unit": unit.get(d.assigned_unit, d.assigned_unit), "dsa_agent": d.dsa_agent, "internal_approval": d.internal_approval_status,
					"pending_documents": d.pending_mandatory_documents, "lender_summary": d.lender_summary, "sanctioned_amount": d.sanctioned_amount,
					"disbursed_amount": d.disbursed_amount, "created": str(d.creation), "modified": str(d.modified), "owner": d.owner},
		"parties": parties, "documents": docs, "lender_documents": ldocs, "lender_submissions": links, "sanctions": sanctions, "agreements": agreements,
		"disbursements": disb, "commissions": coms, "timeline": {"status": cb, "changes": _safe_versions(doc), "comments": comments},
		"can_edit_draft": d.status == "Draft" and bool(frappe.has_permission(APP, "write", doc)),
	}


# --------------------------------------------------------------------------------------------------------- task APIs
@frappe.whitelist()
def application_action(name: str, action: str, reason: str | None = None):
	"""Thin dispatcher over the existing authorised APIs (they check permission, role and state)."""
	frappe.get_doc(APP, name).check_permission("read")
	if action == "start_processing":
		return app_api.start_processing(name)
	if action == "generate_checklist":
		return app_api.generate_document_checklist(name)
	if action in ("hold", "cancel", "resume"):
		to = {"hold": "On Hold", "cancel": "Cancelled"}.get(action)
		if action == "resume":
			to = "Resume"
		return app_api.change_application_status(name, to, reason)
	if action == "close":
		return app_api.close_application(name, reason)
	if action == "reopen_risk":
		return app_api.change_application_status(name, "Risk Assessment", reason)
	frappe.throw(_("Unknown action."), frappe.ValidationError)


@frappe.whitelist()
def link_action(link: str, action: str, query: str | None = None, row_name: str | None = None, response: str | None = None, reason: str | None = None,
				lender_reference: str | None = None):
	doc = frappe.get_doc("DSA Application Bank Link", link)
	doc.check_permission("read")
	if action == "submit_to_lender":
		return doc.submit_to_lender(lender_reference)
	if action == "raise_query":
		return doc.raise_query(query)
	if action == "respond_query":
		return doc.respond_query(row_name, response)
	if action == "mark_under_review":
		return doc.mark_under_review()
	if action == "record_rejection":
		return doc.record_rejection(reason)
	if action == "withdraw":
		return doc.withdraw(reason)
	frappe.throw(_("Unknown action."), frappe.ValidationError)


@frappe.whitelist()
def attach_document_file(doctype: str, name: str, file_url: str):
	"""Attach an already-uploaded PRIVATE file to a checklist item through the controller (status becomes Uploaded)."""
	if doctype not in ("DSA Loan Document", "DSA Lender Submission Document"):
		frappe.throw(_("Not a document checklist item."), frappe.ValidationError)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")
	f = frappe.db.get_value("File", {"file_url": file_url}, ["name", "is_private", "owner", "attached_to_doctype", "attached_to_name"], as_dict=True)
	if not f or not f.is_private:
		frappe.throw(_("The file must exist and be private."), frappe.ValidationError)
	if f.owner != frappe.session.user:
		frappe.throw(_("You can only attach files you uploaded."), frappe.PermissionError)
	if f.attached_to_name and (f.attached_to_doctype, f.attached_to_name) != (doctype, name):
		frappe.throw(_("This file is attached to another record."), frappe.ValidationError)
	doc.file = file_url
	doc.save()
	frappe.db.set_value("File", f.name, {"attached_to_doctype": doctype, "attached_to_name": name}, update_modified=False)
	return {"name": doc.name, "status": doc.status}


@frappe.whitelist()
def verify_document(kind: str, name: str, result: str, remarks: str | None = None):
	"""Create a Document Verification record (maker-checker and role checks are in its controller)."""
	if kind == "application":
		dt, field = "DSA Loan Document", "loan_document"
	elif kind == "lender":
		dt, field = "DSA Lender Submission Document", "submission_document"
	else:
		frappe.throw(_("Unknown document kind."), frappe.ValidationError)
	target = frappe.get_doc(dt, name)
	target.check_permission("read")
	v = frappe.get_doc({"doctype": "DSA Document Verification", "application": target.application, field: name, "result": result, "remarks": remarks,
						"verification_method": "Manual Review"})
	v.insert()
	return {"verification": v.name, "status": frappe.db.get_value(dt, name, "status")}


# --------------------------------------------------------------------------------------------------------- guided creation
def _clean_party(row: dict, role: str) -> dict:
	out = {k: v for k, v in (row or {}).items() if k in PARTY_FIELDS and v not in (None, "")}
	out["party_role"] = role
	return out


def _parse(v):
	return json.loads(v) if isinstance(v, str) else (v or {})


def _resolve_unit(unit):
	from dsa_loan_management.dashboards.scope import allowed_units
	ctx = attribution.user_context()
	unit = unit or ctx["unit"]
	if not unit:
		frappe.throw(_("You are not a member of any organisational unit. Ask an administrator to add your membership or select a unit."), frappe.ValidationError)
	scope = permissions.get_scope()
	if frappe.session.user != "Administrator" and unit not in allowed_units(scope):
		frappe.throw(_("You cannot create applications for unit {0}.").format(unit), frappe.PermissionError)
	return unit, ctx


@frappe.whitelist()
def create_application(payload, idempotency_key: str | None = None):
	"""Guided creation: customer get-or-create (DB-level duplicate protection), ownership derived from the unit, application saved as Draft.
	Idempotent per (user, key). Backend validation only; no calculated money comes from the browser."""
	frappe.has_permission(APP, "create", throw=True)
	p = _parse(payload)
	key = f"idem::create_application::{frappe.session.user}::{idempotency_key}" if idempotency_key else None
	if key:
		prior = frappe.db.get_value("DSA Automation Log", key, ["reference_name", "status"], as_dict=True)
		if prior and prior.reference_name and frappe.db.exists(APP, prior.reference_name):
			return {"name": prior.reference_name, "created": False, "status": frappe.db.get_value(APP, prior.reference_name, "status")}
	unit, uctx = _resolve_unit(p.get("assigned_unit"))
	own = attribution.unit_ownership(unit)
	c, loan = p.get("customer") or {}, p.get("loan") or {}
	lead_name = p.get("crm_lead")
	origin, lead = {}, None
	if lead_name:
		lead = frappe.get_doc("CRM Lead", lead_name)
		lead.check_permission("read")
		tmp = frappe._dict()
		attribution.copy_origin(lead, tmp)
		origin = {k: v for k, v in tmp.items() if v}
		c = {"full_name": c.get("full_name") or f"{lead.get('first_name') or ''} {lead.get('last_name') or ''}".strip(), "mobile_no": c.get("mobile_no") or lead.get("mobile_no"),
			 "email_id": c.get("email_id") or lead.get("email"), "pan_number": c.get("pan_number")}
	if not origin:
		origin = {"dsa_origin_business_owner": own.get("business_owner"), "dsa_origin_operating_entity": own.get("operating_entity"), "dsa_lead_generating_entity": own.get("operating_entity"),
				  "dsa_lead_generating_employee": uctx.get("employee"), "dsa_origin_unit": unit, "dsa_origin_franchise": own.get("franchise"), "dsa_origin_agent": uctx.get("agent")}
	if not c.get("full_name"):
		frappe.throw(_("Customer name is required."), frappe.ValidationError)
	cust = customers.get_or_create_customer(c["full_name"], c.get("mobile_no"), c.get("email_id"), c.get("pan_number"), {"relationship_owner": own.get("operating_entity")}, origin)
	unknown = set(loan) - LOAN_FIELDS
	if unknown:
		frappe.throw(_("Unexpected fields: {0}").format(", ".join(sorted(unknown))), frappe.ValidationError)
	dup = frappe.db.get_value(APP, {"customer": cust, "loan_product": loan.get("loan_product"), "requested_amount": flt(loan.get("requested_amount")),
									"status": ("not in", list(TERMINAL))}, "name")
	if dup:
		frappe.throw(_("An open application {0} already exists for this customer, product and amount.").format(dup), frappe.ValidationError)
	applicant = _clean_party(p.get("applicant"), "Applicant")
	applicant.update({"full_name": c["full_name"], "mobile_no": c.get("mobile_no"), "email_id": c.get("email_id"), "customer": cust})
	if c.get("pan_number"):
		applicant["pan_number"] = c["pan_number"]
	doc = frappe.get_doc({"doctype": APP, "customer": cust, **loan, **origin, "assigned_unit": unit, "business_owner": own.get("business_owner"),
						  "operating_entity": own.get("operating_entity"), "customer_relationship_owner": own.get("operating_entity"),
						  "assigned_employee": uctx.get("employee"), "dsa_agent": p.get("dsa_agent") or uctx.get("agent"), "crm_lead": lead_name,
						  "lead_source": lead.get("source") if lead else None, "commission_arrangement": own.get("commission_arrangement") or "Centralized",
						  "applicants": [applicant], "co_applicants": [_clean_party(r, "Co-Applicant") for r in p.get("co_applicants") or []],
						  "guarantors": [_clean_party(r, "Guarantor") for r in p.get("guarantors") or []]})
	doc.insert()  # NOT ignore_permissions: create + field-level permissions apply to this user
	if key:
		automation._get(key, "idempotency", APP, doc.name).db_set({"status": "Resolved", "attempts": 1})
	return {"name": doc.name, "created": True, "status": doc.status}


@frappe.whitelist()
def update_application_draft(name: str, section: str, data):
	"""Resume a Draft: update one section (loan / applicant / co_applicants / guarantors) with validation and normal save permissions."""
	doc = frappe.get_doc(APP, name)
	doc.check_permission("write")
	if doc.status != "Draft":
		frappe.throw(_("Only Draft applications can be edited here; later stages use their own documents."), frappe.ValidationError)
	d = _parse(data)
	if section == "loan":
		bad = set(d) - LOAN_FIELDS
		if bad:
			frappe.throw(_("Unexpected fields: {0}").format(", ".join(sorted(bad))), frappe.ValidationError)
		doc.update(d)
	elif section == "applicant":
		row = doc.applicants[0]
		for k, v in d.items():
			if k in PARTY_FIELDS and k != "full_name":
				row.set(k, v)
	elif section in ("co_applicants", "guarantors"):
		role = "Co-Applicant" if section == "co_applicants" else "Guarantor"
		doc.set(section, [_clean_party(r, role) for r in d.get("rows", [])])
	else:
		frappe.throw(_("Unknown section."), frappe.ValidationError)
	doc.save()
	return {"name": doc.name, "modified": str(doc.modified)}


@frappe.whitelist()
def check_duplicate(mobile_no=None, pan_number=None, email_id=None):
	return app_api.find_duplicate_customer(mobile_no, pan_number, email_id)


@frappe.whitelist()
def get_loan_products():
	"""Active loan products with their limits, for the wizard (no financial calculation)."""
	return frappe.get_all("DSA Loan Product", filters={"status": "Active"}, fields=["name", "product_name", "loan_type", "min_loan_amount", "max_loan_amount", "min_tenure_months", "max_tenure_months"], order_by="name")


@frappe.whitelist()
def get_my_units():
	from dsa_loan_management.dashboards.scope import allowed_units
	scope = permissions.get_scope()
	ids = sorted(allowed_units(scope))
	default = attribution.user_context()["unit"]
	return {"default": default, "units": frappe.get_all("DSA Organizational Unit", filters={"name": ("in", ids or [""]), "status": "Active"}, fields=["name", "unit_name", "unit_type", "entity"], order_by="unit_name")}
