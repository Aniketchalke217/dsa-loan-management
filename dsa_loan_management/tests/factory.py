"""Test data builders for integration tests (require a Frappe site with ERPNext + CRM)."""
from uuid import uuid4

import frappe


def uid():
	return uuid4().hex[:8]


def private_pdf(label):
	"""Create a readable, distinct attachment in the current test transaction."""
	from dsa_loan_management.seed.core import pdf_bytes

	name = f"test-{label}-{uid()}.pdf"
	return frappe.get_doc({
		"doctype": "File", "file_name": name, "is_private": 1,
		"content": pdf_bytes("Test attachment", [name]),
	}).insert().file_url


def available_company():
	"""A company can be assigned to only one DSA entity."""
	linked = set(frappe.get_all("DSA Entity", pluck="company"))
	return next((c for c in frappe.get_all("Company", pluck="name") if c not in linked), None)


def make_entity(entity_type="DSA", **kw):
	return frappe.get_doc({"doctype": "DSA Entity", "entity_name": f"T-{entity_type}-{uid()}", "entity_type": entity_type, "company": available_company(), **kw}).insert(ignore_permissions=True)


def make_unit(entity, unit_type="Head Office", parent=None, **kw):
	return frappe.get_doc({"doctype": "DSA Organizational Unit", "unit_name": f"U-{uid()}", "entity": entity.name, "unit_type": unit_type,
						   "parent_unit": parent.name if parent else None, **kw}).insert(ignore_permissions=True)


def make_user(email, roles):
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	u = frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0,
						"roles": [{"role": r} for r in roles]}).insert(ignore_permissions=True)
	return u


def make_member(unit, entity, role, roles, company=None):
	email = f"dsa-{uid()}@example.com"
	company = company or entity.company or frappe.get_all("Company", pluck="name", limit=1)[0]
	make_user(email, list(dict.fromkeys(["Employee", *roles])))
	emp = frappe.get_doc({
		"doctype": "Employee", "first_name": "QA " + uid(), "company": company, "user_id": email,
		"date_of_birth": "1990-05-08", "date_of_joining": "2020-01-01", "gender": "Female",
		"company_email": email, "status": "Active",
	}).insert().name
	m = frappe.get_doc({"doctype": "DSA Unit Membership", "employee": emp, "entity": entity.name, "organizational_unit": unit.name,
						"membership_role": role}).insert(ignore_permissions=True)
	return email, emp, m


def make_lender(**kw):
	return frappe.get_doc({"doctype": "DSA Lender", "lender_name": f"L-{uid()}", "lender_category": "Bank", **kw}).insert(ignore_permissions=True)


def make_product(**kw):
	lt = frappe.db.get_value("DSA Loan Type", {}, "name") or frappe.get_doc({"doctype": "DSA Loan Type", "loan_type_name": "Home Loan"}).insert().name
	pan = frappe.db.get_value("DSA Document Type", {}, "name") or frappe.get_doc({"doctype": "DSA Document Type", "document_type_name": "PAN Card"}).insert().name
	return frappe.get_doc({"doctype": "DSA Loan Product", "product_name": f"P-{uid()}", "loan_type": lt, "min_loan_amount": 100000,
						   "max_loan_amount": 50000000, "min_tenure_months": 12, "max_tenure_months": 360,
						   "required_documents": [{"document_type": pan, "applies_to": "Applicant", "is_mandatory": 1}], **kw}).insert(ignore_permissions=True)


def make_lender_product(lender, product, **kw):
	return frappe.get_doc({"doctype": "DSA Lender Loan Product", "lender": lender.name, "loan_product": product.name, "max_loan_amount": 50000000,
						   **kw}).insert(ignore_permissions=True)


def make_customer(mobile=None, pan=None, owner=None):
	from dsa_loan_management import customers
	mobile = mobile or str(7000000000 + int(uuid4().hex[:7], 16) % 2999999999)
	return customers.get_or_create_customer(f"Cust {uid()}", mobile, None, pan, {"relationship_owner": owner})


def make_application(unit, entity, product, customer, amount=2000000, tenure=240, **kw):
	return frappe.get_doc({"doctype": "DSA Loan Application", "customer": customer, "loan_product": product.name, "requested_amount": amount,
						   "tenure_months": tenure, "assigned_unit": unit.name, "business_owner": entity.name, "operating_entity": entity.name,
						   "customer_relationship_owner": entity.name, "dsa_origin_unit": unit.name, "dsa_origin_business_owner": entity.name,
						   "dsa_origin_operating_entity": entity.name, "dsa_lead_generating_entity": entity.name,
						   "applicants": [{"party_role": "Applicant", "full_name": "Test Applicant", "employment_type": "Salaried", "monthly_income": 100000}],
						   **kw}).insert(ignore_permissions=True)


# ---------------------------------------------------------------- lifecycle helpers (v2)
def approve_internally(app_name):
	"""Walk the application through the gates to Internally Approved (system transitions, as the real flow does)."""
	from dsa_loan_management import workflow
	for st in ("Document Collection", "Document Verification", "Credit Verification", "Risk Assessment", "Internally Approved"):
		workflow.transition(app_name, st, system=True)
	frappe.db.set_value("DSA Loan Application", app_name, "internal_approval_status", "Approved")
	frappe.db.set_value("DSA Loan Application", app_name, "pending_mandatory_documents", 0)


def make_link(app, lender, llp, **kw):
	return frappe.get_doc({"doctype": "DSA Application Bank Link", "application": app.name, "lender": lender.name,
						   "lender_loan_product": llp.name, **kw}).insert(ignore_permissions=True)


def submit_link(link):
	from dsa_loan_management import workflow
	for d in frappe.get_all("DSA Lender Submission Document", filters={"bank_link": link.name}, pluck="name"):
		frappe.db.set_value("DSA Lender Submission Document", d, "status", "Waived")
	workflow.transition_link(link.name, "Submitted", {"submission_date": frappe.utils.nowdate()})


def sanction_to_ready(link, amount=1000000):
	"""Sanction -> agreement -> verified; returns the submitted sanction."""
	from frappe.utils import nowdate
	san = frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": link.name, "sanction_reference": "S-" + uid(), "sanction_date": nowdate(),
						  "sanctioned_amount": amount, "interest_rate": 8.5, "tenure_months": 240, "sanction_letter": private_pdf("s")}).insert()
	san.submit()
	agr = frappe.get_doc({"doctype": "DSA Loan Agreement", "sanction": san.name, "agreement_file": private_pdf("a")}).insert()
	agr.mark_executed(); agr.reload(); agr.verify()
	return san


def disburse(san, amount):
	from frappe.utils import nowdate
	d = frappe.get_doc({"doctype": "DSA Loan Disbursement", "sanction": san.name, "amount": amount, "disbursement_date": nowdate(),
						"utr_number": "UTR" + uid()}).insert()
	d.submit()
	return d


def make_doc_type(name):
	return frappe.db.get_value("DSA Document Type", name) or frappe.get_doc({"doctype": "DSA Document Type", "document_type_name": name}).insert().name


def make_rule(llp, doc_type, mandatory=1, **kw):
	llp.append("required_documents", {"document_type": doc_type, "applies_to": "Applicant", "is_mandatory": mandatory, "is_active": 1, **kw})
	llp.save()
	return llp
