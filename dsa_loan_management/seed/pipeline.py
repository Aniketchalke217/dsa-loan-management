"""Walks every dossier in data_scenarios through the app's real lifecycle:
customer -> application -> checklist -> upload/verify -> bureau -> risk -> lender submission -> sanction -> agreement ->
disbursement -> commission. Statuses are produced by the app's own workflow code, never written directly."""
from __future__ import annotations

from datetime import timedelta

import frappe
from frappe.utils import add_days, getdate, nowdate

from dsa_loan_management import checklist, commission, customers, workflow

from . import core, crm, masters, org
from .core import REPORT, ago, ago_dt, digits, guarded, make, mobile, pan, setv
from .data_masters import LENDER_ABBR, LENDERS, LLP, PRODUCTS, P_CONS, P_LAP_R, P_RESALE
from .data_scenarios import SCENARIOS

SOCIETIES = ["Shree Samarth Apartments", "Om Sai Residency", "Gokul Heights", "Lakeview Towers", "Sai Kripa CHS", "Vrindavan Society",
			 "Ashirwad Park", "Kalpataru Enclave", "Mauli Nivas", "Rajhans Greens", "Swapnapurti CHS", "Yashodhan Heights"]
BUILDERS = ["Shree Vastu Developers LLP", "Kalpavruksha Realty Pvt Ltd", "Gajanan Constructions", "Sai Samarth Builders & Developers",
			"Raunak Realty Ventures", "Yashraj Housing Pvt Ltd", "Mauli Infra LLP", "Siddhivinayak Developers"]
BUREAUS = ["CIBIL", "Experian", "Equifax", "CRIF High Mark"]
SCORE_VERSION = {"CIBIL": "TransUnion CIBIL Score v3", "Experian": "Experian Credit Score", "Equifax": "Equifax Risk Score 3.1", "CRIF High Mark": "CRIF PERFORM Score"}
VER = {
	"PAN Card": ("Third-party Check", "PAN validated on the income-tax portal; name and date of birth match the application."),
	"Aadhaar Card (masked copy)": ("Manual Review", "Masked Aadhaar copy checked; last four digits and address match the KYC form."),
	"Address Proof": ("Manual Review", "Address matches the residential address declared; document is within 3 months."),
	"Passport Size Photograph": ("Manual Review", "Photograph is clear and matches the KYC."),
	"Signed Application Form": ("Manual Review", "Signatures match on every page; declaration initialled."),
	"Salary Slips": ("Employer Confirmation", "Last 3 salary slips tally with salary credits; employer HR confirmed employment."),
	"Form 16": ("Third-party Check", "Form 16 TRACES details match salary slips and the declared income."),
	"Bank Statements": ("Manual Review", "6-month statement reviewed: regular credits, no unexplained cash deposits."),
	"Employment Proof": ("Telephonic", "Employment, designation and tenure confirmed with the HR desk by telephone."),
	"Income Tax Returns": ("Third-party Check", "ITR acknowledgement verified; income agrees with computation of income."),
	"Business Proof": ("Field Visit", "Business premises visited; operations and signage verified."),
	"Property Documents": ("Manual Review", "Title chain and approved plan checked; sent for legal scrutiny."),
	"Existing Loan Statement": ("Third-party Check", "Statement of account confirms outstanding principal and 12 months of regular EMIs."),
	"GST Registration Certificate": ("Third-party Check", "GSTIN active on the GST portal; business name matches."),
	"Foreclosure Letter": ("Manual Review", "Foreclosure amount and validity checked against the loan statement."),
	"Sale Agreement": ("Manual Review", "Agreement for sale checked for parties, price and property description."),
}
CHILD_OFFSETS = [("DSA Loan Document", 1), ("DSA Credit Bureau Request", 12), ("DSA Credit Bureau Report", 13), ("DSA Risk Assessment", 15),
				 ("DSA Application Bank Link", 17), ("DSA Lender Submission Document", 17)]
RESOLVED_QUERY = {"S12", "S16", "S25"}
IDLE = {"S01": 3, "S02": 6, "S03": 7, "S04": 9, "S05": 11, "S06": 25, "S07": 10, "S08": 5, "S09": 6, "S10": 8, "S21": 13, "S22": 20, "S23": 50}


# ------------------------------------------------------------------ small helpers
def acts(sc):
	owner = org.UNITS[sc["unit"]][4]
	n = int(sc["key"][1:])
	if owner == "E1":
		m = dict(doc="imran", ver="neha", analyst="meera", cm="rajesh", lp="vikram" if n % 2 == 0 else "pooja", legal="prakash", acct="farhan")
	elif owner == "E2":
		m = dict(doc="mangesh", ver="mangesh", analyst="aarti", cm="aarti", lp="mangesh", legal="mangesh", acct="nitin")
	else:
		fo = {"F5": "prashant", "F6": "vaishali", "F7": "sagar", "F8": "hiral"}[owner]
		m = {k: fo for k in ("doc", "ver", "analyst", "cm", "lp", "legal", "acct")}
	return {k: org.email_of(v) for k, v in m.items()}


def T(sc, off):
	"""Date string `off` days after the application was created (never in the future)."""
	return ago(max(sc["age"] - off, 1))


def TD(sc, off, hour=11, minute=0):
	return ago_dt(max(sc["age"] - off, 1), hour, minute)


def address(seed, city):
	n = core._h("addr" + seed)
	return f"{'ABCD'[n % 4]}-{100 + n % 9 * 100 + n % 17 + 1}, {SOCIETIES[n % len(SOCIETIES)]}, {city}"


def party_row(role, p, seed, city, state, pin, cust=None, mob=None, email=None, pan_=None):
	first, last = p["n"].split(" ", 1)
	return {"party_role": role, "full_name": p["n"], "relationship": p.get("rel"), "customer": cust, "mobile_no": mob or mobile("p:" + seed),
			"email_id": email or f"{first}.{last}@inbox.example.in".lower().replace(" ", ""), "date_of_birth": p["dob"],
			"pan_number": pan_ or pan(first, last, seed), "aadhaar_last4": digits("aad" + seed, 4), "employment_type": p["et"],
			"employer_name": p["emp"], "employment_years": p["yrs"], "monthly_income": p["inc"], "existing_monthly_emi": p.get("emi", 0),
			"residential_address": address(seed, city), "city": city, "state": state, "pincode": pin}


def liabilities(sc):
	emi, key = sc["emi"], sc["key"]
	rows = []
	if emi:
		e1 = int(round(emi * 0.6 / 100.0)) * 100
		e2 = emi - e1
		lenders = [("HDFC Bank", "Auto Loan"), ("Bajaj Finance Ltd", "Personal Loan"), ("ICICI Bank", "Two-wheeler Loan"), ("Axis Bank", "Consumer Durable Loan")]
		a, b = lenders[core._h(key) % 4], lenders[(core._h(key) + 1) % 4]
		rows.append({"lender_name": a[0], "loan_type": a[1], "sanctioned_amount": e1 * 48, "outstanding_amount": e1 * 27, "monthly_emi": e1,
					 "account_status": "Overdue" if sc["stage"] == "int_rejected" else "Active"})
		if e2:
			rows.append({"lender_name": b[0], "loan_type": b[1], "sanctioned_amount": e2 * 36, "outstanding_amount": e2 * 19, "monthly_emi": e2, "account_status": "Active"})
	rows.append({"lender_name": "SBI Card", "loan_type": "Credit Card", "sanctioned_amount": 150000, "outstanding_amount": 21000 + core._h(key) % 30000,
				 "monthly_emi": 0, "account_status": "Active"})
	rows.append({"lender_name": "Kotak Mahindra Prime", "loan_type": "Auto Loan", "sanctioned_amount": 480000, "outstanding_amount": 0, "monthly_emi": 0, "account_status": "Closed"})
	return rows


# ------------------------------------------------------------------ documents
def loan_docs(app):
	return frappe.get_all("DSA Loan Document", filters={"application": app}, order_by="creation asc",
						  fields=["name", "document_type", "party_role", "party_name", "is_mandatory", "status", "file"])


def upload_loan_doc(d, app, act):
	doc = frappe.get_doc("DSA Loan Document", d.name)
	if doc.file:
		return
	url = core.private_file(f"{app}-{d.document_type}-{d.party_role}.pdf", d.document_type,
							[f"Party: {d.party_name} ({d.party_role})", f"Application: {app}", f"Document: {d.document_type}",
							 "Scanned copy retained under the DSA KYC and record-keeping policy."])
	doc.file = url
	doc.save(ignore_permissions=True)
	core.fix_attachment("DSA Loan Document", d.name, "file")
	setv("DSA Loan Document", d.name, {"uploaded_by": act["doc"], "owner": act["doc"]})


def verify(app, act, loan_document=None, submission_document=None, doc_type=None, result="Verified", remarks=None):
	method, text = VER.get(doc_type, ("Manual Review", "Document reviewed and found in order."))
	key = {"application": app, "result": result}
	key["loan_document"] = loan_document if loan_document else ("is", "not set")
	key["submission_document"] = submission_document if submission_document else ("is", "not set")
	v = make("DSA Document Verification", {"application": app, "loan_document": loan_document, "submission_document": submission_document,
										   "verification_method": method, "result": result,
										   "remarks": remarks or (text if result == "Verified" else "Document not acceptable; please resubmit.")},
			 key=key)
	setv("DSA Document Verification", v, {"verified_by": act["ver"], "owner": act["ver"]})
	if loan_document and result == "Verified":
		setv("DSA Loan Document", loan_document, {"verified_by": act["ver"]})
	return v


def docs_partial(app, act):
	docs = loan_docs(app)
	mand = [d for d in docs if d.is_mandatory]
	for d in mand[: max(2, len(mand) // 2)]:
		upload_loan_doc(d, app, act)
	first = mand[0]
	verify(app, act, loan_document=first.name, doc_type=first.document_type, result="Rejected",
		   remarks="Scan is blurred and the number is not readable. Please upload a clear, full-page copy.")
	if len(mand) > 2:
		verify(app, act, loan_document=mand[1].name, doc_type=mand[1].document_type)


def docs_uploaded(app, act, frac):
	docs = loan_docs(app)
	mand = [d for d in docs if d.is_mandatory]
	for d in mand:
		upload_loan_doc(d, app, act)
	for d in mand[: int(len(mand) * frac)]:
		verify(app, act, loan_document=d.name, doc_type=d.document_type)


def docs_verified(app, act):
	docs = loan_docs(app)
	mand = [d for d in docs if d.is_mandatory]
	opt = [d for d in docs if not d.is_mandatory]
	for d in mand:
		upload_loan_doc(d, app, act)
	for d in mand:
		verify(app, act, loan_document=d.name, doc_type=d.document_type)
	for d in opt[::2]:  # optional documents: some supplied and verified, the rest stay pending
		upload_loan_doc(d, app, act)
		verify(app, act, loan_document=d.name, doc_type=d.document_type)


# ------------------------------------------------------------------ credit
def bureau(sc, app, act, with_report):
	b = BUREAUS[int(sc["key"][1:]) % 4]
	key = {"application": app, "party_role": "Applicant", "applicant_name": sc["n"], "bureau": b}
	req = frappe.db.get_value("DSA Credit Bureau Request", key, "name")
	if not req:
		consent = core.private_file(f"{app}-bureau-consent.pdf", "Credit information consent",
									[f"Applicant: {sc['n']}", f"Bureau: {b}", "Consent recorded by OTP on the registered mobile number."])
		req = make("DSA Credit Bureau Request", {"application": app, "party_role": "Applicant", "applicant_name": sc["n"],
												  "applicant_pan": sc["_pan"], "bureau": b, "consent_obtained": 1, "consent_mode": "OTP",
												  "consent_date": TD(sc, 11, 12, 15), "consent_document": consent}, key=key)
		core.fix_attachment("DSA Credit Bureau Request", req, "consent_document")
	else:
		REPORT.skip("DSA Credit Bureau Request")
		if not frappe.db.get_value("DSA Credit Bureau Request", req, "consent_document"):
			consent = core.private_file(f"{app}-bureau-consent.pdf", "Credit information consent",
										[f"Applicant: {sc['n']}", f"Bureau: {b}", "Consent recorded by OTP on the registered mobile number."])
			setv("DSA Credit Bureau Request", req, {"consent_document": consent})
			core.fix_attachment("DSA Credit Bureau Request", req, "consent_document")
	request = frappe.get_doc("DSA Credit Bureau Request", req)
	if request.status in ("Draft", "Failed"):
		request.submit_request()
	setv("DSA Credit Bureau Request", req, {"requested_by": act["analyst"], "requested_on": TD(sc, 12, 10, 40), "owner": act["analyst"]})
	if not with_report:
		return req, None
	rep = frappe.db.get_value("DSA Credit Bureau Report", {"request": req}, "name")
	if rep:
		REPORT.skip("DSA Credit Bureau Report")
		setv("DSA Credit Bureau Report", rep, {"owner": act["analyst"]})
		return req, rep
	f = core.private_file(f"{app}-{b}-report.pdf", f"{b} credit information report",
						  [f"Applicant: {sc['n']}", f"Score: {sc['score']}", "Report retrieved and entered by the credit analyst."])
	rep = make("DSA Credit Bureau Report", {
		"request": req, "report_date": T(sc, 13), "credit_score": sc["score"], "score_version": SCORE_VERSION[b], "source": "Manual Entry",
		"enquiries_last_6_months": 1 + core._h(sc["key"]) % 4, "written_off_accounts": 0, "liabilities": liabilities(sc), "report_file": f,
		"summary": ("Repayment history clean across all active accounts." if sc["score"] >= 700 else
					"Delinquency on an active unsecured loan and multiple recent enquiries; score below policy minimum.")}, key={"request": req})
	core.fix_attachment("DSA Credit Bureau Report", rep, "report_file")
	setv("DSA Credit Bureau Report", rep, {"owner": act["analyst"]})
	return req, rep


def risk(sc, app, act, rep, decision, submit):
	co = sc["co"]
	se = sc["et"] != "Salaried"
	inc = int(round((sc["inc"] + (co["inc"] if co else 0)) * (0.95 if se else 1.0) / 100.0)) * 100
	reasons = {"Approved": "Profile meets policy: FOIR and LTV within limits, clean repayment track, income and employment verified.",
			   "Rejected": "Credit score below the policy minimum with repeated cheque/ECS bounces; FOIR far beyond the permitted limit.",
			   "Refer Back": "FOIR is above the policy limit on verified income. Need the co-applicant's income proof and a revised loan structure."}
	ra = make("DSA Risk Assessment", {
		"application": app, "credit_report": rep, "verified_monthly_income": inc, "income_verified": 1, "employment_verified": 1,
		"avg_bank_balance": int(round(inc * 1.8 / 1000.0)) * 1000, "cheque_bounces_6m": sc["bnc"],
		"banking_analysis_notes": ("Salary credits on the 1st-3rd of every month; average closing balance healthy; no inward cheque returns." if not se else
								   "Turnover consistent with ITR; GST-linked credits regular; limited cash deposits."),
		"assumed_interest_rate": sc["rate"], "internal_decision": decision, "decision_reason": reasons[decision],
		"conditions": "Lender technical valuation and legal scrutiny to be clear before sanction." if decision == "Approved" else None},
		key={"application": app})
	setv("DSA Risk Assessment", ra, {"assessed_by": act["analyst"], "owner": act["analyst"]})
	assessment = frappe.get_doc("DSA Risk Assessment", ra)
	if submit and assessment.docstatus == 0:
		assessment.submit()
		setv("DSA Loan Application", app, {"internal_approver": act["cm"], "internal_approval_date": TD(sc, 16, 17, 5)})
		setv("DSA Risk Assessment", ra, {"owner": act["cm"], "assessed_by": act["cm"]})
	return ra


# ------------------------------------------------------------------ lender stage
def prepare_lender_docs(link, app, act):
	for sd in frappe.get_all("DSA Lender Submission Document", filters={"bank_link": link, "is_mandatory": 1}, order_by="creation asc",
							 fields=["name", "status", "file", "document_type", "party_role", "party_name"]):
		if sd.status in ("Verified", "Waived"):
			continue
		if not sd.file:
			d = frappe.get_doc("DSA Lender Submission Document", sd.name)
			d.file = core.private_file(f"{link}-{sd.document_type}-{sd.party_role}.pdf", sd.document_type,
									   [f"Party: {sd.party_name}", f"Lender submission: {link}", f"Document: {sd.document_type}"])
			d.save(ignore_permissions=True)
			core.fix_attachment("DSA Lender Submission Document", sd.name, "file")
		setv("DSA Lender Submission Document", sd.name, {"uploaded_by": act["doc"]})
		verify(app, act, submission_document=sd.name, doc_type=sd.document_type)
		setv("DSA Lender Submission Document", sd.name, {"verified_by": act["ver"]})


def raise_query(sc, link, act, text, resolve=None):
	raised = T(sc, 24)
	row = frappe.db.get_value("DSA Lender Query", {"parent": link, "query": text}, "name")
	if not row:
		frappe.get_doc("DSA Application Bank Link", link).raise_query(text, 3)
		row = frappe.db.get_value("DSA Lender Query", {"parent": link, "query": text}, "name")
		setv("DSA Lender Query", row, {"raised_on": raised, "due_date": add_days(raised, 3)})
	else:
		REPORT.skip("DSA Lender Query")
	if resolve and frappe.db.get_value("DSA Lender Query", row, "status") == "Open":
		frappe.get_doc("DSA Application Bank Link", link).respond_query(row, resolve)
		setv("DSA Lender Query", row, {"responded_on": add_days(raised, 2), "responded_by": act["lp"]})


def sanction(sc, link, lender, llp, amount, act):
	existing = frappe.db.get_value("DSA Loan Sanction", {"bank_link": link}, "name")
	if existing:
		REPORT.skip("DSA Loan Sanction")
		doc = frappe.get_doc("DSA Loan Sanction", existing)
		if doc.docstatus == 0:
			doc.submit()
		return existing, doc.sanctioned_amount, doc.interest_rate

	n = int(sc["key"][1:])
	rmin, pf = frappe.db.get_value("DSA Lender Loan Product", llp, ["interest_rate_min", "processing_fee_percent"])
	s = sc["score"]
	rate = round(rmin + (0.0 if s >= 780 else 0.10 if s >= 760 else 0.25 if s >= 740 else 0.50) + (0.15 if sc["et"] != "Salaried" else 0), 2)
	amt = amount if n % 2 else int(round(amount * 0.96 / 10000.0)) * 10000
	sdate = T(sc, 34)
	valid = add_days(sdate, 180)
	if getdate(valid) < getdate(add_days(nowdate(), 7)):
		valid = add_days(nowdate(), 30)
	abbr = LENDER_ABBR[lender].upper()
	ref = f"{abbr}/HL/S/{getdate(sdate).year}/{digits(sc['key'] + lender, 7)}"
	letter = core.private_file(f"{ref}-sanction-letter.pdf", f"Sanction letter - {lender}",
							   [f"Reference: {ref}", f"Borrower: {sc['n']}", f"Sanctioned amount: Rs. {amt:,}", f"Rate: {rate}% floating",
								f"Tenure: {sc['ten']} months", "Subject to the conditions stated in the sanction letter."])
	san = frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": link, "sanction_reference": ref, "sanction_date": sdate, "valid_till": valid,
						  "sanctioned_amount": amt, "interest_rate": rate, "interest_type": "Floating", "tenure_months": sc["ten"],
						  "processing_fee": int(round(amt * pf / 100.0)),
						  "other_charges": [{"charge_name": "Legal & technical valuation fee", "amount": 7500 + (core._h(ref) % 5) * 1000, "remarks": "Collected at login"},
											{"charge_name": "Stamp duty on loan agreement", "amount": 1000}],
						  "sanction_letter": letter,
						  "special_conditions": "1) Disbursement subject to clear and marketable title per lender's legal opinion. "
												"2) Borrower to maintain the repayment account with the lender. "
												"3) Property insurance in the lender's favour before first disbursement."}).insert(ignore_permissions=True)
	REPORT.made("DSA Loan Sanction")
	san.submit()
	core.fix_attachment("DSA Loan Sanction", san.name, "sanction_letter")
	core.backdate("DSA Loan Sanction", san.name, core.ago_dt(max(sc["age"] - 34, 1), 15, 20))
	setv("DSA Loan Sanction", san.name, {"owner": act["lp"]})
	return san.name, amt, rate


def agreement(sc, san, lender, act, execute):
	adate = T(sc, 40)
	existing = frappe.db.get_value("DSA Loan Agreement", {"sanction": san}, "name")
	if existing:
		REPORT.skip("DSA Loan Agreement")
		agr = frappe.get_doc("DSA Loan Agreement", existing)
	else:
		abbr = LENDER_ABBR[lender].upper()
		main = core.private_file(f"{san}-loan-agreement.pdf", "Loan agreement", [f"Sanction: {san}", f"Borrower: {sc['n']}", "Executed loan agreement."])
		sec = core.private_file(f"{san}-security-documents.pdf", "Security documents", [f"Sanction: {san}", "Mortgage deed and related security documents."])
		agr = frappe.get_doc({"doctype": "DSA Loan Agreement", "sanction": san, "agreement_number": f"{abbr}/LA/{getdate(adate).year}/{digits(san, 5)}",
							  "agreement_date": adate, "agreement_file": main,
							  "documents": [{"document_name": "Loan agreement", "file": main, "executed_on": adate},
											{"document_name": "Security / mortgage documents", "file": sec, "executed_on": adate}]}).insert(ignore_permissions=True)
		REPORT.made("DSA Loan Agreement")
		core.fix_attachment("DSA Loan Agreement", agr.name, "agreement_file")
		core.backdate("DSA Loan Agreement", agr.name, core.ago_dt(max(sc["age"] - 40, 1), 12, 30))
		agr.reload()
	if execute and agr.status == "Draft":
		agr.mark_executed()
		agr.reload()
	if execute and agr.status == "Executed":
		agr.verify()
		agr.reload()
	if execute:
		setv("DSA Loan Agreement", agr.name, {"executed_on": adate, "verified_by": act["legal"], "verified_on": TD(sc, 42, 16, 0), "owner": act["legal"]})
	return agr.name


def disburse(sc, san, san_amt, lender, fracs, final, act):
	abbr = LENDER_ABBR[lender].upper()[:4]
	given, out = 0, []
	for i, f in enumerate(fracs):
		amt = (san_amt - given) if (final and i == len(fracs) - 1) else int(round(san_amt * f / 1000.0)) * 1000
		given += amt
		off = 46 + 28 * i
		ddate = T(sc, off)
		utr = f"{abbr}{'R' if amt >= 200000 else 'N'}{getdate(ddate).strftime('%y%m%d')}{digits(san + str(i), 8)}"
		existing = frappe.db.get_value("DSA Loan Disbursement", {"sanction": san, "utr_number": utr}, "name")
		if existing:
			REPORT.skip("DSA Loan Disbursement")
			d = frappe.get_doc("DSA Loan Disbursement", existing)
		else:
			d = frappe.get_doc({"doctype": "DSA Loan Disbursement", "sanction": san, "amount": amt, "request_date": add_days(ddate, -2),
								"disbursement_date": ddate, "utr_number": utr, "payment_mode": "RTGS" if (core._h(utr) % 5) else "Direct to Builder",
								"beneficiary": ("Borrower's loan account (stage-wise)" if sc["product"] == P_CONS else
												"Seller of the property" if sc["product"] == P_RESALE else
												"Borrower's own account" if sc["product"] in ("Home Top-up Loan",) else
												BUILDERS[core._h(sc["key"]) % len(BUILDERS)]),
								"remarks": f"Tranche {i + 1} released against {'stage inspection report' if sc['product'] == P_CONS else 'verified agreement and property papers'}."}
							   ).insert(ignore_permissions=True)
			REPORT.made("DSA Loan Disbursement")
			d.submit()
		# create the commission now instead of waiting for the background worker (the job is idempotent per disbursement)
		had_commission = frappe.db.exists("DSA Commission", {"disbursement": d.name})
		com = commission.create_commission_for_disbursement(d.name)
		if not com:
			REPORT.note(f"{sc['key']}: no commission created for {d.name} (see DSA Automation Log).")
		elif not had_commission:
			REPORT.made("DSA Commission")
			core.setv("DSA Commission", com, {"calculation_date": ddate})
			core.setv("DSA Commission Ledger", {"commission": com}, {"posting_date": ddate})
			core.backdate("DSA Commission", com, core.ago_dt(max(sc["age"] - off, 1), 16, 30))
			core.backdate("DSA Commission Ledger", {"commission": com}, core.ago_dt(max(sc["age"] - off, 1), 16, 30))
		core.backdate("DSA Loan Disbursement", d.name, core.ago_dt(max(sc["age"] - off, 1), 16, 0))
		setv("DSA Loan Disbursement", d.name, {"owner": act["lp"]})
		if i < len(fracs) - 1 or len(fracs) == 1:  # the most recent tranche of a running loan stays unreconciled
			if not d.reconciled:
				d.reconcile(f"BANKREC/{utr}", add_days(ddate, 2))
			setv("DSA Loan Disbursement", d.name, {"reconciled_by": act["acct"]})
		out.append(d.name)
	return out


def lender_flow(sc, app, act):
	for spec in sc["links"]:
		l, p, to = spec["l"], spec["p"], spec["to"]
		llp = masters.llp_name(l, p, spec["s"])
		amt = spec.get("amt", sc["amt"])
		branch = next((b[0] for b in LENDERS[l][4] if b[2] == sc["prop"][1]), None)
		link = make("DSA Application Bank Link", {"application": app, "lender": l, "lender_loan_product": llp,
												   "requested_amount": amt, "lender_branch": branch,
												   "agreement_status": "Not Started", "disbursement_status": "Not Started"},
					key={"application": app, "lender_loan_product": llp})
		setv("DSA Application Bank Link", link, {"owner": act["lp"]})
		if to == "draft":
			continue
		prepare_lender_docs(link, app, act)
		link_doc = frappe.get_doc("DSA Application Bank Link", link)
		if link_doc.status == "Draft":
			ref = f"{LENDER_ABBR[l].upper()}/{core.digits(sc['key'] + l, 2)}/{getdate(T(sc, 20)).year % 100}/{digits(sc['key'] + l + 'r', 6)}"
			link_doc.submit_to_lender(ref)
			setv("DSA Application Bank Link", link, {"submission_date": T(sc, 20), "submitted_by": act["lp"]})
		lk = lambda: frappe.get_doc("DSA Application Bank Link", link)
		if to == "submitted":
			continue
		if to == "query":
			if lk().status not in ("Query Raised", "Rejected", "Withdrawn"):
				raise_query(sc, link, act, "Please share Form 26AS and highlight salary credits for the last 3 months; employer name on the bank statement differs from the salary slip.")
		elif to == "review":
			if lk().status != "Under Review":
				lk().mark_under_review()
		elif to == "rejected":
			if lk().status != "Rejected":
				lk().record_rejection(spec["reason"])
		elif to == "withdrawn":
			if lk().status != "Withdrawn":
				lk().withdraw(spec["reason"])
		else:  # sanctioned / agreement / ready / partial / disbursed
			if sc.get("query_demo") or sc["key"] in RESOLVED_QUERY:
				raise_query(sc, link, act, "Kindly clarify the source of the earnest-money payment to the builder and share the receipt.",
							"Earnest money was paid from the applicant's savings account; receipt and 3-month statement attached.")
			elif lk().status in ("Submitted", "Query Raised"):
				lk().mark_under_review()
			san, san_amt, rate = sanction(sc, link, l, llp, amt, act)
			if to == "sanctioned":
				continue
			agreement(sc, san, l, act, execute=to != "agreement")
			if to in ("agreement", "ready"):
				continue
			fr = spec["tr"]
			disburse(sc, san, san_amt, l, fr, final=(to == "disbursed"), act=act)


# ------------------------------------------------------------------ one scenario
def build(sc):
	key, u = sc["key"], sc["unit"]
	act = acts(sc)
	own, op, fr = crm._ownership(u)  # entity document names
	own_key, op_key = org.UNITS[u][4], org.UNITS[u][5]
	by_user, by_emp = org.email_of(sc["by"]), org.emp_of(sc["by"])
	first, last = sc["n"].split(" ", 1)
	mob = sc.get("mobile") or mobile("cust:" + key)
	email = sc.get("email") or f"{first}.{last}".lower().replace(" ", "") + "@inbox.example.in"
	sc["_pan"] = pn = None if sc.get("demo") else pan(first, last, key)
	agent = org.agent(sc["agent"]) if sc.get("agent") else None
	dup = customers.find_duplicates(mob, pn, email)
	lead = crm.create_lead(first, last, email, mob, u, sc["by"], sc["src"],
						   "Qualified" if sc["deal"] else "Contacted", sc["emp"], agent, sc["age"])
	if not lead:
		frappe.throw(f"CRM Lead creation failed for scenario {key}.")
	deal = crm.create_deal(lead, u, sc["by"], sc["src"], sc["deal"], sc["emp"], agent, sc["age"]) if sc["deal"] else None
	if sc["deal"] and not deal:
		frappe.throw(f"CRM Deal creation failed for scenario {key}.")
	f = crm.dsa_fields(u, sc["by"], agent)
	origin = {k: v for k, v in f.items() if k.startswith(("dsa_origin", "dsa_lead")) and v}
	cust = customers.get_or_create_customer(sc["n"], mob, email, pn, {"relationship_owner": op}, origin)
	if dup:
		REPORT.skip("Customer")
	else:
		REPORT.made("Customer")
	app = frappe.db.get_value("DSA Loan Application", {"customer": cust, "loan_product": sc["product"]}, "name")
	if app:
		REPORT.skip("DSA Loan Application")
		app_fields = {
			"crm_lead": lead, "crm_deal": deal, "lead_source": sc["src"] if frappe.db.exists("CRM Lead Source", sc["src"]) else None,
			"assigned_unit": org.unit(u), "business_owner": own, "operating_entity": op,
			"customer_relationship_owner": op, "dsa_origin_unit": org.unit(u), "dsa_origin_business_owner": own,
			"dsa_origin_operating_entity": op, "dsa_lead_generating_entity": op, "dsa_lead_generating_employee": by_emp,
			"dsa_origin_franchise": f.get("dsa_origin_franchise"), "dsa_origin_agent": agent, "dsa_agent": agent,
			"commission_arrangement": org.UNITS[u][6],
			"financial_responsibility": "DSA" if own_key == op_key and own_key in ("E1", "E2") else
										("Shared" if own_key in ("E1", "E2") else "Franchise"),
		}
		missing = {field: value for field, value in app_fields.items()
				   if value and not frappe.db.get_value("DSA Loan Application", app, field)}
		if missing:
			setv("DSA Loan Application", app, missing)
	else:
		res_city, res_state, res_pin = sc["res"]
		parties = {"applicants": [party_row("Applicant", sc, key, res_city, res_state, res_pin, cust, mob, email, pn)], "co_applicants": [], "guarantors": []}
		if sc.get("demo"):
			parties["applicants"][0].update(pan_number=None, aadhaar_last4=None)
		if sc["co"]:
			parties["co_applicants"].append(party_row("Co-Applicant", sc["co"], key + "co", res_city, res_state, res_pin))
			if sc.get("demo"):
				parties["co_applicants"][0].update(email_id="joint-"+email, mobile_no="000126"+mob[-4:],
												 pan_number=None, aadhaar_last4=None)
		pv, pcity, pstate, ppin = sc["prop"]
		fin_resp = "DSA" if own_key == op_key and own_key in ("E1", "E2") else ("Shared" if own_key in ("E1", "E2") else "Franchise")
		app_doc = frappe.get_doc({
			"doctype": "DSA Loan Application", "customer": cust, "loan_product": sc["product"], "requested_amount": sc["amt"], "tenure_months": sc["ten"],
			"crm_lead": lead, "crm_deal": deal, "lead_source": sc["src"] if frappe.db.exists("CRM Lead Source", sc["src"]) else None, "purpose": sc["purpose"],
			"property_value": pv, "property_city": pcity, "property_state": pstate, "property_pincode": ppin, **parties,
			"assigned_unit": org.unit(u), "assigned_employee": by_emp, "business_owner": own, "operating_entity": op,
			"customer_relationship_owner": op, "dsa_origin_unit": org.unit(u), "dsa_origin_business_owner": own,
			"dsa_origin_operating_entity": op, "dsa_lead_generating_entity": op, "dsa_lead_generating_employee": by_emp,
			"dsa_origin_franchise": f.get("dsa_origin_franchise"), "dsa_origin_agent": agent, "dsa_agent": agent,
			"commission_arrangement": org.UNITS[u][6], "financial_responsibility": fin_resp}).insert(ignore_permissions=True)
		app = app_doc.name
		REPORT.made("DSA Loan Application")
	stage = sc["stage"]
	if stage != "draft":
		checklist.generate_checklist(app)
		if frappe.db.get_value("DSA Loan Application", app, "status") == "Draft":
			workflow.transition(app, "Document Collection", "Processing started by the sales team", system=True)
		if stage in ("collecting", "cancelled"):
			docs_partial(app, act)
		elif stage in ("verifying", "on_hold"):
			docs_uploaded(app, act, 0.6)
		else:
			docs_verified(app, act)
	if stage == "on_hold":
		if frappe.db.get_value("DSA Loan Application", app, "status") != "On Hold":
			workflow.transition(app, "On Hold", "Customer asked to pause until the builder clears the title and RERA query.", system=True)
	elif stage == "cancelled":
		if frappe.db.get_value("DSA Loan Application", app, "status") != "Cancelled":
			workflow.transition(app, "Cancelled", "Customer decided not to proceed; booking cancelled with the builder.", system=True)
	elif stage in ("bureau_pending",):
		bureau(sc, app, act, with_report=False)
	elif stage in ("risk", "int_rejected", "referred_back", "approved", "lender"):
		_, rep = bureau(sc, app, act, with_report=True)
		if stage == "risk":
			risk(sc, app, act, rep, "Approved", submit=False)
		elif stage == "int_rejected":
			risk(sc, app, act, rep, "Rejected", submit=True)
		elif stage == "referred_back":
			risk(sc, app, act, rep, "Refer Back", submit=True)
			make("DSA Loan Document", {"application": app, "party_role": "Applicant", "party_name": sc["n"],
									   "document_type": "Income Tax Returns", "is_mandatory": 1},
				 key={"application": app, "party_role": "Applicant", "party_name": sc["n"], "document_type": "Income Tax Returns"})
		else:
			risk(sc, app, act, rep, "Approved", submit=True)
			lender_flow(sc, app, act)
	finish(sc, app, act, by_user, lead, deal)


def finish(sc, app, act, by_user, lead, deal):
	"""Back-date the records so dashboards show a believable history, and attribute work to the right people."""
	created = ago_dt(sc["age"], 10, 15)
	idle = IDLE.get(sc["key"], 2 + core._h(sc["key"]) % 10)
	modified = max(created + timedelta(days=1), core.clamp_dt(ago_dt(idle, 14, 20)))
	for dt, off in CHILD_OFFSETS:
		core.backdate(dt, {"application": app}, created + timedelta(days=off, hours=1))
	core.backdate("DSA Document Verification", {"application": app, "submission_document": ("is", "not set")}, created + timedelta(days=5))
	core.backdate("DSA Document Verification", {"application": app, "submission_document": ("is", "set")}, created + timedelta(days=19))
	setv("DSA Credit Bureau Report", {"application": app}, {"owner": act["analyst"]})
	rows = frappe.get_all("DSA Application Status Log", filters={"parent": app}, fields=["name"], order_by="idx asc")
	span = (modified - created).total_seconds()
	for i, r in enumerate(rows):
		setv("DSA Application Status Log", r.name, {"changed_on": created + timedelta(seconds=span * (i + 0.5) / max(len(rows), 1)),
												   **({"changed_by": by_user} if i == 0 else {})})
	setv("DSA Loan Application", app, {"creation": created, "modified": modified, "owner": by_user})


def seed_pipeline(only=None):
	for sc in SCENARIOS:
		if only and sc["key"] not in only:
			continue
		with guarded(f"scenario {sc['key']} {sc['n']} ({sc['stage']})"):
			build(sc)
		frappe.db.commit()
