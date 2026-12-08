"""Generates DocType JSON + controller stubs for dsa_loan_management.

Run from the app root:  python scripts/generate_doctypes.py
Existing hand-written controllers are never overwritten (stubs are created only if missing).
The three original DocTypes (Entity, Unit, Membership) are patched in place, not regenerated.
"""
import json
import os
import re

APP = "dsa_loan_management"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", APP, "dsa", "doctype")
MODIFIED = "2026-12-04 12:00:00.000000"

ALL_NEW_ROLES = [
	"DSA Owner", "DSA Admin", "Franchise Owner", "Franchise Manager", "Branch Manager", "Sales Manager",
	"Sales Executive", "Telecaller", "DSA Agent", "Document Executive", "Verification Executive",
	"Credit Manager", "Credit Analyst", "Loan Processing Executive", "Relationship Manager",
	"Legal Executive", "Technical Executive", "Accounts Executive",
]
OWN = ["DSA Owner", "DSA Admin"]
MGR = ["Branch Manager", "Franchise Owner", "Franchise Manager", "Sales Manager"]
FRONT = ["Sales Executive", "Relationship Manager"]
PROC = ["Document Executive", "Verification Executive", "Loan Processing Executive"]
CREDIT = ["Credit Manager", "Credit Analyst"]
EVERY = ALL_NEW_ROLES + ["DSA Organization Manager", "DSA Staff"]

SENSITIVE_RW = OWN + MGR + FRONT + PROC + CREDIT
SENSITIVE_RO = ["Franchise Owner", "Franchise Manager", "Branch Manager", "Legal Executive", "Technical Executive"]

PERM_KEYS = {"r": "read", "w": "write", "c": "create", "d": "delete", "s": "submit", "x": "cancel",
			 "a": "amend", "e": "export", "p": "print", "m": "email", "h": "share", "R": "report", "I": "import"}


def P(role, letters, permlevel=0):
	d = {"role": role}
	for ch in letters:
		d[PERM_KEYS[ch]] = 1
	if permlevel:
		d["permlevel"] = permlevel
	return d


def PS(roles, letters, permlevel=0):
	return [P(r, letters, permlevel) for r in roles]


def F(fn, label=None, ft="Data", opt=None, flags="", **kw):
	f = {"fieldname": fn, "fieldtype": ft}
	if ft not in ("Section Break", "Column Break", "Tab Break"):
		f["label"] = label or fn.replace("_", " ").title()
	elif label:
		f["label"] = label
	if opt is not None:
		f["options"] = opt if not isinstance(opt, (list, tuple)) else "\n".join(opt)
	m = {"r": "reqd", "l": "in_list_view", "f": "in_standard_filter", "o": "read_only", "u": "unique",
		 "h": "hidden", "i": "search_index", "n": "no_copy", "b": "bold", "s": "allow_on_submit",
		 "g": "in_global_search", "z": "set_only_once", "p": "print_hide"}
	for ch in flags.split(" ")[0] if flags and not flags.startswith("d:") else "":
		if ch == "1":
			f["permlevel"] = 1
		elif ch in m:
			f[m[ch]] = 1
	for tok in flags.split(" "):
		if tok.startswith("d:"):
			f["default"] = tok[2:]
		elif tok.startswith("p:"):
			f["permlevel"] = int(tok[2:])
	if "fetch" in kw:
		f["fetch_from"] = kw.pop("fetch")
	if "dep" in kw:
		f["depends_on"] = kw.pop("dep")
	if "mand" in kw:
		f["mandatory_depends_on"] = kw.pop("mand")
	f.update(kw)
	return f


def SEC(fn, label=None, **kw):
	return F(fn, label, "Section Break", **kw)


def COL(fn):
	return F(fn, None, "Column Break")


def SCOPE():
	return [
		SEC("sec_scope", "Organization Scope", collapsible=1),
		F("business_owner", "Business Owner", "Link", "DSA Entity", "oi", no_copy=1),
		F("operating_entity", "Operating Entity", "Link", "DSA Entity", "oi", no_copy=1),
		COL("col_scope"),
		F("assigned_unit", "Assigned Unit", "Link", "DSA Organizational Unit", "oi", no_copy=1),
		F("assigned_employee", "Assigned Employee", "Link", "Employee", "oi", no_copy=1),
	]


def AMEND():
	return F("amended_from", "Amended From", "Link", None, "no", options_doctype=True)


DOCTYPES = []


def DT(name, fields, perms, naming="series", prefix=None, title=None, child=False, single=False,
	   submittable=False, search=None, autoname_field=None, **extra):
	DOCTYPES.append(dict(name=name, fields=fields, perms=perms, naming=naming, prefix=prefix, title=title,
						 child=child, single=single, submittable=submittable, search=search,
						 autoname_field=autoname_field, extra=extra))


STATUS_APP = ["Draft", "Document Collection", "Document Verification", "Credit Verification",
			  "Risk Assessment", "Internally Approved", "Internally Rejected", "Lender Submission",
			  "Sanctioned", "Agreement Processing", "Ready for Disbursement", "Partially Disbursed",
			  "Disbursed", "Closed", "Rejected", "On Hold", "Cancelled"]
STATUS_LINK = ["Draft", "Submitted", "Query Raised", "Under Review", "Sanctioned", "Agreement Pending",
			   "Agreement Executed", "Partially Disbursed", "Disbursed", "Rejected", "Withdrawn"]
EMPLOYMENT = ["Salaried", "Self Employed Professional", "Self Employed Business", "Retired", "Other"]
PARTY_ROLES = ["Applicant", "Co-Applicant", "Guarantor"]

# ----------------------------------------------------------------------------- masters
DT("DSA Loan Type", [
	F("loan_type_name", "Loan Type", "Data", None, "rlgu"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	F("description", "Description", "Small Text"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(EVERY, "rR"), naming="field", autoname_field="loan_type_name",
	title="loan_type_name")

DT("DSA Document Type", [
	F("document_type_name", "Document Type", "Data", None, "rlgu"),
	F("category", "Category", "Select", ["Identity", "Address", "Income", "Banking", "Property",
										  "Employment", "Credit", "Legal", "Other"], "lf"),
	F("is_sensitive", "Is Sensitive", "Check", None, "l"),
	F("status", "Status", "Select", ["Active", "Inactive"], "f d:Active"),
	F("description", "Description", "Small Text"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(EVERY, "rR"), naming="field", autoname_field="document_type_name",
	title="document_type_name")

DT("DSA Required Document Rule", [
	F("document_type", "Document Type", "Link", "DSA Document Type", "rl"),
	F("applies_to", "Applies To", "Select", ["All", "Applicant", "Co-Applicant", "Guarantor"], "l d:All"),
	F("employment_type", "Employment Type", "Select", ["Any"] + EMPLOYMENT, "l d:Any"),
	F("is_mandatory", "Mandatory", "Check", None, "l d:1"),
	F("is_active", "Active", "Check", None, "l d:1"),
	F("effective_from", "Effective From", "Date"),
	F("effective_to", "Effective To", "Date"),
	F("remarks", "Remarks", "Data"),
], [], child=True)

DT("DSA Loan Product Eligibility", [
	F("employment_type", "Employment Type", "Select", ["Any"] + EMPLOYMENT, "rl d:Any"),
	F("min_monthly_income", "Min Monthly Income", "Currency", None, "l"),
	F("min_age", "Min Age", "Int", None, "l"),
	F("max_age", "Max Age", "Int", None, "l"),
	F("min_credit_score", "Min Credit Score", "Int", None, "l"),
	F("max_foir", "Max FOIR (%)", "Percent"),
	F("max_ltv", "Max LTV (%)", "Percent"),
	F("min_employment_years", "Min Employment Years", "Float"),
	F("remarks", "Remarks", "Data"),
], [], child=True)

DT("DSA Loan Product", [
	F("product_name", "Product Name", "Data", None, "rlgu"),
	F("loan_type", "Loan Type", "Link", "DSA Loan Type", "rlfi"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	SEC("sec_limits", "Limits"),
	F("min_loan_amount", "Min Loan Amount", "Currency"),
	F("max_loan_amount", "Max Loan Amount", "Currency"),
	COL("col_limits"),
	F("min_tenure_months", "Min Tenure (Months)", "Int"),
	F("max_tenure_months", "Max Tenure (Months)", "Int"),
	SEC("sec_rate", "Indicative Rate"),
	F("indicative_rate_min", "Indicative Rate Min (%)", "Percent"),
	F("indicative_rate_max", "Indicative Rate Max (%)", "Percent"),
	F("description", "Description", "Small Text"),
	SEC("sec_elig", "Eligibility Criteria"),
	F("eligibility", "Eligibility", "Table", "DSA Loan Product Eligibility"),
	SEC("sec_docs", "Required Documents"),
	F("required_documents", "Required Documents", "Table", "DSA Required Document Rule"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(EVERY, "rR"), naming="field", autoname_field="product_name",
	title="product_name")

DT("DSA Lender Contact", [
	F("contact", "Contact", "Link", "Contact", "rl"),
	F("designation", "Designation", "Data", None, "l"),
	F("region", "Region", "Data", None, "l"),
	F("is_primary", "Primary", "Check", None, "l"),
], [], child=True)

DT("DSA Lender Branch", [
	F("branch_name", "Branch Name", "Data", None, "rl"),
	F("branch_code", "Branch Code", "Data", None, "l"),
	F("city", "City", "Data", None, "l"),
	F("state", "State", "Data", None, "l"),
	F("is_active", "Active", "Check", None, "l d:1"),
], [], child=True)

DT("DSA Lender", [
	F("lender_name", "Lender Name", "Data", None, "rlgu"),
	F("lender_category", "Category", "Select", ["Bank", "NBFC", "Housing Finance Company", "Cooperative Bank",
												  "Other"], "rlf"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	F("customer", "ERPNext Customer (for commission invoices)", "Link", "Customer"),
	SEC("sec_contact", "Contact Information"),
	F("head_office_address", "Head Office Address", "Small Text"),
	F("website", "Website", "Data", "URL"),
	COL("col_contact"),
	F("support_email", "Support Email", "Data", "Email"),
	F("support_phone", "Support Phone", "Data"),
	F("contacts", "Lender Contacts", "Table", "DSA Lender Contact"),
	F("branches", "Lender Branches", "Table", "DSA Lender Branch"),
	SEC("sec_proc", "Processing"),
	F("default_tat_days", "Default Turnaround (Days)", "Int"),
	F("processing_notes", "Processing Requirements", "Text Editor"),
	SEC("sec_int", "Integration"),
	F("integration_mode", "Integration Mode", "Select", ["Manual", "API"], "d:Manual"),
	F("integration_provider", "Integration Provider Key", "Data", None, "", dep="eval:doc.integration_mode=='API'",
	  description="Key registered through the dsa_lender_providers hook. See docs/INTEGRATIONS.md."),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(["Credit Manager", "Accounts Executive"], "rwRp")
	+ PS([r for r in EVERY if r not in OWN + ["Credit Manager", "Accounts Executive", "System Manager"]], "rR"),
	naming="field", autoname_field="lender_name", title="lender_name")

DT("DSA Lender Geography", [
	F("state", "State", "Data", None, "l"),
	F("city", "City", "Data", None, "l"),
	F("pincode_prefix", "Pincode Prefix", "Data", None, "l"),
	F("is_serviceable", "Serviceable", "Check", None, "l d:1", description="Untick to explicitly exclude an area."),
], [], child=True)

DT("DSA Lender Loan Product", [
	F("lender", "Lender", "Link", "DSA Lender", "rlfi"),
	F("loan_product", "Loan Product", "Link", "DSA Loan Product", "rlfi"),
	F("scheme_name", "Scheme Name", "Data", None, "l"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	COL("col_a"),
	F("valid_from", "Valid From", "Date"),
	F("valid_to", "Valid To", "Date"),
	SEC("sec_limits", "Amount, Tenure and Rate"),
	F("min_loan_amount", "Min Loan Amount", "Currency"),
	F("max_loan_amount", "Max Loan Amount", "Currency"),
	F("min_tenure_months", "Min Tenure (Months)", "Int"),
	F("max_tenure_months", "Max Tenure (Months)", "Int"),
	COL("col_b"),
	F("interest_rate_min", "Interest Rate Min (%)", "Percent"),
	F("interest_rate_max", "Interest Rate Max (%)", "Percent"),
	F("processing_fee_percent", "Processing Fee (%)", "Percent"),
	SEC("sec_elig", "Eligibility Configuration"),
	F("eligibility", "Eligibility Criteria", "Table", "DSA Loan Product Eligibility"),
	SEC("sec_geo", "Geographic Criteria (empty = serviceable everywhere)"),
	F("geography", "Geography", "Table", "DSA Lender Geography"),
	SEC("sec_docs", "Required Documents"),
	F("required_documents", "Required Documents", "Table", "DSA Required Document Rule"),
	SEC("sec_notes", "Processing"),
	F("processing_requirements", "Lender-specific Processing Requirements", "Text Editor"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(["Credit Manager"], "rwcRp")
	+ PS([r for r in EVERY if r not in OWN + ["Credit Manager", "System Manager"]], "rR"),
	prefix="DSA-LLP-.YYYY.-", title="lender", search="lender, loan_product, scheme_name")

# ----------------------------------------------------------------------------- org mapping
DT("DSA Team Member", [
	F("employee", "Employee", "Link", "Employee", "rl"),
	F("employee_name", "Employee Name", "Data", None, "l", fetch="employee.employee_name", read_only=1),
	F("team_role", "Role", "Select", ["Lead", "Member"], "l d:Member"),
], [], child=True)

DT("DSA Team", [
	F("team_name", "Team Name", "Data", None, "rlg"),
	F("entity", "DSA Entity", "Link", "DSA Entity", "rlfi"),
	F("organizational_unit", "Organizational Unit", "Link", "DSA Organizational Unit", "rlfi"),
	F("team_lead", "Team Lead", "Link", "Employee", "l"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	F("members", "Members", "Table", "DSA Team Member"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(["DSA Staff"] + FRONT + PROC + CREDIT, "rR"),
	prefix="DSA-TEAM-.YYYY.-", title="team_name")

DT("DSA Agent", [
	F("agent_name", "Agent Name", "Data", None, "rlg"),
	F("user", "User", "Link", "User", "i"),
	F("entity", "DSA Entity", "Link", "DSA Entity", "rlfi"),
	F("organizational_unit", "Organizational Unit", "Link", "DSA Organizational Unit", "lfi"),
	F("status", "Status", "Select", ["Active", "Inactive"], "lf d:Active"),
	SEC("sec_c", "Contact and Payout"),
	F("mobile_no", "Mobile No", "Data", "Phone"),
	F("email_id", "Email", "Data", "Email"),
	F("supplier", "ERPNext Supplier (for payouts)", "Link", "Supplier"),
	F("tax_withholding_category", "Tax Withholding Category (TDS)", "Link", "Tax Withholding Category"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(["Accounts Executive", "DSA Staff"] + FRONT, "rR")
	+ PS(["DSA Agent"], "r"),
	prefix="DSA-AGT-.YYYY.-", title="agent_name", search="agent_name, mobile_no")

# ----------------------------------------------------------------------------- loan application
DT("DSA Loan Applicant", [
	F("party_role", "Role", "Select", PARTY_ROLES, "rl"),
	F("full_name", "Full Name", "Data", None, "rl"),
	F("relationship", "Relationship to Applicant", "Data", None, "l"),
	F("customer", "ERPNext Customer", "Link", "Customer"),
	F("mobile_no", "Mobile No", "Data", "Phone", "l"),
	F("email_id", "Email", "Data", "Email"),
	F("date_of_birth", "Date of Birth", "Date"),
	F("sec_kyc", "KYC and Income (restricted)", "Section Break"),
	F("pan_number", "PAN", "Data", None, "1", length=10),
	F("aadhaar_last4", "Aadhaar (last 4 digits only)", "Data", None, "1", length=4),
	F("employment_type", "Employment Type", "Select", EMPLOYMENT, "l"),
	F("employer_name", "Employer / Business Name", "Data"),
	F("employment_years", "Years in Current Employment", "Float"),
	F("monthly_income", "Monthly Income", "Currency", None, "1"),
	F("existing_monthly_emi", "Existing Monthly EMI", "Currency", None, "1"),
	F("sec_addr", "Address", "Section Break"),
	F("residential_address", "Residential Address", "Small Text"),
	F("city", "City", "Data"), F("state", "State", "Data"), F("pincode", "Pincode", "Data"),
], [], child=True)

DT("DSA Application Status Log", [
	F("from_status", "From", "Data", None, "ol"),
	F("to_status", "To", "Data", None, "ol"),
	F("changed_by", "Changed By", "Link", "User", "ol"),
	F("changed_on", "Changed On", "Datetime", None, "ol"),
	F("remarks", "Remarks", "Small Text", None, "o"),
], [], child=True)

DT("DSA Loan Application", [
	F("naming_series", "Series", "Select", "DSA-APP-.YYYY.-", "r d:DSA-APP-.YYYY.-"),
	F("status", "Status", "Select", STATUS_APP, "lfion d:Draft"),
	F("customer", "Customer", "Link", "Customer", "rlfi"),
	F("customer_name", "Customer Name", "Data", None, "lo", fetch="customer.customer_name"),
	COL("col_main"),
	F("loan_product", "Loan Product", "Link", "DSA Loan Product", "rlfi"),
	F("loan_type", "Loan Type", "Link", "DSA Loan Type", "lo", fetch="loan_product.loan_type"),
	F("requested_amount", "Requested Amount", "Currency", None, "rl"),
	F("tenure_months", "Tenure (Months)", "Int", None, "r"),
	SEC("sec_crm", "CRM Links"),
	F("crm_lead", "CRM Lead", "Link", "CRM Lead", "i"),
	F("crm_deal", "CRM Deal", "Link", "CRM Deal", "i"),
	F("lead_source", "Lead Source", "Link", "CRM Lead Source", "z"),
	SEC("sec_prop", "Purpose and Property"),
	F("purpose", "Purpose", "Data"),
	F("property_value", "Property Value", "Currency"),
	COL("col_prop"),
	F("property_city", "Property City", "Data"),
	F("property_state", "Property State", "Data"),
	F("property_pincode", "Property Pincode", "Data"),
	SEC("sec_parties", "Applicant, Co-Applicants and Guarantors"),
	F("applicants", "Applicant", "Table", "DSA Loan Applicant"),
	F("co_applicants", "Co-Applicants", "Table", "DSA Loan Applicant"),
	F("guarantors", "Guarantors", "Table", "DSA Loan Applicant"),
	SEC("sec_origin", "Original Source Attribution (immutable)"),
	F("dsa_origin_business_owner", "Origin Business Owner", "Link", "DSA Entity", "zo"),
	F("dsa_origin_operating_entity", "Origin Operating Entity", "Link", "DSA Entity", "zo"),
	F("dsa_lead_generating_entity", "Lead Generating Entity", "Link", "DSA Entity", "zo"),
	COL("col_origin"),
	F("dsa_lead_generating_employee", "Lead Generating Employee", "Link", "Employee", "zo"),
	F("dsa_origin_unit", "Origin Branch / Unit", "Link", "DSA Organizational Unit", "zo"),
	F("dsa_origin_franchise", "Origin Franchise", "Link", "DSA Organizational Unit", "zo"),
	F("dsa_origin_agent", "Origin Agent", "Link", "DSA Agent", "zo"),
	SEC("sec_current", "Current Ownership and Assignment (may be reassigned)"),
	F("business_owner", "Business Owner", "Link", "DSA Entity", "i"),
	F("operating_entity", "Operating Entity", "Link", "DSA Entity", "i"),
	F("customer_relationship_owner", "Customer Relationship Owner", "Link", "DSA Entity", "i"),
	COL("col_cur"),
	F("assigned_unit", "Assigned Unit", "Link", "DSA Organizational Unit", "fi"),
	F("assigned_employee", "Assigned Employee", "Link", "Employee", "fi"),
	F("assigned_team", "Assigned Team", "Link", "DSA Team"),
	F("dsa_agent", "DSA Agent", "Link", "DSA Agent", "i"),
	SEC("sec_fin", "Commission and Financial Responsibility"),
	F("commission_receiver_type", "Commission Receiver Type", "Link", "DocType"),
	F("commission_receiver", "Commission Receiver", "Dynamic Link", "commission_receiver_type"),
	F("commission_arrangement", "Commission Arrangement", "Select", ["Centralized", "Direct"], "d:Centralized"),
	F("financial_responsibility", "Financial Responsibility", "Select", ["DSA", "Franchise", "Shared"], "d:DSA"),
	SEC("sec_appr", "Internal DSA Approval (separate from lender sanction)"),
	F("internal_approval_status", "Internal Approval", "Select", ["Not Started", "Pending", "Approved", "Rejected"],
	  "lfon d:Not Started"),
	F("internal_approver", "Internal Approver", "Link", "User", "on"),
	F("internal_approval_date", "Approval Date", "Datetime", None, "on"),
	COL("col_appr"),
	F("internal_decision_reason", "Decision Reason", "Small Text", None, "on"),
	F("rejection_reason", "Rejection / Cancellation Reason", "Small Text", None, "on"),
	SEC("sec_sum", "Progress Summary"),
	F("pending_mandatory_documents", "Pending Mandatory Documents", "Int", None, "on"),
	F("lender_submission_count", "Lender Submissions", "Int", None, "on"),
	F("lender_summary", "Lender Outcomes (derived)", "Small Text", None, "on"),
	F("sanctioned_amount", "Accepted Sanctioned Amount (all lenders)", "Currency", None, "on"),
	F("disbursed_amount", "Disbursed Amount (all lenders)", "Currency", None, "on"),
	SEC("sec_hist", "Status History", collapsible=1),
	F("status_log", "Status History", "Table", "DSA Application Status Log", "o"),
], PS(["System Manager"], "rRe") + PS(OWN, "rwceRpm") + PS(MGR, "rwcRp") + PS(FRONT, "rwcRp")
	+ PS(PROC + CREDIT + ["Legal Executive", "Technical Executive", "Accounts Executive"], "rwRp")
	+ PS(["DSA Agent"], "rc") + PS(["Telecaller"], "r")
	+ PS(SENSITIVE_RW, "rw", 1) + PS(SENSITIVE_RO, "r", 1),
	prefix="DSA-APP-.YYYY.-", title="customer_name", search="customer_name, status, crm_deal",
	track=True)

# ----------------------------------------------------------------------------- documents
DT("DSA Loan Document", [
	F("application", "Loan Application", "Link", "DSA Loan Application", "rlfi"),
	F("customer_name", "Customer", "Data", None, "o", fetch="application.customer_name"),
	F("party_role", "Party", "Select", PARTY_ROLES, "rlf d:Applicant"),
	F("party_name", "Party Name", "Data", None, "l"),
	F("document_type", "Document Type", "Link", "DSA Document Type", "rlfi"),
	F("is_mandatory", "Mandatory", "Check", None, "l d:1"),
	F("is_sensitive", "Sensitive", "Check", None, "o", fetch="document_type.is_sensitive"),
	COL("col_d"),
	F("status", "Status", "Select", ["Pending", "Uploaded", "Verified", "Rejected", "Waived"], "lfion d:Pending"),
	F("file", "File (stored privately)", "Attach"),
	F("expiry_date", "Expiry Date", "Date"),
	F("uploaded_by", "Uploaded By", "Link", "User", "on"),
	F("uploaded_on", "Uploaded On", "Datetime", None, "on"),
	F("verified_by", "Verified By", "Link", "User", "on"),
	F("verified_on", "Verified On", "Datetime", None, "on"),
	F("remarks", "Remarks", "Small Text"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(FRONT + PROC + CREDIT, "rwcRp")
	+ PS(["Legal Executive", "Technical Executive"], "rwRp") + PS(["DSA Agent"], "rwc"),
	prefix="DSA-DOC-.YYYY.-", title="document_type", search="application, document_type, party_name")

DT("DSA Document Verification", [
	F("application", "Loan Application", "Link", "DSA Loan Application", "rlfi"),
	F("loan_document", "Application-level Document", "Link", "DSA Loan Document", "i"),
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "i"),
	F("submission_document", "Lender-specific Requirement", "Link", "DSA Lender Submission Document", "i"),
	F("document_type", "Document Type", "Link", "DSA Document Type", "lo"),
	F("verification_method", "Method", "Select", ["Manual Review", "Third-party Check", "Field Visit", "Telephonic",
												  "Employer Confirmation"], "l d:Manual Review"),
	F("result", "Result", "Select", ["Verified", "Rejected", "Discrepancy Found"], "rlf"),
	F("verified_by", "Verified By", "Link", "User", "lon"),
	F("verified_on", "Verified On", "Datetime", None, "lon"),
	F("remarks", "Remarks", "Small Text"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwceRp") + PS(MGR, "rRp") + PS(["Verification Executive", "Credit Manager", "Credit Analyst",
																	 "Document Executive"], "rwcRp")
	+ PS(["Loan Processing Executive", "Legal Executive", "Technical Executive"], "rR"),
	prefix="DSA-VER-.YYYY.-", title="document_type")

# ----------------------------------------------------------------------------- credit
CBR_ROLES = OWN + CREDIT + ["Verification Executive", "Loan Processing Executive"]
DT("DSA Credit Bureau Request", [
	F("application", "Loan Application", "Link", "DSA Loan Application", "rlfi"),
	F("customer_name", "Customer", "Data", None, "o", fetch="application.customer_name"),
	F("party_role", "Party", "Select", PARTY_ROLES, "rl d:Applicant"),
	F("applicant_name", "Applicant Name", "Data", None, "rl"),
	F("applicant_pan", "Applicant PAN", "Data", None, "1", length=10),
	F("bureau", "Credit Bureau", "Select", ["CIBIL", "Experian", "Equifax", "CRIF High Mark"], "rlf d:CIBIL"),
	F("status", "Status", "Select", ["Draft", "Requested", "Report Received", "Failed", "Cancelled"], "lfion d:Draft"),
	SEC("sec_consent", "Credit Bureau Consent"),
	F("consent_obtained", "Consent Obtained", "Check", None, "r"),
	F("consent_mode", "Consent Mode", "Select", ["", "OTP", "Signed Form", "E-Consent"], "", mand="eval:doc.consent_obtained"),
	F("consent_date", "Consent Date", "Datetime", None, "", mand="eval:doc.consent_obtained"),
	F("consent_document", "Consent Document (private)", "Attach"),
	SEC("sec_req", "Request Tracking"),
	F("integration_mode", "Integration Mode", "Select", ["Manual", "API"], "on"),
	F("provider_reference", "Provider Reference", "Data", None, "on"),
	F("requested_by", "Requested By", "Link", "User", "on"),
	F("requested_on", "Requested On", "Datetime", None, "on"),
	F("failure_reason", "Failure Reason", "Small Text", None, "on"),
	F("report", "Report", "Link", "DSA Credit Bureau Report", "on"),
	*SCOPE(),
], PS(OWN + CREDIT, "rwceRp") + PS(["Verification Executive", "Loan Processing Executive"], "rwcRp")
	+ PS(["Branch Manager", "Franchise Owner", "Franchise Manager"], "rR")
	+ PS(CBR_ROLES + ["Branch Manager", "Franchise Owner", "Franchise Manager"], "r", 1),
	prefix="DSA-CBR-.YYYY.-", title="applicant_name", search="application, applicant_name, bureau")

DT("DSA Existing Liability", [
	F("lender_name", "Lender", "Data", None, "rl"),
	F("loan_type", "Loan Type", "Data", None, "l"),
	F("sanctioned_amount", "Sanctioned Amount", "Currency"),
	F("outstanding_amount", "Outstanding", "Currency", None, "l"),
	F("monthly_emi", "Monthly EMI", "Currency", None, "l"),
	F("account_status", "Account Status", "Select", ["Active", "Closed", "Overdue", "Written Off"], "l d:Active"),
], [], child=True)

DT("DSA Credit Bureau Report", [
	F("request", "Credit Bureau Request", "Link", "DSA Credit Bureau Request", "rlfi"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfi", fetch="request.application"),
	F("bureau", "Credit Bureau", "Data", None, "lo", fetch="request.bureau"),
	F("report_date", "Report Date", "Date", None, "rl"),
	F("credit_score", "Credit Score", "Int", None, "rl"),
	F("score_version", "Score Version", "Data"),
	F("source", "Source", "Select", ["Manual Entry", "API"], "d:Manual Entry"),
	SEC("sec_sum", "Summary"),
	F("total_active_loans", "Active Loans", "Int"),
	F("overdue_accounts", "Overdue Accounts", "Int"),
	F("written_off_accounts", "Written-off Accounts", "Int"),
	F("enquiries_last_6_months", "Enquiries (6 months)", "Int"),
	COL("col_s"),
	F("total_outstanding", "Total Outstanding", "Currency", None, "o"),
	F("monthly_obligations", "Monthly Obligations", "Currency", None, "o"),
	F("liabilities", "Existing Loans and Liabilities", "Table", "DSA Existing Liability"),
	F("report_file", "Report File (private)", "Attach"),
	F("summary", "Analyst Summary", "Small Text"),
	*SCOPE(),
], PS(OWN + CREDIT, "rwceRp") + PS(["Verification Executive"], "rwcRp") + PS(["Loan Processing Executive"], "rR")
	+ PS(CBR_ROLES, "r", 1),
	prefix="DSA-CBREP-.YYYY.-", title="application", search="application, bureau")

DT("DSA Risk Assessment", [
	F("application", "Loan Application", "Link", "DSA Loan Application", "rlfi"),
	F("customer_name", "Customer", "Data", None, "o", fetch="application.customer_name"),
	F("credit_report", "Credit Bureau Report", "Link", "DSA Credit Bureau Report"),
	F("credit_score", "Credit Score", "Int", None, "o"),
	COL("col_a"),
	F("assessed_by", "Assessed By", "Link", "User", "on"),
	F("risk_category", "Risk Category", "Select", ["Low", "Medium", "High", "Very High"], "lfon"),
	F("eligibility_result", "Eligibility", "Select", ["Eligible", "Conditionally Eligible", "Not Eligible"], "lon"),
	SEC("sec_verif", "Income, Employment and Banking Verification"),
	F("verified_monthly_income", "Verified Monthly Income", "Currency", None, "r1"),
	F("income_verified", "Income Verified", "Check"),
	F("employment_verified", "Employment Verified", "Check"),
	F("avg_bank_balance", "Average Bank Balance (6M)", "Currency", None, "1"),
	F("cheque_bounces_6m", "Cheque / ECS Bounces (6M)", "Int", None, "1"),
	F("banking_analysis_notes", "Banking Analysis Notes", "Small Text", None, "1"),
	SEC("sec_calc", "Obligations and Ratios (calculated)"),
	F("requested_amount", "Requested Amount", "Currency", None, "o", fetch="application.requested_amount"),
	F("tenure_months", "Tenure (Months)", "Int", None, "o", fetch="application.tenure_months"),
	F("assumed_interest_rate", "Assumed Interest Rate (%)", "Percent", None, "r"),
	F("property_value", "Property Value", "Currency", None, "o", fetch="application.property_value"),
	COL("col_c"),
	F("existing_obligations", "Existing Monthly Obligations", "Currency", None, "o1"),
	F("proposed_emi", "Proposed EMI", "Currency", None, "o"),
	F("foir", "FOIR (%)", "Percent", None, "o"),
	F("ltv", "LTV (%)", "Percent", None, "o"),
	F("risk_score", "Risk Score (0 low - 100 high)", "Int", None, "o"),
	SEC("sec_dec", "Internal Credit Decision (not a lender sanction)"),
	F("internal_decision", "Internal Decision", "Select", ["Approved", "Rejected", "Refer Back"], "rl"),
	F("decision_reason", "Reason", "Small Text", None, "", mand="eval:doc.internal_decision!='Approved'"),
	F("conditions", "Approval Conditions", "Small Text"),
	AMEND(),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(CREDIT, "rwcRp") + PS(["Credit Manager"] + OWN, "sxae", 0) + PS(OWN, "rwR")
	+ PS(MGR + ["Verification Executive"], "rR") + PS(CBR_ROLES, "rw", 1),
	prefix="DSA-RISK-.YYYY.-", title="customer_name", submittable=True, search="application, risk_category")

# ----------------------------------------------------------------------------- lender submissions
DT("DSA Lender Query", [
	F("raised_on", "Raised On", "Date", None, "rl"),
	F("query", "Query", "Small Text", None, "rl"),
	F("due_date", "Response Due", "Date", None, "l"),
	F("status", "Status", "Select", ["Open", "Responded", "Closed"], "lo d:Open"),
	F("response", "Response", "Small Text", None, "o"),
	F("responded_on", "Responded On", "Date", None, "o"),
	F("responded_by", "Responded By", "Link", "User", "o"),
], [], child=True)

DT("DSA Application Bank Link", [
	F("application", "Loan Application", "Link", "DSA Loan Application", "rlfi"),
	F("customer_name", "Customer", "Data", None, "lo", fetch="application.customer_name"),
	F("lender", "Lender", "Link", "DSA Lender", "rlfi"),
	F("lender_loan_product", "Lender Loan Product", "Link", "DSA Lender Loan Product", "ri"),
	F("scheme_name", "Scheme", "Data", None, "lo", fetch="lender_loan_product.scheme_name"),
	F("lender_branch", "Lender Branch", "Data"),
	F("requested_amount", "Requested Amount (this lender)", "Currency", None, "rl"),
	F("pending_lender_documents", "Pending Mandatory Lender Documents", "Int", None, "on"),
	F("status", "Status", "Select", STATUS_LINK, "lfion d:Draft"),
	COL("col_a"),
	F("submission_date", "Submission Date", "Date", None, "lon"),
	F("submitted_by", "Submitted By", "Link", "User", "on"),
	F("lender_reference", "External Lender Application No", "Data", None, "l"),
	F("submission_mode", "Submission Mode", "Select", ["Manual", "API"], "on d:Manual"),
	SEC("sec_rej", "Rejection"),
	F("rejection_reason", "Rejection Reason", "Small Text", None, "on"),
	SEC("sec_q", "Lender Queries"),
	F("queries", "Queries", "Table", "DSA Lender Query", "o"),
	SEC("sec_next", "Sanction, Agreement and Disbursement (tracked per lender)"),
	F("sanction", "Sanction", "Link", "DSA Loan Sanction", "on"),
	F("sanctioned_amount", "Sanctioned Amount", "Currency", None, "on"),
	F("agreement", "Agreement", "Link", "DSA Loan Agreement", "on"),
	F("agreement_status", "Agreement Status", "Select", ["Not Started", "Draft", "Executed", "Verified"], "on d:Not Started"),
	COL("col_n"),
	F("total_disbursed", "Total Disbursed", "Currency", None, "on"),
	F("disbursement_status", "Disbursement Status", "Select", ["Not Started", "Partially Disbursed",
															  "Fully Disbursed"], "lon d:Not Started"),
	F("last_synced_on", "Last Synced On", "Datetime", None, "on"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwceRp") + PS(MGR, "rwcRp") + PS(FRONT + PROC + CREDIT + ["Legal Executive"], "rwcRp")
	+ PS(["Technical Executive", "Accounts Executive", "DSA Agent"], "r"),
	prefix="DSA-ABL-.YYYY.-", title="lender", search="application, lender, lender_reference", track=True)

DT("DSA Sanction Charge", [
	F("charge_name", "Charge", "Data", None, "rl"),
	F("amount", "Amount", "Currency", None, "rl"),
	F("remarks", "Remarks", "Data"),
], [], child=True)

DT("DSA Loan Sanction", [
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "rlfi"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfio", fetch="bank_link.application"),
	F("lender", "Lender", "Link", "DSA Lender", "lfio", fetch="bank_link.lender"),
	F("sanction_reference", "Sanction Reference No", "Data", None, "rl"),
	F("sanction_date", "Sanction Date", "Date", None, "rl"),
	F("valid_till", "Valid Till", "Date", None, "l"),
	F("status", "Status", "Select", ["Active", "Accepted", "Expired", "Cancelled"], "lfions d:Active"),
	SEC("sec_terms", "Sanctioned Terms"),
	F("sanctioned_amount", "Sanctioned Amount", "Currency", None, "rl"),
	F("interest_rate", "Interest Rate (% p.a.)", "Percent", None, "r"),
	F("interest_type", "Interest Type", "Select", ["Floating", "Fixed"], "d:Floating"),
	F("tenure_months", "Tenure (Months)", "Int", None, "r"),
	F("emi", "EMI", "Currency", None, "o"),
	SEC("sec_fees", "Fees and Charges"),
	F("processing_fee", "Processing Fee", "Currency"),
	F("other_charges", "Other Charges", "Table", "DSA Sanction Charge"),
	F("total_charges", "Total Charges", "Currency", None, "o"),
	SEC("sec_doc", "Documents and Disbursement Progress"),
	F("sanction_letter", "Sanction Letter (private)", "Attach", None, "r"),
	F("special_conditions", "Special Conditions", "Small Text"),
	F("disbursed_amount", "Disbursed Amount", "Currency", None, "ons"),
	F("pending_amount", "Pending to Disburse", "Currency", None, "ons"),
	F("disbursement_closed", "Disbursement Closed", "Check", None, "ons"),
	F("disbursement_closed_reason", "Closure Reason", "Small Text", None, "ons"),
	AMEND(),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwcsxaeRp") + PS(["Credit Manager", "Loan Processing Executive"], "rwcsxaRp")
	+ PS(MGR + FRONT + ["Credit Analyst", "Legal Executive", "Technical Executive", "Accounts Executive"], "rRp")
	+ PS(["DSA Agent"], "r"),
	prefix="DSA-SAN-.YYYY.-", title="sanction_reference", submittable=True, search="application, lender, sanction_reference")

DT("DSA Agreement Document", [
	F("document_name", "Document", "Data", None, "rl"),
	F("file", "File (private)", "Attach", None, "r"),
	F("executed_on", "Executed On", "Date", None, "l"),
], [], child=True)

DT("DSA Loan Agreement", [
	F("sanction", "Loan Sanction", "Link", "DSA Loan Sanction", "rlfi"),
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "o", fetch="sanction.bank_link"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfio", fetch="sanction.application"),
	F("lender", "Lender", "Link", "DSA Lender", "lo", fetch="sanction.lender"),
	F("agreement_number", "Agreement Number", "Data", None, "l"),
	F("agreement_date", "Agreement Date", "Date", None, "l"),
	F("status", "Status", "Select", ["Draft", "Executed", "Verified", "Cancelled"], "lfion d:Draft"),
	F("agreement_file", "Agreement File (private)", "Attach"),
	F("documents", "Agreement Documents", "Table", "DSA Agreement Document"),
	SEC("sec_v", "Verification"),
	F("executed_on", "Executed On", "Date", None, "on"),
	F("verified_by", "Verified By", "Link", "User", "on"),
	F("verified_on", "Verified On", "Datetime", None, "on"),
	F("remarks", "Remarks", "Small Text"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwceRp") + PS(["Legal Executive", "Loan Processing Executive", "Credit Manager"], "rwcRp")
	+ PS(MGR + FRONT + ["Technical Executive", "Accounts Executive", "Credit Analyst"], "rRp"),
	prefix="DSA-AGR-.YYYY.-", title="agreement_number", search="application, lender, agreement_number", track=True)

DT("DSA Loan Disbursement", [
	F("sanction", "Loan Sanction", "Link", "DSA Loan Sanction", "rlfi"),
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "o", fetch="sanction.bank_link"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfio", fetch="sanction.application"),
	F("lender", "Lender", "Link", "DSA Lender", "lo", fetch="sanction.lender"),
	F("status", "Status", "Select", ["Requested", "Confirmed", "Cancelled"], "lfions d:Requested"),
	F("amount", "Disbursement Amount", "Currency", None, "rl"),
	F("request_date", "Request Date", "Date", None, "d:Today"),
	F("tranche_no", "Tranche No", "Int", None, "lon"),
	F("tranche_key", "Tranche Key", "Data", None, "hun"),
	F("is_final_tranche", "Final Tranche", "Check", None, "on"),
	SEC("sec_conf", "Confirmation (required on submit)"),
	F("disbursement_date", "Disbursement Date", "Date", None, "l"),
	F("utr_number", "UTR / Reference No", "Data"),
	F("payment_mode", "Payment Mode", "Select", ["NEFT", "RTGS", "IMPS", "Cheque", "Direct to Builder", "Other"]),
	F("beneficiary", "Beneficiary", "Data"),
	COL("col_c"),
	F("sanctioned_amount", "Sanctioned Amount", "Currency", None, "on"),
	F("previously_disbursed", "Previously Disbursed", "Currency", None, "on"),
	F("balance_after", "Balance After", "Currency", None, "on"),
	SEC("sec_rec", "Reconciliation"),
	F("reconciled", "Reconciled", "Check", None, "ons"),
	F("reconciled_on", "Reconciled On", "Date", None, "ons"),
	F("reconciled_by", "Reconciled By", "Link", "User", "ons"),
	F("reconciliation_reference", "Bank Statement Reference", "Data", None, "s"),
	F("commission", "Commission", "Link", "DSA Commission", "on"),
	F("remarks", "Remarks", "Small Text"),
	AMEND(),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwcsxaeRp") + PS(["Loan Processing Executive", "Credit Manager"], "rwcsxaRp")
	+ PS(["Accounts Executive"], "rwRp") + PS(MGR + FRONT + ["Credit Analyst", "Legal Executive"], "rRp")
	+ PS(["DSA Agent"], "r"),
	prefix="DSA-DIS-.YYYY.-", title="application", submittable=True, search="application, lender, utr_number")

# ----------------------------------------------------------------------------- commission
DT("DSA Commission Rule Slab", [
	F("min_amount", "Disbursement From", "Currency", None, "rl"),
	F("max_amount", "Disbursement Up To (blank = no limit)", "Currency", None, "l"),
	F("calculation_type", "Calculation Type", "Select", ["Percentage", "Fixed"], "rl d:Percentage"),
	F("value", "Percentage / Amount", "Float", None, "rl"),
], [], child=True)

DT("DSA Commission Rule", [
	F("rule_name", "Rule Name", "Data", None, "rlg"),
	F("rule_type", "Rule Type", "Select", ["Lender Commission", "Franchise Share", "DSA Override", "Employee Commission",
										   "Agent Commission"], "rlf"),
	F("is_active", "Active", "Check", None, "lf d:1"),
	F("priority", "Priority (lower wins ties)", "Int", None, "d:10"),
	SEC("sec_match", "Applies To (blank = any)"),
	F("lender", "Lender", "Link", "DSA Lender", "i"),
	F("loan_product", "Loan Product", "Link", "DSA Loan Product", "i"),
	F("lender_loan_product", "Lender Loan Product", "Link", "DSA Lender Loan Product"),
	COL("col_m"),
	F("business_model", "Business Model", "Select", ["", "DSA Owned & DSA Operated", "DSA Owned & Franchise Operated",
													"Franchise Owned & Franchise Operated"]),
	F("commission_arrangement", "Commission Arrangement", "Select", ["", "Centralized", "Direct"]),
	F("valid_from", "Valid From", "Date"),
	F("valid_to", "Valid To", "Date"),
	SEC("sec_calc", "Calculation"),
	F("calculation_type", "Calculation Type", "Select", ["Percentage", "Fixed"], "r d:Percentage"),
	F("value", "Percentage / Fixed Amount", "Float", None, "r"),
	F("calculation_base", "Calculated On", "Select", ["Disbursed Amount", "Gross Commission"], "d:Disbursed Amount"),
	COL("col_c"),
	F("min_commission", "Minimum Commission", "Currency"),
	F("max_commission", "Maximum Commission", "Currency"),
	SEC("sec_slab", "Slabs (optional; when present the matching slab replaces the rate above)"),
	F("slabs", "Slabs", "Table", "DSA Commission Rule Slab"),
	SEC("sec_ben", "Beneficiary (share rules)"),
	F("employee_basis", "Employee Basis", "Select", ["Assigned Employee", "Lead Generating Employee", "Fixed Employee"],
	  "", dep="eval:doc.rule_type=='Employee Commission'"),
	F("fixed_employee", "Fixed Employee", "Link", "Employee", "", dep="eval:doc.employee_basis=='Fixed Employee'"),
	SEC("sec_tax", "Tax (only when enabled in DSA Settings)"),
	F("gst_applicable", "GST Applicable", "Check", None, "", dep="eval:doc.rule_type=='Lender Commission'"),
	F("tds_applicable", "TDS Deducted by Payer", "Check", None, "", dep="eval:doc.rule_type=='Lender Commission'"),
	F("tds_percent", "TDS %", "Percent", None, "", dep="eval:doc.tds_applicable"),
	F("remarks", "Remarks", "Small Text"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(["Accounts Executive", "Credit Manager"], "rRp"),
	prefix="DSA-RULE-.YYYY.-", title="rule_name", search="rule_name, lender, loan_product")

DT("DSA Commission Share", [
	F("share_type", "Share Type", "Select", ["Franchise Share", "DSA Override", "Employee Commission",
											 "Agent Commission"], "rlo"),
	F("beneficiary_doctype", "Beneficiary Type", "Link", "DocType", "ro"),
	F("beneficiary", "Beneficiary", "Dynamic Link", "beneficiary_doctype", "rlo"),
	F("rule", "Rule", "Link", "DSA Commission Rule", "o"),
	F("calculation_type", "Calculation", "Data", None, "o"),
	F("rule_value", "Value", "Float", None, "o"),
	F("base_amount", "Base Amount", "Currency", None, "o"),
	F("amount", "Share Amount", "Currency", None, "lo"),
	F("paid_amount", "Paid", "Currency", None, "lo"),
	F("outstanding_amount", "Outstanding", "Currency", None, "lo"),
	F("status", "Status", "Select", ["Accrued", "In Settlement", "Partially Paid", "Paid", "Cancelled"], "lo d:Accrued"),
	F("settlement_reference", "Settlement", "Data", None, "o"),
	F("purchase_invoice", "Purchase Invoice", "Link", "Purchase Invoice", "o"),
], [], child=True)

DT("DSA Commission", [
	F("disbursement", "Disbursement", "Link", "DSA Loan Disbursement", "rlui"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfio"),
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "o"),
	F("lender", "Lender", "Link", "DSA Lender", "lfio"),
	F("loan_product", "Loan Product", "Link", "DSA Loan Product", "o"),
	F("status", "Status", "Select", ["Accrued", "Invoiced", "Partially Received", "Received", "Cancelled"], "lfion d:Accrued"),
	SEC("sec_calc", "Calculation (from configured rule)"),
	F("rule", "Rule", "Link", "DSA Commission Rule", "o"),
	F("calculation_type", "Calculation", "Data", None, "o"),
	F("rule_value", "Rule Value", "Float", None, "o"),
	F("commission_basis", "Commission Basis", "Data", None, "o"),
	F("slab_snapshot", "Selected Slab (snapshot)", "Data", None, "o"),
	F("rule_snapshot", "Rule Snapshot (immutable JSON)", "Code", "JSON", "o"),
	F("calculation_date", "Calculation Date", "Date", None, "o"),
	F("disbursed_amount", "Disbursed Amount", "Currency", None, "o"),
	F("gross_commission", "Gross Commission", "Currency", None, "lo"),
	F("gst_applicable", "GST Applicable", "Check", None, "o"),
	F("gst_rate", "GST Rate (%) (snapshot)", "Percent", None, "o"),
	F("gst_amount", "GST", "Currency", None, "o"),
	COL("col_t"),
	F("invoice_total", "Invoice Total", "Currency", None, "o"),
	F("tds_amount", "Expected TDS by Payer", "Currency", None, "o"),
	F("adjustment_amount", "Adjustments (signed)", "Currency", None, "o"),
	F("received_amount", "Received (cash)", "Currency", None, "lo"),
	F("tds_deducted", "TDS Deducted", "Currency", None, "o"),
	F("outstanding_amount", "Outstanding Receivable", "Currency", None, "lo"),
	SEC("sec_org", "Ownership"),
	F("business_owner", "Business Owner", "Link", "DSA Entity", "oi"),
	F("operating_entity", "Operating Entity", "Link", "DSA Entity", "oi"),
	F("commission_receiver_entity", "Commission Receiver Entity", "Link", "DSA Entity", "oi"),
	F("commission_receiver_type", "Receiver Type", "Link", "DocType", "o"),
	F("commission_receiver", "Receiver", "Dynamic Link", "commission_receiver_type", "o"),
	COL("col_o"),
	F("commission_arrangement", "Arrangement", "Select", ["Centralized", "Direct"], "o"),
	F("assigned_unit", "Assigned Unit", "Link", "DSA Organizational Unit", "oi"),
	F("assigned_employee", "Assigned Employee", "Link", "Employee", "oi"),
	SEC("sec_acc", "ERPNext Accounting"),
	F("company", "Company", "Link", "Company", "o"),
	F("commission_invoice", "Commission Invoice Batch", "Link", "DSA Commission Invoice", "oni"),
	F("sales_invoice", "Sales Invoice", "Link", "Sales Invoice", "on"),
	F("invoice_date", "Invoice Date", "Date", None, "on"),
	SEC("sec_sh", "Commission Sharing"),
	F("shares", "Shares", "Table", "DSA Commission Share", "o"),
	F("franchise_share_total", "Franchise Share", "Currency", None, "o"),
	F("employee_share_total", "Employee Share", "Currency", None, "o"),
	F("agent_share_total", "Agent Share", "Currency", None, "o"),
	F("dsa_override_total", "DSA Override Share", "Currency", None, "o"),
	F("dsa_retained_amount", "Retained by Receiver", "Currency", None, "o"),
], PS(["System Manager"], "R") + PS(OWN, "rwRep") + PS(["Accounts Executive"], "rwRp")
	+ PS(["Credit Manager"], "rRp") + PS(MGR, "rRp") + PS(["Sales Executive", "Relationship Manager", "DSA Agent"], "r"),
	prefix="DSA-COM-.YYYY.-", title="application", search="application, lender, sales_invoice", track=True)

DT("DSA Commission Ledger", [
	F("posting_date", "Posting Date", "Date", None, "rlo"),
	F("commission", "Commission", "Link", "DSA Commission", "rlfio"),
	F("disbursement", "Disbursement", "Link", "DSA Loan Disbursement", "o"),
	F("ledger_type", "Ledger", "Select", ["Receivable", "Payable"], "rlfo"),
	F("entry_type", "Entry Type", "Select", ["Accrual", "Settlement", "TDS", "Adjustment", "Reversal"], "rlfo"),
	F("party_doctype", "Party Type", "Link", "DocType", "o"),
	F("party", "Party", "Dynamic Link", "party_doctype", "lfo"),
	F("share_row", "Share Row", "Data", None, "o"),
	F("debit", "Debit", "Currency", None, "lo"),
	F("credit", "Credit", "Currency", None, "lo"),
	F("reference_doctype", "Reference Type", "Link", "DocType", "o"),
	F("reference_name", "Reference", "Dynamic Link", "reference_doctype", "o"),
	F("remarks", "Remarks", "Small Text", None, "o"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN + ["Accounts Executive"], "rRep") + PS(["Credit Manager"] + MGR, "rR"),
	prefix="DSA-CL-.YYYY.-", title="commission", search="commission, party")

DT("DSA Commission Settlement Item", [
	F("commission", "Commission", "Link", "DSA Commission", "rl"),
	F("share_row", "Share Row", "Data", None, "l", description="Name of the share row for payouts; blank for lender receipts."),
	F("outstanding_before", "Outstanding Before", "Currency", None, "o"),
	F("amount", "Amount", "Currency", None, "rl"),
	F("tds_amount", "TDS Deducted", "Currency", None, "l"),
], [], child=True)

DT("DSA Commission Settlement", [
	F("settlement_type", "Settlement Type", "Select", ["Payout To Beneficiary"], "rlf d:Payout To Beneficiary"),
	F("posting_date", "Posting Date", "Date", None, "rl d:Today"),
	F("company", "Company", "Link", "Company", "r"),
	F("party_doctype", "Party Type", "Link", "DocType", "r"),
	F("party", "Party", "Dynamic Link", "party_doctype", "rl"),
	F("mode_of_payment", "Mode of Payment", "Link", "Mode of Payment", "r"),
	F("reference_no", "Reference No (UTR / Cheque)", "Data"),
	F("reference_date", "Reference Date", "Date"),
	SEC("sec_items", "Items"),
	F("items", "Items", "Table", "DSA Commission Settlement Item", "r"),
	F("total_amount", "Total Amount", "Currency", None, "lo"),
	F("total_tds", "Total TDS", "Currency", None, "o"),
	SEC("sec_acc", "ERPNext Documents"),
	F("payment_entry", "Payment Entry", "Link", "Payment Entry", "on"),
	F("journal_entry", "Journal Entry", "Link", "Journal Entry", "on"),
	F("remarks", "Remarks", "Small Text"),
	AMEND(),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcsxaRp") + PS(OWN, "rwcsxaeRp") + PS(["Credit Manager"], "rRp"),
	prefix="DSA-SET-.YYYY.-", title="party", submittable=True, search="party, reference_no")

DT("DSA Settings", [
	SEC("sec_acc", "ERPNext Accounting"),
	F("default_company", "Default Company", "Link", "Company"),
	F("commission_item", "Commission Service Item (Sales Invoice)", "Link", "Item"),
	F("payout_item", "Payout Service Item (Purchase Invoice)", "Link", "Item"),
	F("accounting", "Company Accounting Configuration", "Table", "DSA Company Accounting"),
	F("submit_invoice_on_generation", "Submit Commission Sales Invoice Immediately After Approval", "Check", None, "d:0",
	  description="Off (recommended): the Sales Invoice is created as a draft for Accounts to review and submit in ERPNext."),
	F("payout_requires_receipt", "Release Shares Only Against Amounts Received", "Check", None, "d:1"),
	F("allow_partial_receipts", "Allow Partial Receipts Against Lender Statements", "Check", None, "d:1"),
	SEC("sec_tax", "GST / TDS (leave disabled unless applicable)"),
	F("gst_enabled", "Apply GST on Commission Invoices", "Check"),
	F("tds_enabled", "Track TDS Deducted by Lenders", "Check"),
	F("payout_tds_enabled", "Apply TDS on Payouts via ERPNext Tax Withholding Category", "Check",
	  description="Rates and thresholds come from the beneficiary's Tax Withholding Category; nothing is hard-coded."),
	SEC("sec_auto", "Automation"),
	F("auto_assign_enabled", "Auto-assign Applications", "Check", None, "d:1"),
	F("block_cross_org_duplicates", "Block Cross-organization Duplicate Customers", "Check", None, "d:1"),
	F("default_commission_arrangement", "Default Commission Arrangement", "Select", ["Centralized", "Direct"], "d:Centralized"),
	F("reminder_cooldown_days", "Minimum Days Between Repeat Reminders", "Int", None, "d:3"),
	F("reminder_max_count", "Maximum Reminders per Item", "Int", None, "d:5"),
	F("document_reminder_days", "Pending Document Reminder (Days)", "Int", None, "d:3"),
	F("approval_reminder_days", "Pending Approval Reminder (Days)", "Int", None, "d:2"),
	F("query_reminder_days", "Open Lender Query Reminder (Days)", "Int", None, "d:3"),
	F("allow_self_verification", "Allow Uploader to Verify Own Document", "Check"),
	SEC("sec_risk", "Risk Model Thresholds"),
	F("risk_max_foir", "Max Acceptable FOIR (%)", "Percent", None, "d:50"),
	F("risk_max_ltv", "Max Acceptable LTV (%)", "Percent", None, "d:80"),
	F("risk_min_credit_score", "Minimum Credit Score", "Int", None, "d:650"),
	F("risk_low_max_score", "Low Risk Up To (Risk Score)", "Int", None, "d:25"),
	F("risk_medium_max_score", "Medium Risk Up To (Risk Score)", "Int", None, "d:50"),
	F("risk_high_max_score", "High Risk Up To (Risk Score)", "Int", None, "d:75"),
	SEC("sec_cb", "Credit Bureau Integration"),
	F("credit_bureau_mode", "Mode", "Select", ["Manual", "API"], "d:Manual",
	  description="Manual: analysts enter reports. API: requires a provider registered via the dsa_credit_bureau_providers hook."),
	F("credit_bureau_provider", "Provider Key", "Data", None, "", dep="eval:doc.credit_bureau_mode=='API'"),
	F("credit_bureau_base_url", "API Base URL", "Data", None, "", dep="eval:doc.credit_bureau_mode=='API'"),
	F("credit_bureau_client_id", "Client ID", "Data", None, "", dep="eval:doc.credit_bureau_mode=='API'"),
	F("credit_bureau_client_secret", "Client Secret", "Password", None, "", dep="eval:doc.credit_bureau_mode=='API'"),
], PS(["System Manager"] + OWN, "rwp") + PS(["Accounts Executive", "Credit Manager"], "r"), single=True)



# ============================================================================ v2 additions
ACCT = ["Accounts Executive", "Accounts Manager"]
DT("DSA Company Accounting", [
	F("company", "Company", "Link", "Company", "rl"),
	F("cost_center", "Cost Center", "Link", "Cost Center", "l"),
	F("income_account", "Commission Income Account", "Link", "Account"),
	F("commission_expense_account", "Commission Expense Account", "Link", "Account", "l"),
	F("sales_taxes_template", "GST Sales Taxes and Charges Template", "Link", "Sales Taxes and Charges Template"),
	F("tds_receivable_account", "TDS Receivable Account (lender deductions)", "Link", "Account"),
	F("bank_charges_account", "Short-payment Write-off Account", "Link", "Account"),
], [], child=True)

DT("DSA Customer Identity", [
	F("identity_key", "Identity Key", "Data", None, "rlu"),
	F("identity_type", "Type", "Select", ["Mobile", "Email", "PAN"], "rlf"),
	F("customer", "Customer", "Link", "Customer", "rli"),
], PS(["System Manager"], "rR"), naming="field", autoname_field="identity_key", title="identity_key")

DT("DSA Automation Log", [
	F("job_key", "Job Key", "Data", None, "rlu"),
	F("job_type", "Type", "Data", None, "lf"),
	F("reference_doctype", "Reference Type", "Link", "DocType", "l"),
	F("reference_name", "Reference", "Dynamic Link", "reference_doctype", "l"),
	F("status", "Status", "Select", ["Open", "Resolved", "Gave Up"], "lf d:Open"),
	F("attempts", "Attempts", "Int", None, "l"),
	F("last_attempt_on", "Last Attempt", "Datetime", None, "l"),
	F("last_error", "Last Error", "Small Text"),
], PS(["System Manager"] + OWN, "rwRe"), naming="field", autoname_field="job_key", title="job_key")

DT("DSA Lender Submission Document", [
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "rlfi"),
	F("application", "Loan Application", "Link", "DSA Loan Application", "lfio", fetch="bank_link.application"),
	F("lender", "Lender", "Link", "DSA Lender", "lfio", fetch="bank_link.lender"),
	F("document_type", "Document Type", "Link", "DSA Document Type", "rlfi"),
	F("party_role", "Party", "Select", PARTY_ROLES, "rlf d:Applicant"),
	F("party_name", "Party Name", "Data", None, "l"),
	F("rule_row", "Lender Document Rule Row", "Data", None, "ho"),
	F("is_mandatory", "Mandatory", "Check", None, "l d:1"),
	COL("col_s"),
	F("status", "Status", "Select", ["Pending", "Uploaded", "Under Verification", "Verified", "Rejected", "Waived"], "lfion d:Pending"),
	F("source_document", "Reused Application Document", "Link", "DSA Loan Document", "i"),
	F("file", "File (private)", "Attach"),
	F("attempt_no", "Submission Attempt", "Int", None, "on d:1"),
	F("uploaded_by", "File Uploaded By", "Link", "User", "on"),
	F("uploaded_on", "Uploaded On", "Datetime", None, "on"),
	F("verified_by", "Verified By", "Link", "User", "on"),
	F("verified_on", "Verified On", "Datetime", None, "on"),
	F("rejection_reason", "Rejection Reason", "Small Text", None, "on"),
	F("remarks", "Remarks", "Small Text"),
	*SCOPE(),
], PS(["System Manager"], "R") + PS(OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(FRONT + PROC + CREDIT, "rwcRp")
	+ PS(["Legal Executive", "Technical Executive"], "rwRp") + PS(["DSA Agent"], "rwc"),
	prefix="DSA-LSD-.YYYY.-", title="document_type", search="application, lender, document_type, party_name")

DT("DSA Commission Adjustment", [
	F("commission", "Commission", "Link", "DSA Commission", "rlfi"),
	F("share_row", "Share Row (blank = receivable side)", "Data"),
	F("amount", "Signed Amount (negative reduces)", "Currency", None, "rl"),
	F("reason", "Reason", "Small Text", None, "r"),
	F("business_owner", "Business Owner", "Link", "DSA Entity", "oi", fetch="commission.business_owner"),
	F("operating_entity", "Operating Entity", "Link", "DSA Entity", "oi", fetch="commission.operating_entity"),
	AMEND(),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcRp") + PS(OWN, "rwcsxaRep") + PS(["Accounts Manager"], "rsxaR"),
	prefix="DSA-ADJ-.YYYY.-", title="commission", submittable=True)

DT("DSA Commission Invoice Item", [
	F("commission", "Commission", "Link", "DSA Commission", "rl"),
	F("application", "Application", "Link", "DSA Loan Application", "lo"),
	F("disbursement", "Disbursement", "Link", "DSA Loan Disbursement", "o"),
	F("gross_commission", "Gross Commission", "Currency", None, "lo"),
	F("gst_amount", "GST", "Currency", None, "lo"),
	F("line_total", "Line Total", "Currency", None, "lo"),
], [], child=True)

DT("DSA Commission Invoice", [
	F("lender", "Lender", "Link", "DSA Lender", "rlfi"),
	F("company", "Company", "Link", "Company", "rlfi"),
	F("receiver_entity", "Receiver Entity", "Link", "DSA Entity", "ri"),
	F("status", "Status", "Select", ["Draft", "Pending Approval", "Approved", "Invoice Drafted", "Invoiced", "Cancelled"],
	  "lfion d:Draft"),
	SEC("sec_p", "Period"),
	F("period_from", "Period From", "Date", None, "r"),
	F("period_to", "Period To", "Date", None, "r"),
	F("invoice_date", "Invoice Date", "Date", None, "r d:Today"),
	SEC("sec_i", "Eligible Commission Calculations (Accounts review)"),
	F("items", "Items", "Table", "DSA Commission Invoice Item", "r"),
	F("total_commission", "Total Commission", "Currency", None, "lo"),
	F("total_gst", "Total GST", "Currency", None, "o"),
	F("invoice_total", "Invoice Total", "Currency", None, "lo"),
	SEC("sec_a", "Approval and ERPNext Reference"),
	F("approved_by", "Approved By", "Link", "User", "on"),
	F("approved_on", "Approved On", "Datetime", None, "on"),
	F("sales_invoice", "Sales Invoice", "Link", "Sales Invoice", "on"),
	F("remarks", "Remarks", "Small Text"),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcRp") + PS(OWN + ["Accounts Manager"], "rwcRpe")
	+ PS(["Credit Manager"], "rR"),
	prefix="DSA-CINV-.YYYY.-", title="lender", search="lender, company, sales_invoice", track=True)

DT("DSA Payout Statement Item", [
	F("commission", "Commission", "Link", "DSA Commission", "rl"),
	F("commission_invoice", "Commission Invoice", "Link", "DSA Commission Invoice", "o"),
	F("expected_amount", "Expected (outstanding)", "Currency", None, "lo"),
	F("reported_amount", "Reported by Lender (gross)", "Currency", None, "rl"),
	F("tds_amount", "TDS Deducted", "Currency", None, "l"),
	F("applied_amount", "Applied to Invoice", "Currency", None, "lo"),
	F("difference", "Difference (reported - expected)", "Currency", None, "lo"),
	F("variance_type", "Variance", "Select", ["Match", "Short Payment", "Excess Payment"], "lo"),
	F("dispute_status", "Dispute", "Select", ["None", "Disputed", "Resolved", "Written Off"], "l d:None"),
	F("dispute_notes", "Dispute Notes", "Small Text"),
	F("posted", "Receipt Posted", "Check", None, "o"),
], [], child=True)

DT("DSA Lender Payout Statement", [
	F("lender", "Lender", "Link", "DSA Lender", "rlfi"),
	F("company", "Company", "Link", "Company", "rlfi"),
	F("receiver_entity", "Receiver Entity", "Link", "DSA Entity", "ri"),
	F("statement_date", "Statement Date", "Date", None, "rl"),
	F("period_from", "Period From", "Date", None, "r"),
	F("period_to", "Period To", "Date", None, "r"),
	F("statement_file", "Original Statement (private)", "Attach", None, "r"),
	SEC("sec_r", "Actual Receipt"),
	F("mode_of_payment", "Mode of Payment", "Link", "Mode of Payment", "r"),
	F("receipt_reference", "Receipt Reference (UTR)", "Data", None, "r"),
	F("receipt_date", "Receipt Date", "Date", None, "r"),
	SEC("sec_i", "Statement Lines"),
	F("items", "Statement Lines", "Table", "DSA Payout Statement Item", "r"),
	F("total_expected", "Total Expected", "Currency", None, "o"),
	F("total_reported", "Total Reported", "Currency", None, "lo"),
	F("total_tds", "Total TDS", "Currency", None, "o"),
	F("total_applied", "Total Applied", "Currency", None, "o"),
	F("total_difference", "Total Difference", "Currency", None, "o"),
	F("payment_entries", "Payment Entries", "Small Text", None, "o"),
	AMEND(),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcsxaRp") + PS(OWN + ["Accounts Manager"], "rwcsxaRpe")
	+ PS(["Credit Manager"], "rR"),
	prefix="DSA-LPS-.YYYY.-", title="lender", submittable=True, search="lender, receipt_reference")

DT("DSA Commission Clawback", [
	F("commission", "Original Commission Calculation", "Link", "DSA Commission", "rlfi"),
	F("lender", "Lender", "Link", "DSA Lender", "lo", fetch="commission.lender"),
	F("lender_reference", "Lender Clawback Reference", "Data", None, "rl"),
	F("clawback_date", "Date", "Date", None, "rl"),
	F("reason", "Reason", "Small Text", None, "r"),
	F("evidence", "Evidence (private)", "Attach"),
	F("status", "Status", "Select", ["Draft", "Pending Approval", "Approved", "Rejected", "Applied", "Cancelled"], "lfion d:Draft"),
	SEC("sec_l", "Lender Side"),
	F("lender_clawback_amount", "Lender Clawback Amount", "Currency", None, "rl"),
	F("credit_note", "ERPNext Credit Note", "Link", "Sales Invoice", "on"),
	SEC("sec_f", "Franchise Recovery (separately determined; not assumed equal)"),
	F("franchise_share_row", "Franchise Share Row", "Data"),
	F("franchise_recovery_amount", "Franchise Recovery Amount", "Currency"),
	F("franchise_settlement", "Applied In Franchise Settlement", "Link", "DSA Franchise Settlement", "on"),
	SEC("sec_a", "Approval"),
	F("approved_by", "Approved By", "Link", "User", "on"),
	F("approved_on", "Approved On", "Datetime", None, "on"),
	F("approval_remarks", "Approval Remarks", "Small Text"),
	F("business_owner", "Business Owner", "Link", "DSA Entity", "oi", fetch="commission.business_owner"),
	F("operating_entity", "Operating Entity", "Link", "DSA Entity", "oi", fetch="commission.operating_entity"),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcRp") + PS(OWN + ["Accounts Manager"], "rwcRpe")
	+ PS(["Credit Manager"], "rR"),
	prefix="DSA-CLB-.YYYY.-", title="commission", search="commission, lender, lender_reference", track=True)

DT("DSA Settlement Payment", [
	F("payment_entry", "Payment Entry", "Link", "Payment Entry", "lo"),
	F("payment_date", "Date", "Date", None, "lo"),
	F("amount", "Amount", "Currency", None, "lo"),
	F("reference_no", "Reference", "Data", None, "o"),
], [], child=True)

DT("DSA Franchise Settlement Item", [
	F("commission", "Commission", "Link", "DSA Commission", "rl"),
	F("share_row", "Share Row", "Data", None, "rl"),
	F("application", "Application", "Link", "DSA Loan Application", "lo"),
	F("gross_share", "Eligible Share", "Currency", None, "rlo"),
	F("clawback", "Clawback", "Link", "DSA Commission Clawback", "o"),
	F("clawback_deduction", "Approved Clawback Recovery", "Currency", None, "lo"),
	F("other_deduction", "Other Approved Deduction", "Currency", None, "l"),
	F("other_deduction_reason", "Deduction Reason", "Data", None, "", mand="eval:doc.other_deduction"),
	F("net_amount", "Net Before TDS", "Currency", None, "lo"),
], [], child=True)

DT("DSA Franchise Settlement", [
	F("franchise_entity", "Franchise Entity", "Link", "DSA Entity", "rlfi"),
	F("company", "Company", "Link", "Company", "rlfi"),
	F("period_from", "Period From", "Date", None, "r"),
	F("period_to", "Period To", "Date", None, "r"),
	F("status", "Status", "Select", ["Draft", "Pending Approval", "Approved", "Invoiced", "Partially Paid", "Paid", "Cancelled"],
	  "lfion d:Draft"),
	F("receiver_entity", "Paying Entity", "Link", "DSA Entity", "i"),
	SEC("sec_i", "Eligible Franchise Shares"),
	F("items", "Items", "Table", "DSA Franchise Settlement Item", "r"),
	SEC("sec_t", "Totals"),
	F("gross_share", "Gross Share", "Currency", None, "o"),
	F("clawback_deductions", "Approved Clawback Deductions", "Currency", None, "o"),
	F("other_deductions", "Other Approved Deductions", "Currency", None, "o"),
	F("net_before_tds", "Net Before TDS", "Currency", None, "lo"),
	COL("col_t"),
	F("tds_amount", "TDS (computed by ERPNext)", "Currency", None, "o"),
	F("net_payable", "Net Payable After TDS", "Currency", None, "lo"),
	F("paid_amount", "Paid", "Currency", None, "lo"),
	F("outstanding_amount", "Outstanding (from ERPNext)", "Currency", None, "lo"),
	SEC("sec_a", "Approval and ERPNext References"),
	F("approved_by", "Approved By", "Link", "User", "on"),
	F("approved_on", "Approved On", "Datetime", None, "on"),
	F("purchase_invoice", "Purchase Invoice", "Link", "Purchase Invoice", "on"),
	F("payments", "Payments", "Table", "DSA Settlement Payment", "o"),
	F("remarks", "Remarks", "Small Text"),
], PS(["System Manager"], "R") + PS(["Accounts Executive"], "rwcRp") + PS(OWN + ["Accounts Manager"], "rwcRpe")
	+ PS(["Franchise Owner"], "rR"),
	prefix="DSA-FST-.YYYY.-", title="franchise_entity", search="franchise_entity, purchase_invoice", track=True)


# ----------------------------------------------------------------------------- writer
def to_snake(name):
	return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def class_name(name):
	return "".join(w for w in re.split(r"[^A-Za-z0-9]+", name))


def build(d):
	fields = []
	for f in d["fields"]:
		f = dict(f)
		if f.pop("options_doctype", False):
			f["options"] = d["name"]
		if d["child"]:
			f.setdefault("in_list_view", 0)
		fields.append(f)
	out = {
		"actions": [], "allow_rename": 0, "creation": "2026-12-04 12:00:00.000000",
		"doctype": "DocType", "engine": "InnoDB",
		"field_order": [f["fieldname"] for f in fields], "fields": fields,
		"index_web_pages_for_search": 0, "links": [], "modified": MODIFIED, "modified_by": "Administrator",
		"module": "DSA", "name": d["name"], "owner": "Administrator", "permissions": d["perms"],
		"sort_field": "modified", "sort_order": "DESC", "states": [],
	}
	if d["child"]:
		out.update({"istable": 1, "editable_grid": 1})
		out.pop("sort_field"); out.pop("sort_order")
	elif d["single"]:
		out.update({"issingle": 1})
		out.pop("sort_field"); out.pop("sort_order")
	else:
		out["track_changes"] = 1
		if d["naming"] == "field":
			out["autoname"] = "field:" + d["autoname_field"]
			out["naming_rule"] = "By fieldname"
		else:
			out["autoname"] = "naming_series:"
			out["naming_rule"] = 'By "Naming Series" field'
			if not any(f["fieldname"] == "naming_series" for f in fields):
				ns = {"fieldname": "naming_series", "fieldtype": "Select", "label": "Series",
					  "options": d["prefix"], "default": d["prefix"], "reqd": 1, "set_only_once": 1}
				fields.insert(0, ns)
				out["field_order"].insert(0, "naming_series")
			else:
				for f in fields:
					if f["fieldname"] == "naming_series":
						f["options"] = d["prefix"]; f["default"] = d["prefix"]
		if d["title"]:
			out["title_field"] = d["title"]
		if d["search"]:
			out["search_fields"] = d["search"]
		if d["submittable"]:
			out["is_submittable"] = 1
	out["permissions"] = merge_perms(out["permissions"])
	return out


def merge_perms(perms):
	seen = {}
	for p in perms:
		key = (p["role"], p.get("permlevel", 0))
		if key in seen:
			seen[key].update(p)
		else:
			seen[key] = dict(p)
	return list(seen.values())


def write_doctype(d):
	folder = os.path.join(ROOT, to_snake(d["name"]))
	os.makedirs(folder, exist_ok=True)
	init = os.path.join(folder, "__init__.py")
	if not os.path.exists(init):
		open(init, "w").close()
	with open(os.path.join(folder, to_snake(d["name"]) + ".json"), "w") as fh:
		json.dump(build(d), fh, indent=1, sort_keys=True)
		fh.write("\n")
	py = os.path.join(folder, to_snake(d["name"]) + ".py")
	if not os.path.exists(py):
		with open(py, "w") as fh:
			fh.write("from frappe.model.document import Document\n\n\nclass %s(Document):\n    pass\n" % class_name(d["name"]))


if __name__ == "__main__":
	for d in DOCTYPES:
		write_doctype(d)
	print("generated", len(DOCTYPES), "doctypes")
