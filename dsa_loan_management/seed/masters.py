"""Configuration and master data: settings, types, products, lenders, lender products, commission rules."""
from __future__ import annotations

import frappe

from . import core
from .core import REPORT, ago, guarded, make, make_contact, mobile
from .data_masters import *  # noqa: F401,F403


def fy_start():
	t = core.today()
	return f"{t.year if t.month >= 4 else t.year - 1}-04-01"


# ------------------------------------------------------------------ settings
def seed_settings(company):
    s = frappe.get_doc("DSA Settings")
    if not s.default_company:
        s.default_company = company
        s.save(ignore_permissions=True)
        REPORT.made("DSA Settings (default company configured)")
    else:
        REPORT.skip("DSA Settings (existing configuration preserved)")


# ------------------------------------------------------------------ types
def seed_types():
	for name, desc in EXTRA_LOAN_TYPES:
		make("DSA Loan Type", {"loan_type_name": name, "description": desc, "status": "Active"}, key=name)
	for name, cat, sens in EXTRA_DOC_TYPES:
		make("DSA Document Type", {"document_type_name": name, "category": cat, "is_sensitive": sens,
								   "description": f"{name} as required by lenders for home-finance files."}, key=name)


# ------------------------------------------------------------------ document rule builders
def _r(dt, applies="Applicant", emp="Any", m=1, remarks=None):
	return {"document_type": dt, "applies_to": applies, "employment_type": emp, "is_mandatory": m, "is_active": 1, "remarks": remarks}


SE = ("Self Employed Business", "Self Employed Professional")


def income_rules(kind, applies="Applicant"):
	if kind == "sal":
		return [_r("Salary Slips", applies, "Salaried"), _r("Bank Statements", applies), _r("Employment Proof", applies, "Salaried")]
	if kind in ("sep", "seb"):
		e = SE[1] if kind == "sep" else SE[0]
		return [_r("Income Tax Returns", applies, e), _r("Bank Statements", applies), _r("Business Proof", applies, e)]
	# lap / bt: either salaried or self employed
	return ([_r("Salary Slips", applies, "Salaried"), _r("Income Tax Returns", applies, SE[0]), _r("Income Tax Returns", applies, SE[1]),
			 _r("Business Proof", applies, SE[0]), _r("Bank Statements", applies)])


def product_docs(product, kind):
	rows = [_r("PAN Card"), _r("Aadhaar Card (masked copy)"), _r("Address Proof"), _r("Passport Size Photograph", m=0),
			_r("Signed Application Form")] + income_rules(kind)
	if kind == "sal":
		rows.append(_r("Form 16", emp="Salaried", m=0))
	if kind == "seb":
		rows.append(_r("GST Registration Certificate", emp=SE[0], m=0))
	if kind == "bt":
		rows += [_r("Existing Loan Statement"), _r("Foreclosure Letter", m=0)]
	if kind == "lap" or product in (P_RESALE, P_CONS, P_PLOT, P_CPP):
		rows.append(_r("Property Documents", m=1 if kind == "lap" else 0))
	if product == P_RESALE:
		rows.append(_r("Sale Agreement", m=0))
	if product == P_PLOT:
		rows.append(_r("Allotment Letter", m=0))
	# co-applicant
	rows += [_r("PAN Card", "Co-Applicant"), _r("Aadhaar Card (masked copy)", "Co-Applicant")]
	rows += [x for x in income_rules("lap" if kind in ("lap", "bt") else kind, "Co-Applicant") if x["document_type"] != "Employment Proof"
			 and x["document_type"] != "Business Proof"]
	return rows


def lender_docs(lender, kind, product):
	rows = [_r("PAN Card"), _r("Aadhaar Card (masked copy)"), _r("Address Proof"), _r("Signed Application Form"), _r("Bank Statements")]
	if kind in ("sal",):
		rows += [_r("Salary Slips", emp="Salaried")]
		if lender not in ("State Bank of India",):
			rows.append(_r("Employment Proof", emp="Salaried"))
	elif kind in ("sep", "seb"):
		rows += [_r("Income Tax Returns", emp=SE[1] if kind == "sep" else SE[0])]
	else:
		rows += [_r("Salary Slips", emp="Salaried"), _r("Income Tax Returns", emp=SE[0]), _r("Income Tax Returns", emp=SE[1])]
	if lender in ("State Bank of India", "Bank of Baroda", "Saraswat Co-operative Bank"):
		rows.append(_r("Passport Size Photograph"))
	if lender in ("HDFC Bank", "ICICI Bank", "Axis Bank"):
		rows.append(_r("Form 16", emp="Salaried", m=0))
	if kind == "lap" or product in (P_CPP,):
		rows.append(_r("Property Documents"))
	if kind == "bt":
		rows.append(_r("Existing Loan Statement"))
	rows += [_r("PAN Card", "Co-Applicant"), _r("Aadhaar Card (masked copy)", "Co-Applicant")]
	return rows


def eligibility(kind, lender_cat, product):
	score = {"Bank": 720, "Cooperative Bank": 700, "Housing Finance Company": 700, "NBFC": 680}.get(lender_cat, 700)
	foir = {"Bank": 50, "Cooperative Bank": 50, "Housing Finance Company": 55, "NBFC": 60}.get(lender_cat, 50)
	ltv = 65 if kind == "lap" else 70 if product == P_PLOT else 80
	mk = lambda et, inc, a1, a2, yrs, rem: {"employment_type": et, "min_monthly_income": inc, "min_age": a1, "max_age": a2,
											"min_credit_score": score, "max_foir": foir, "max_ltv": ltv, "min_employment_years": yrs, "remarks": rem}
	if kind == "sal":
		return [mk("Salaried", 25000, 21, 60, 1, "Minimum 1 year in current job; salary credited to bank account")]
	if kind == "sep":
		return [mk("Self Employed Professional", 40000, 25, 65, 2, "Minimum 2 years of practice with ITR filed")]
	if kind == "seb":
		return [mk("Self Employed Business", 40000, 25, 65, 3, "Minimum 3 years of business continuity; ITR and audited financials")]
	return [mk("Salaried", 30000, 23, 60, 2, "Salary account preferred"), mk("Self Employed Business", 50000, 25, 65, 3, "Business vintage 3 years"),
			mk("Self Employed Professional", 50000, 25, 65, 2, "Practice vintage 2 years")]


def geography(lender, cat):
	rows = [{"state": "Maharashtra", "is_serviceable": 1}]
	if lender not in ("Saraswat Co-operative Bank", "LIC Housing Finance"):
		rows.append({"state": "Gujarat", "is_serviceable": 1})
	if lender in ("HDFC Bank", "ICICI Bank", "Axis Bank", "Bajaj Housing Finance", "Cholamandalam Investment and Finance"):
		rows.append({"state": "Madhya Pradesh", "city": "Indore", "is_serviceable": 1})
	if cat in ("Bank", "Housing Finance Company"):
		rows.append({"state": "Maharashtra", "city": "Gadchiroli", "is_serviceable": 0})
	return rows


# ------------------------------------------------------------------ products
def seed_products():
	for name, (kind, lo, hi, tlo, thi, rlo, rhi, desc) in PRODUCTS.items():
		make("DSA Loan Product", {
			"product_name": name, "loan_type": LOAN_TYPE_OF[name], "status": "Inactive" if name in INACTIVE_PRODUCTS else "Active",
			"min_loan_amount": lo, "max_loan_amount": hi, "min_tenure_months": tlo, "max_tenure_months": thi,
			"indicative_rate_min": rlo, "indicative_rate_max": rhi, "description": desc,
			"eligibility": [{k: v for k, v in e.items() if k not in ("min_credit_score",)} | {"min_credit_score": 700} for e in eligibility(kind, "Bank", name)],
			"required_documents": product_docs(name, kind)}, key=name)


# ------------------------------------------------------------------ lenders
def _customer_defaults():
	cg = frappe.db.get_value("Customer Group", "Commercial") or frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
	tr = frappe.db.get_value("Territory", "India") or frappe.db.get_value("Territory", {"is_group": 0}, "name")
	return cg, tr


def _phone(ho):
	code = "020" if "Pune" in ho else "011" if "Delhi" in ho else "044" if "Chennai" in ho else "022"
	return f"{code}-{core.digits(ho, 8)}"


def seed_lenders():
	cg, tr = _customer_defaults()
	pool = iter(LENDER_CONTACTS)
	for name, (cat, web, ho, tat, branches) in LENDERS.items():
		abbr = LENDER_ABBR[name]
		cust = make("Customer", {"customer_name": LENDER_CUSTOMER[name], "customer_type": "Company", "customer_group": cg, "territory": tr},
					key={"customer_name": LENDER_CUSTOMER[name]})
		contacts = []
		for i in range(2):
			first, last, desig, region = next(pool)
			c = make_contact(first, last, mobile(f"lc:{first}{last}"), f"{first}.{last}@{abbr}.example".lower(), desig, name)
			contacts.append({"contact": c, "designation": desig, "region": region, "is_primary": 1 if i == 0 else 0})
		notes = (f"<p>Login through the lender's DSA portal; keep the login acknowledgement with the file. Typical sanction TAT is "
				 f"{tat} working days from a complete login.</p><p>Disbursement requests are raised only after the executed agreement and "
				 f"property papers are verified. Queries are normally e-mailed by the credit desk and must be answered within 3 days.</p>")
		make("DSA Lender", {"lender_name": name, "lender_category": cat, "status": "Active", "customer": cust, "head_office_address": ho,
							"website": web, "support_email": f"partner.desk@{abbr}.example", "support_phone": _phone(ho),
							"default_tat_days": tat, "processing_notes": notes, "integration_mode": "Manual", "contacts": contacts,
							"branches": [{"branch_name": b[0], "branch_code": b[1], "city": b[2], "state": b[3], "is_active": 1} for b in branches]},
			 key=name)


def seed_lender_products():
	for lender, product, scheme, rlo, rhi, pf in LLP:
		kind, lo, hi, tlo, thi, *_ = PRODUCTS[product]
		cat = LENDERS[lender][0]
		if lender == "Saraswat Co-operative Bank":
			thi = min(thi, 240)
		make("DSA Lender Loan Product", {
			"lender": lender, "loan_product": product, "scheme_name": scheme, "status": "Active", "valid_from": fy_start(),
			"min_loan_amount": lo, "max_loan_amount": hi, "min_tenure_months": tlo, "max_tenure_months": thi,
			"interest_rate_min": rlo, "interest_rate_max": rhi, "processing_fee_percent": pf,
			"eligibility": eligibility(kind, cat, product), "geography": geography(lender, cat),
			"required_documents": lender_docs(lender, kind, product),
			"processing_requirements": f"<p>{scheme}: login with applicant KYC, income proof and 6 months' bank statements. "
									   f"Valuation and legal scrutiny are done by the lender's empanelled vendors; charges are collected at sanction.</p>"},
			key={"lender": lender, "loan_product": product, "scheme_name": scheme})


def llp_name(lender, product, scheme=None):
	f = {"lender": lender, "loan_product": product}
	if scheme:
		f["scheme_name"] = scheme
	return frappe.db.get_value("DSA Lender Loan Product", f, "name")


# ------------------------------------------------------------------ commission rules
def seed_rules():
	vf = fy_start()
	lender_rule = lambda name, lender, pct, product=None, slabs=(), remarks=None: {
		"rule_name": name, "rule_type": "Lender Commission", "is_active": 1, "priority": 10, "lender": lender, "loan_product": product,
		"valid_from": vf, "calculation_type": "Percentage", "value": pct, "calculation_base": "Disbursed Amount",
		"gst_applicable": 1, "tds_applicable": 1, "tds_percent": 2,
		"slabs": [{"min_amount": a, "max_amount": b, "calculation_type": "Percentage", "value": v} for a, b, v in slabs],
		"remarks": remarks or "As per lender DSA payout grid for the current financial year; GST extra, lender deducts TDS under section 194H."}
	for lender, (pct, slabs) in LENDER_PAYOUT.items():
		make("DSA Commission Rule", lender_rule(f"{lender} \u2013 Home Finance Payout", lender, pct, slabs=slabs), key={"rule_name": f"{lender} \u2013 Home Finance Payout"})
	for lender, product, pct in PRODUCT_PAYOUT:
		n = f"{lender} \u2013 {product} Payout"
		make("DSA Commission Rule", lender_rule(n, lender, pct, product=product, remarks="Product-specific grid overrides the lender default."), key={"rule_name": n})
	share = lambda name, rtype, value, **kw: {"rule_name": name, "rule_type": rtype, "is_active": 1, "priority": 10, "valid_from": vf,
											  "calculation_type": "Percentage", "value": value, "calculation_base": "Gross Commission", **kw}
	rules = [
		share("Franchise Share \u2013 DSA Owned & Franchise Operated", "Franchise Share", 65, business_model="DSA Owned & Franchise Operated",
			  remarks="Franchise partner receives 65% of gross lender commission once the lender has paid."),
		share("Franchise Share \u2013 LAP Products", "Franchise Share", 60, business_model="DSA Owned & Franchise Operated", loan_product=P_LAP_R,
			  remarks="Lower share on LAP because of higher credit and legal effort at head office."),
		share("DSA Override \u2013 Direct Arrangement", "DSA Override", 15, business_model="DSA Owned & Franchise Operated", commission_arrangement="Direct",
			  remarks="Where the lender pays the franchise directly, the DSA retains a 15% override."),
		share("Employee Commission \u2013 Assigned Employee", "Employee Commission", 7, employee_basis="Assigned Employee",
			  remarks="Incentive to the employee who owns the file."),
		share(
			"Employee Commission – Lead Generator Bonus (FY25 scheme)",
			"Employee Commission",
			9,
			employee_basis="Lead Generating Employee",
			valid_from="2025-04-01",
			valid_to="2026-03-31",
			remarks="Closed scheme kept for audit; no longer matches new disbursements."
		),
		share("Agent Commission \u2013 Standard", "Agent Commission", 20, remarks="Referral agents are paid 20% of gross lender commission."),
		share("Agent Commission \u2013 SBI", "Agent Commission", 15, lender="State Bank of India", remarks="Lower SBI payout grid."),
		share("Agent Commission \u2013 LAP", "Agent Commission", 18, loan_product=P_LAP_R, remarks="LAP referrals carry a reduced share."),
	]
	for r in rules:
		make("DSA Commission Rule", r, key={"rule_name": r["rule_name"]})
