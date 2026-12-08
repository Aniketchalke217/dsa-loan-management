"""Whitelisted API. Every method enforces document permissions and role gates on the server."""
from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import flt

from dsa_loan_management import attribution, checklist, customers, permissions, workflow
from dsa_loan_management.utils import finance


def _json(v):
	return json.loads(v) if isinstance(v, str) else (v or {})


@frappe.whitelist()
def find_duplicate_customer(mobile_no=None, pan_number=None, email_id=None):
	"""Returns only customers inside the caller's scope; cross-org matches are reported without details."""
	from dsa_loan_management.roles import DSA_ROLES
	permissions.assert_role(*DSA_ROLES)
	out, hidden = [], False
	scope = permissions.get_scope()
	for d in customers.find_duplicates(mobile_no, pan_number, email_id):
		if frappe.session.user == "Administrator" or d["relationship_owner"] in (scope["entities"] | {None, ""}):
			out.append({"customer": d["customer"], "matched_on": d["matched_on"]})
		else:
			hidden = True
	return {"duplicates": out, "exists_in_other_organization": hidden}


@frappe.whitelist()
def create_application_from_deal(deal, loan_product, requested_amount, tenure_months, applicant, purpose=None,
								 property_value=None, property_city=None, property_state=None, property_pincode=None):
	"""Create (or link) the Customer and a Loan Application from a CRM Deal. Origin is copied from the deal."""
	frappe.has_permission("CRM Deal", "read", deal, throw=True)
	frappe.has_permission("DSA Loan Application", "create", throw=True)
	a = _json(applicant)
	d = frappe.get_doc("CRM Deal", deal)
	own = {"relationship_owner": d.get("dsa_operating_entity") or d.get("dsa_business_owner")}
	cust = customers.get_or_create_customer(a.get("full_name"), a.get("mobile_no"), a.get("email_id"), a.get("pan_number"), own,
											{k: d.get(k) for k in attribution.ORIGIN_FIELDS if d.get(k)})
	app = frappe.get_doc({"doctype": "DSA Loan Application", "customer": cust, "crm_deal": deal, "crm_lead": d.get("lead"),
						  "loan_product": loan_product, "requested_amount": flt(requested_amount), "tenure_months": int(tenure_months),
						  "purpose": purpose, "property_value": flt(property_value), "property_city": property_city,
						  "property_state": property_state, "property_pincode": property_pincode,
						  "applicants": [{**a, "party_role": "Applicant", "customer": cust}]})
	app.insert()
	if loan_product:
		checklist.generate_checklist(app.name)
	return app.name


@frappe.whitelist()
def start_processing(application):
	"""Draft -> Document Collection (generates checklist)."""
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	checklist.generate_checklist(application)
	workflow.transition(application, "Document Collection", "Processing started", system=False)
	return application


@frappe.whitelist()
def change_application_status(application, status, reason=None):
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	workflow.transition(application, status, reason, system=False)
	return status


@frappe.whitelist()
def generate_document_checklist(application):
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	return checklist.generate_checklist(application)


@frappe.whitelist()
def reassign_application(application, assigned_employee=None, assigned_unit=None, assigned_team=None, reason=None):
	"""Changes CURRENT ownership only. Origin attribution fields are never touched."""
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	permissions.assert_role("Branch Manager", "Franchise Owner", "Franchise Manager", "Sales Manager", "DSA Admin", "DSA Owner")
	if not reason:
		frappe.throw(_("A reason is required."), frappe.ValidationError)
	doc = frappe.get_doc("DSA Loan Application", application)
	scope = permissions.get_scope()
	if assigned_unit and frappe.session.user != "Administrator" and not (
			"DSA Admin" in scope["roles"] or "DSA Owner" in scope["roles"] or assigned_unit in scope["units"]):
		frappe.throw(_("You can only reassign within your own units."), frappe.PermissionError)
	vals = {}
	if assigned_unit:
		own = attribution.unit_ownership(assigned_unit)
		vals.update(assigned_unit=assigned_unit, business_owner=own["business_owner"], operating_entity=own["operating_entity"])
	if assigned_employee:
		vals["assigned_employee"] = assigned_employee
	if assigned_team:
		vals["assigned_team"] = assigned_team
	frappe.db.set_value("DSA Loan Application", application, vals)
	attribution.propagate_scope(application)
	workflow._log(application, doc.status, doc.status, "Reassigned: " + reason)
	return vals


@frappe.whitelist()
def check_lender_eligibility(application):
	"""Evaluate every active lender product against the application. Informational; does not decide approval."""
	frappe.has_permission("DSA Loan Application", "read", application, throw=True)
	app = frappe.get_doc("DSA Loan Application", application)
	primary = app.applicants[0]
	rep = frappe.db.get_value("DSA Credit Bureau Report", {"application": application}, "credit_score", order_by="report_date desc")
	ra = frappe.db.get_value("DSA Risk Assessment", {"application": application, "docstatus": ("<", 2)}, ["foir", "ltv", "verified_monthly_income"],
							 as_dict=True, order_by="creation desc")
	from frappe.utils import getdate, nowdate
	ctx = {"amount": app.requested_amount, "tenure_months": app.tenure_months, "state": app.property_state, "city": app.property_city,
		   "pincode": app.property_pincode, "employment_type": primary.employment_type,
		   "monthly_income": (ra and ra.verified_monthly_income) or primary.monthly_income,
		   "age": finance.age_on(getdate(primary.date_of_birth), getdate(nowdate())) if primary.date_of_birth else None,
		   "credit_score": rep or 0, "foir": ra and ra.foir, "ltv": ra and ra.ltv, "employment_years": primary.employment_years}
	results = []
	for llp in frappe.get_all("DSA Lender Loan Product", filters={"loan_product": app.loan_product, "status": "Active"}, pluck="name"):
		d = frappe.get_doc("DSA Lender Loan Product", llp)
		ok, why = finance.check_eligibility(ctx, {**d.as_dict(), "geography": [r.as_dict() for r in d.geography],
												   "eligibility": [r.as_dict() for r in d.eligibility]})
		results.append({"lender_loan_product": llp, "lender": d.lender, "eligible": ok, "reasons": why})
	return results


@frappe.whitelist()
def create_bank_links(application, lender_loan_products):
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	names = []
	for llp in _json(lender_loan_products) if isinstance(lender_loan_products, str) else lender_loan_products:
		lender = frappe.db.get_value("DSA Lender Loan Product", llp, "lender")
		names.append(frappe.get_doc({"doctype": "DSA Application Bank Link", "application": application, "lender": lender,
									 "lender_loan_product": llp}).insert().name)
	return names


@frappe.whitelist()
def close_application(application, remarks=None):
	"""Closure requires full disbursement and no outstanding commission (receivable or payable)."""
	frappe.has_permission("DSA Loan Application", "write", application, throw=True)
	permissions.assert_role("DSA Admin", "DSA Owner", "Credit Manager", "Loan Processing Executive", "Accounts Executive")
	if frappe.db.get_value("DSA Loan Application", application, "status") != "Disbursed":
		frappe.throw(_("Only fully disbursed applications can be closed."), frappe.ValidationError)
	open_ = frappe.db.sql("""select count(*) from `tabDSA Commission` where application=%s and status not in ('Received','Cancelled')""", application)[0][0]
	open_ += frappe.db.sql("""select count(*) from `tabDSA Commission Share` s join `tabDSA Commission` c on c.name=s.parent
		where c.application=%s and c.status!='Cancelled' and s.status not in ('Paid','Cancelled')""", application)[0][0]
	no_commission = not frappe.db.exists("DSA Commission", {"application": application, "status": ("!=", "Cancelled")})
	if open_ or no_commission:
		frappe.throw(_("Commission must be created and fully settled before closure."), frappe.ValidationError)
	workflow.transition(application, "Closed", remarks or "Closed", system=True)
	return "Closed"
