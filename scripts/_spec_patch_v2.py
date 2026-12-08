import re
"""One-off: applies the v2 data-model corrections to scripts/generate_doctypes.py (kept for audit)."""
p = "scripts/generate_doctypes.py"
s = open(p).read()

def tab(x):
	out = []
	for l in x.split("\n"):
		m = re.match(r"^((?: {4})+)", l)
		out.append("\t" * (len(m.group(1)) // 4) + l[len(m.group(1)):] if m else l)
	return "\n".join(out)


def rep(a, b, cnt=1):
	global s
	a, b = tab(a), tab(b)
	assert a in s, a[:70]
	s = s.replace(a, b, cnt)

# (a) required-document rule: activity + effective dating
rep('''    F("is_mandatory", "Mandatory", "Check", None, "l d:1"),
	F("remarks", "Remarks", "Data"),
], [], child=True)

DT("DSA Loan Product Eligibility"''', '''    F("is_mandatory", "Mandatory", "Check", None, "l d:1"),
	F("is_active", "Active", "Check", None, "l d:1"),
	F("effective_from", "Effective From", "Date"),
	F("effective_to", "Effective To", "Date"),
	F("remarks", "Remarks", "Data"),
], [], child=True)

DT("DSA Loan Product Eligibility"''')

# (b/c) lender branches
rep('''DT("DSA Lender", [''', '''DT("DSA Lender Branch", [
	F("branch_name", "Branch Name", "Data", None, "rl"),
	F("branch_code", "Branch Code", "Data", None, "l"),
	F("city", "City", "Data", None, "l"),
	F("state", "State", "Data", None, "l"),
	F("is_active", "Active", "Check", None, "l d:1"),
], [], child=True)

DT("DSA Lender", [''')
rep('''    F("contacts", "Lender Contacts", "Table", "DSA Lender Contact"),''', '''    F("contacts", "Lender Contacts", "Table", "DSA Lender Contact"),
	F("branches", "Lender Branches", "Table", "DSA Lender Branch"),''')

# (d) bank link: scheme, branch, requested amount, external number, pending lender documents
rep('''    F("lender_loan_product", "Lender Loan Product", "Link", "DSA Lender Loan Product", "ri"),
	F("status", "Status", "Select", STATUS_LINK''', '''    F("lender_loan_product", "Lender Loan Product", "Link", "DSA Lender Loan Product", "ri"),
	F("scheme_name", "Scheme", "Data", None, "lo", fetch="lender_loan_product.scheme_name"),
	F("lender_branch", "Lender Branch", "Data"),
	F("requested_amount", "Requested Amount (this lender)", "Currency", None, "rl"),
	F("pending_lender_documents", "Pending Mandatory Lender Documents", "Int", None, "on"),
	F("status", "Status", "Select", STATUS_LINK''')
rep('F("lender_reference", "Lender Reference No", "Data", None, "l"),', 'F("lender_reference", "External Lender Application No", "Data", None, "l"),')

# (e) application: remove single accepted link, add derived summary
rep('''    F("accepted_bank_link", "Accepted Lender Submission", "Link", "DSA Application Bank Link", "on"),
	F("sanctioned_amount", "Sanctioned Amount", "Currency", None, "on"),
	F("disbursed_amount", "Disbursed Amount", "Currency", None, "on"),''', '''    F("lender_submission_count", "Lender Submissions", "Int", None, "on"),
	F("lender_summary", "Lender Outcomes (derived)", "Small Text", None, "on"),
	F("sanctioned_amount", "Accepted Sanctioned Amount (all lenders)", "Currency", None, "on"),
	F("disbursed_amount", "Disbursed Amount (all lenders)", "Currency", None, "on"),''')

# (g) verification: per-lender target
rep('''    F("loan_document", "Loan Document", "Link", "DSA Loan Document", "rli"),
	F("document_type", "Document Type", "Data", None, "lo", fetch="loan_document.document_type"),''', '''    F("loan_document", "Application-level Document", "Link", "DSA Loan Document", "i"),
	F("bank_link", "Lender Submission", "Link", "DSA Application Bank Link", "i"),
	F("submission_document", "Lender-specific Requirement", "Link", "DSA Lender Submission Document", "i"),
	F("document_type", "Document Type", "Link", "DSA Document Type", "lo"),''')

# (h) sensitive risk fields
rep('F("verified_monthly_income", "Verified Monthly Income", "Currency", None, "r"),', 'F("verified_monthly_income", "Verified Monthly Income", "Currency", None, "r1"),')
rep('F("avg_bank_balance", "Average Bank Balance (6M)", "Currency"),', 'F("avg_bank_balance", "Average Bank Balance (6M)", "Currency", None, "1"),')
rep('F("cheque_bounces_6m", "Cheque / ECS Bounces (6M)", "Int"),', 'F("cheque_bounces_6m", "Cheque / ECS Bounces (6M)", "Int", None, "1"),')
rep('F("banking_analysis_notes", "Banking Analysis Notes", "Small Text"),', 'F("banking_analysis_notes", "Banking Analysis Notes", "Small Text", None, "1"),')
rep('F("existing_obligations", "Existing Monthly Obligations", "Currency", None, "o"),', 'F("existing_obligations", "Existing Monthly Obligations", "Currency", None, "o1"),')

# (i) unique tranche
rep('''    F("tranche_no", "Tranche No", "Int", None, "lon"),''', '''    F("tranche_no", "Tranche No", "Int", None, "lon"),
	F("tranche_key", "Tranche Key", "Data", None, "hun"),''')

# (k) rule slabs
rep('''DT("DSA Commission Rule", [''', '''DT("DSA Commission Rule Slab", [
	F("min_amount", "Disbursement From", "Currency", None, "rl"),
	F("max_amount", "Disbursement Up To (blank = no limit)", "Currency", None, "l"),
	F("calculation_type", "Calculation Type", "Select", ["Percentage", "Fixed"], "rl d:Percentage"),
	F("value", "Percentage / Amount", "Float", None, "rl"),
], [], child=True)

DT("DSA Commission Rule", [''')
rep('''    F("min_commission", "Minimum Commission", "Currency"),
	F("max_commission", "Maximum Commission", "Currency"),
	SEC("sec_ben"''', '''    F("min_commission", "Minimum Commission", "Currency"),
	F("max_commission", "Maximum Commission", "Currency"),
	SEC("sec_slab", "Slabs (optional; when present the matching slab replaces the rate above)"),
	F("slabs", "Slabs", "Table", "DSA Commission Rule Slab"),
	SEC("sec_ben"''')
# GST/TDS rate fields on rule: tds percent stays (lender TDS is a lender-side deduction)

# commission share statuses
rep('F("status", "Status", "Select", ["Accrued", "Partially Paid", "Paid", "Cancelled"], "lo d:Accrued"),\n    F("purchase_invoice"',
	'F("status", "Status", "Select", ["Accrued", "In Settlement", "Partially Paid", "Paid", "Cancelled"], "lo d:Accrued"),\n    F("settlement_reference", "Settlement", "Data", None, "o"),\n    F("purchase_invoice"')

# (j) commission snapshots + batch link
rep('''    F("rule_value", "Rule Value", "Float", None, "o"),
	F("disbursed_amount", "Disbursed Amount", "Currency", None, "o"),
	F("gross_commission", "Gross Commission", "Currency", None, "lo"),
	F("gst_amount", "GST", "Currency", None, "o"),''', '''    F("rule_value", "Rule Value", "Float", None, "o"),
	F("commission_basis", "Commission Basis", "Data", None, "o"),
	F("slab_snapshot", "Selected Slab (snapshot)", "Data", None, "o"),
	F("rule_snapshot", "Rule Snapshot (immutable JSON)", "Code", "JSON", "o"),
	F("calculation_date", "Calculation Date", "Date", None, "o"),
	F("disbursed_amount", "Disbursed Amount", "Currency", None, "o"),
	F("gross_commission", "Gross Commission", "Currency", None, "lo"),
	F("gst_applicable", "GST Applicable", "Check", None, "o"),
	F("gst_rate", "GST Rate (%) (snapshot)", "Percent", None, "o"),
	F("gst_amount", "GST", "Currency", None, "o"),''')
rep('''    F("dsa_retained_amount", "Retained by Receiver", "Currency", None, "o"),''', '''    F("franchise_share_total", "Franchise Share", "Currency", None, "o"),
	F("employee_share_total", "Employee Share", "Currency", None, "o"),
	F("agent_share_total", "Agent Share", "Currency", None, "o"),
	F("dsa_override_total", "DSA Override Share", "Currency", None, "o"),
	F("dsa_retained_amount", "Retained by Receiver", "Currency", None, "o"),''')
rep('''    F("sales_invoice", "Sales Invoice", "Link", "Sales Invoice", "on"),''', '''    F("commission_invoice", "Commission Invoice Batch", "Link", "DSA Commission Invoice", "oni"),
	F("sales_invoice", "Sales Invoice", "Link", "Sales Invoice", "on"),''')

# (m) commission settlement: payouts to agents/employees only; receipts live in payout statements
rep('''F("settlement_type", "Settlement Type", "Select", ["Receipt From Lender", "Payout To Beneficiary"], "rlf"),''',
	'''F("settlement_type", "Settlement Type", "Select", ["Payout To Beneficiary"], "rlf d:Payout To Beneficiary"),''')

# (n) settings: per-company accounting table
rep('''    F("commission_expense_account", "Commission Expense Account", "Link", "Account"),
	F("cost_center", "Cost Center", "Link", "Cost Center"),
	F("auto_submit_invoices", "Auto-submit Invoices", "Check", None, "d:1"),
	F("payout_requires_receipt", "Release Shares Only Against Amounts Received", "Check", None, "d:1"),''', '''    F("accounting", "Company Accounting Configuration", "Table", "DSA Company Accounting"),
	F("submit_invoice_on_generation", "Submit Commission Sales Invoice Immediately After Approval", "Check", None, "d:0",
	  description="Off (recommended): the Sales Invoice is created as a draft for Accounts to review and submit in ERPNext."),
	F("payout_requires_receipt", "Release Shares Only Against Amounts Received", "Check", None, "d:1"),
	F("allow_partial_receipts", "Allow Partial Receipts Against Lender Statements", "Check", None, "d:1"),''')
rep('''    F("sales_taxes_template", "Sales Taxes and Charges Template", "Link", "Sales Taxes and Charges Template",
	  "", dep="eval:doc.gst_enabled"),
	F("gst_rate", "GST Rate for Accrual Estimate (%)", "Percent", None, "", dep="eval:doc.gst_enabled"),
	F("tds_enabled", "Track TDS Deducted by Lenders", "Check"),
	F("tds_receivable_account", "TDS Receivable Account", "Link", "Account", "", dep="eval:doc.tds_enabled"),''', '''    F("tds_enabled", "Track TDS Deducted by Lenders", "Check"),
	F("payout_tds_enabled", "Apply TDS on Payouts via ERPNext Tax Withholding Category", "Check",
	  description="Rates and thresholds come from the beneficiary's Tax Withholding Category; nothing is hard-coded."),''')
rep('''    F("document_reminder_days", "Pending Document Reminder (Days)", "Int", None, "d:3"),''', '''    F("reminder_cooldown_days", "Minimum Days Between Repeat Reminders", "Int", None, "d:3"),
	F("reminder_max_count", "Maximum Reminders per Item", "Int", None, "d:5"),
	F("document_reminder_days", "Pending Document Reminder (Days)", "Int", None, "d:3"),''')

# beneficiaries: tax withholding category on entity/agent
rep('''    F("supplier", "ERPNext Supplier (for payouts)", "Link", "Supplier"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(["Accounts Executive", "DSA Staff"] + FRONT, "rR")''',
	'''    F("supplier", "ERPNext Supplier (for payouts)", "Link", "Supplier"),
	F("tax_withholding_category", "Tax Withholding Category (TDS)", "Link", "Tax Withholding Category"),
], PS(["System Manager"] + OWN, "rwcdeRp") + PS(MGR, "rwcRp") + PS(["Accounts Executive", "DSA Staff"] + FRONT, "rR")''')

# ------------------------------------------------------------------ new DocTypes (inserted before writer)
NEW = r'''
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

'''
rep('# ----------------------------------------------------------------------------- writer', NEW + '\n# ----------------------------------------------------------------------------- writer')
# customer identity / automation / audit sort: autoname field doctypes need title_field present
open(p, "w").write(s)
print("spec patched")
