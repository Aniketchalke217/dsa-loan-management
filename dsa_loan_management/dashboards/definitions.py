"""Dashboard registry: which roles see which dashboard, and which widgets it contains. Role names are the ones installed by
dsa_loan_management.roles (no new roles are invented). A user with several roles sees every dashboard any of their roles allows."""
from __future__ import annotations

APP, LEAD = "DSA Loan Application", "CRM Lead"

DASHBOARDS = {
	"organisation": dict(
		title="Organisation Dashboard", icon="organization", color="blue",
		description="Whole-organisation pipeline, money and performance for your entity.",
		roles=("DSA Owner", "DSA Admin", "DSA Organization Manager"),
		kpis=["leads_total", "leads_qualified", "customers_total", "apps_total", "apps_active", "apps_sanctioned", "sanctioned_amount", "sanction_offers", "disbursed_amount", "commission_receivable", "commission_received", "commission_outstanding", "commission_earned"],
		charts=["lead_temperature", "apps_by_status", "trend_applications", "trend_disbursed", "commission_by_status"],
		tables=["branch_performance", "staff_performance", "lender_performance"], lists=["recent_applications"],
		links=[("Loan Applications", ["List", APP]), ("Lender Submissions", ["List", "DSA Application Bank Link"]), ("Commissions", ["List", "DSA Commission"]),
			   ("Organizational Units", ["List", "DSA Organizational Unit"]), ("Lenders", ["List", "DSA Lender"])]),
	"branch": dict(
		title="Branch Dashboard", icon="building", color="green",
		description="Leads, applications, document progress and disbursement for your branch.",
		roles=("Branch Manager",),
		kpis=["leads_total", "apps_total", "apps_in_progress", "apps_pending_docs", "verification_progress", "apps_sanctioned", "disbursement_progress", "commission_earned"],
		charts=["lead_temperature", "apps_by_status", "trend_applications", "docs_by_status", "trend_disbursed"],
		tables=["staff_performance", "bottlenecks"], lists=["pending_docs_list", "recent_applications"],
		links=[("Loan Applications", ["List", APP]), ("Leads", ["List", LEAD]), ("Documents", ["List", "DSA Loan Document"]), ("Commissions", ["List", "DSA Commission"])]),
	"sales": dict(
		title="Sales Dashboard", icon="trending-up", color="orange",
		description="Lead pipeline, follow-ups and conversion for you and your team.",
		roles=("Sales Manager", "Sales Executive", "Telecaller", "Relationship Manager"),
		kpis=["leads_total", "leads_new", "leads_contacted", "leads_qualified", "leads_unqualified", "followups_due", "leads_converted", "app_conversion_rate"],
		charts=["lead_temperature", "leads_by_status", "trend_leads", "trend_applications"], tables=["sales_team"], lists=["recent_applications"],
		links=[("Leads", ["List", LEAD]), ("Loan Applications", ["List", APP]), ("Deals", ["List", "CRM Deal"]), ("My Customers", ["List", "Customer"])]),
	"agent": dict(
		title="Agent Dashboard", icon="users", color="purple",
		description="Your referrals, applications and your own commission.",
		roles=("DSA Agent",),
		kpis=["agent_leads", "agent_conversion", "agent_customers", "apps_total", "apps_in_progress", "apps_sanctioned", "apps_disbursed", "own_commission_earned", "own_commission_received", "own_commission_outstanding"],
		charts=["apps_by_status"], tables=[], lists=["recent_applications"],
		links=[("My Applications", ["List", APP]), ("New Lead", ["Form", LEAD])]),
	"franchise": dict(
		title="Franchise Dashboard", icon="store", color="teal",
		description="Franchise performance across your branches and staff.",
		roles=("Franchise Owner", "Franchise Manager"),
		kpis=["leads_total", "apps_total", "apps_in_progress", "apps_sanctioned", "sanctioned_amount", "disbursed_amount", "commission_earned", "commission_outstanding", "settlement_paid", "settlement_outstanding"],
		charts=["apps_by_status", "trend_applications", "trend_disbursed", "submissions_by_status"],
		tables=["franchise_units", "branch_performance", "staff_performance"], lists=["recent_applications"],
		links=[("Loan Applications", ["List", APP]), ("Franchise Settlements", ["List", "DSA Franchise Settlement"]), ("Units", ["List", "DSA Organizational Unit"])]),
	"verification": dict(
		title="Verification Dashboard", icon="check-circle", color="cyan",
		description="Document intake, verification queue and turnaround.",
		roles=("Document Executive", "Verification Executive"),
		kpis=["docs_received", "docs_pending_total", "docs_verified", "docs_rejected", "docs_pending_verification", "apps_pending_docs", "lender_docs_pending", "verification_tat"],
		charts=["docs_by_status", "lender_docs_by_status"], tables=[], lists=["verification_queue", "pending_docs_list"],
		links=[("Loan Documents", ["List", "DSA Loan Document"]), ("Lender Requirements", ["List", "DSA Lender Submission Document"]), ("Verifications", ["List", "DSA Document Verification"])]),
	"credit": dict(
		title="Credit Dashboard", icon="shield", color="red",
		description="Credit assessment workload, bureau activity and risk mix (no applicant details).",
		roles=("Credit Manager", "Credit Analyst"),
		kpis=["apps_awaiting_credit", "ra_pending", "bureau_requests", "bureau_reports", "ra_approved", "ra_rejected", "ra_approval_rate", "avg_processing_days"],
		charts=["risk_distribution", "ra_decisions", "bureau_by_status", "apps_by_status"], tables=[], lists=["awaiting_credit_list"],
		links=[("Risk Assessments", ["List", "DSA Risk Assessment"]), ("Bureau Requests", ["List", "DSA Credit Bureau Request"]), ("Bureau Reports", ["List", "DSA Credit Bureau Report"])]),
	"operations": dict(
		title="Loan Operations Dashboard", icon="briefcase", color="indigo",
		description="Processing queue, lender submissions, agreements and disbursements.",
		roles=("Loan Processing Executive",),
		kpis=["apps_mine", "apps_pending_processing", "lender_submissions", "queries_open", "agreements_pending_ops", "disb_pending", "disbursed_amount", "apps_completed"],
		charts=["submissions_by_status", "apps_by_status", "trend_disbursed"], tables=["bottlenecks", "lender_performance"], lists=["queries_list", "recent_applications"],
		links=[("Loan Applications", ["List", APP]), ("Lender Submissions", ["List", "DSA Application Bank Link"]), ("Sanctions", ["List", "DSA Loan Sanction"]),
			   ("Agreements", ["List", "DSA Loan Agreement"]), ("Disbursements", ["List", "DSA Loan Disbursement"])]),
	"legal": dict(
		title="Legal Dashboard", icon="file-text", color="brown",
		description="Agreements awaiting legal verification and completed checks.",
		roles=("Legal Executive",),
		kpis=["awaiting_legal_review", "agreements_pending_legal", "agreements_verified", "legal_docs_pending"],
		charts=["agreements_by_status"], tables=[], lists=["agreements_list"],
		links=[("Agreements", ["List", "DSA Loan Agreement"]), ("Sanctions", ["List", "DSA Loan Sanction"])]),
	"technical": dict(
		title="Technical Dashboard", icon="tool", color="gray",
		description="Property / technical document verification. (No separate technical-report DocType exists; property-category documents are used.)",
		roles=("Technical Executive",),
		kpis=["tech_in_verification", "tech_pending", "tech_verified"],
		charts=["tech_by_status"], tables=[], lists=[],
		links=[("Loan Documents", ["List", "DSA Loan Document"]), ("Lender Requirements", ["List", "DSA Lender Submission Document"])]),
	"accounts": dict(
		title="Accounts Dashboard", icon="credit-card", color="green",
		description="Disbursements, commission position, settlements and pending financial actions.",
		roles=("Accounts Executive",),
		kpis=["disbursed_amount", "commission_earned", "commission_retained", "commission_gst", "commission_cgst", "commission_sgst", "commission_igst", "commission_tds", "commission_invoiced", "commission_received", "commission_outstanding", "commission_unbilled", "commission_receivable", "beneficiary_expense", "beneficiary_open", "settlements_paid", "settlement_outstanding",
			  "batches_pending", "statements_draft", "franchise_settlements_open"],
		charts=["trend_commission", "commission_by_status", "invoice_batches_by_status", "franchise_settlements_by_status"], tables=["lender_performance"], lists=["pending_money_list"],
		links=[("Commission Invoices", ["List", "DSA Commission Invoice"]), ("Lender Statements", ["List", "DSA Lender Payout Statement"]),
			   ("Franchise Settlements", ["List", "DSA Franchise Settlement"]), ("Commissions", ["List", "DSA Commission"]), ("Disbursements", ["List", "DSA Loan Disbursement"])]),
}

ALL_ROLES = tuple(sorted({r for d in DASHBOARDS.values() for r in d["roles"]}))


def dashboards_for(roles) -> list[str]:
	"""Keys of every dashboard allowed by any of the user's roles (multi-role users get several)."""
	roles = set(roles)
	return [k for k, d in DASHBOARDS.items() if roles & set(d["roles"])]
