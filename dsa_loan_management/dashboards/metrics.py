"""KPI / chart / table / list library. Each widget is a small function over a validated Ctx and returns aggregates only.
Definitions are documented in calc.py and docs/DASHBOARDS.md."""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import add_days

from . import calc
from .scope import MAX_ROWS, Ctx, count, group, labels, lget, own_commission_shares, own_referral_leads, total

APP, LEAD, DEAL = "DSA Loan Application", "CRM Lead", "CRM Deal"
LINK, SAN, DIS, COM = "DSA Application Bank Link", "DSA Loan Sanction", "DSA Loan Disbursement", "DSA Commission"
DOC, LDOC, RA, BREQ, BREP = "DSA Loan Document", "DSA Lender Submission Document", "DSA Risk Assessment", "DSA Credit Bureau Request", "DSA Credit Bureau Report"
AGR, CINV, STMT, FSET, CSET = "DSA Loan Agreement", "DSA Commission Invoice", "DSA Lender Payout Statement", "DSA Franchise Settlement", "DSA Commission Settlement"

KPIS: dict = {}
CHARTS: dict = {}
TABLES: dict = {}
LISTS: dict = {}


def kpi(key, label, fmt="int", doctype=None, period=False, hint=None, route=None):
	def deco(fn):
		KPIS[key] = dict(key=key, label=label, fmt=fmt, doctype=doctype, period=period, hint=hint, route=route or {}, fn=fn)
		return fn
	return deco


def chart(key, title, kind, doctype=None, hint=None):
	def deco(fn):
		CHARTS[key] = dict(key=key, title=title, kind=kind, doctype=doctype, hint=hint, fn=fn)
		return fn
	return deco


def table(key, title, doctype=None):
	def deco(fn):
		TABLES[key] = dict(key=key, title=title, doctype=doctype, fn=fn)
		return fn
	return deco


def lst(key, title, doctype=None):
	def deco(fn):
		LISTS[key] = dict(key=key, title=title, doctype=doctype, fn=fn)
		return fn
	return deco




def _f(dt, *conds):
	return [[dt, c[0], c[1], c[2]] for c in conds]


# ------------------------------------------------------------------------------------------------ leads (CRM)
def _lead_status(ctx, status):
	return count(ctx, LEAD, _f(LEAD, ("status", "=", status)), date_field="creation", date_is_datetime=True)


@kpi("leads_total", "Total Leads", period=True, doctype=LEAD, route={"doctype": LEAD})
def leads_total(ctx):
	return count(ctx, LEAD, date_field="creation", date_is_datetime=True)


@kpi("leads_new", "New Leads", period=True, doctype=LEAD, route={"doctype": LEAD, "filters": {"status": "New"}})
def leads_new(ctx):
	return _lead_status(ctx, "New")


@kpi("leads_contacted", "Contacted Leads", period=True, doctype=LEAD, route={"doctype": LEAD, "filters": {"status": "Contacted"}})
def leads_contacted(ctx):
	return _lead_status(ctx, "Contacted")


@kpi("leads_qualified", "Qualified Leads", period=True, doctype=LEAD, route={"doctype": LEAD, "filters": {"status": "Qualified"}})
def leads_qualified(ctx):
	return _lead_status(ctx, "Qualified")


@kpi("leads_unqualified", "Unqualified Leads", period=True, doctype=LEAD, route={"doctype": LEAD, "filters": {"status": "Unqualified"}})
def leads_unqualified(ctx):
	return _lead_status(ctx, "Unqualified")


def _converted_leads(ctx):
	if frappe.get_meta(LEAD).has_field("converted"):
		return count(ctx, LEAD, _f(LEAD, ("converted", "=", 1)), date_field="creation", date_is_datetime=True)
	rows = lget(ctx, DEAL, fields=["lead"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)
	return len({r.lead for r in rows if r.lead})


@kpi("leads_converted", "Converted Leads", period=True, doctype=LEAD, hint="Leads converted to a deal", route={"doctype": LEAD})
def leads_converted(ctx):
	return _converted_leads(ctx)


@kpi("lead_conversion_rate", "Lead to Deal Conversion", fmt="percent", period=True, doctype=LEAD)
def lead_conversion_rate(ctx):
	return calc.pct(_converted_leads(ctx), count(ctx, LEAD, date_field="creation", date_is_datetime=True))


@kpi("app_conversion_rate", "Lead to Application Conversion", fmt="percent", period=True, doctype=LEAD,
	 hint="Leads (in your scope) that have a loan application, as % of leads")
def app_conversion_rate(ctx):
	leads = {r.name for r in lget(ctx, LEAD, fields=["name"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)}
	apps = {r.crm_lead for r in lget(ctx, APP, [[APP, "crm_lead", "is", "set"]], fields=["crm_lead"], limit=MAX_ROWS)}
	return calc.pct(len(leads & apps), len(leads))


def _tasks(ctx, due_only):
	if not frappe.db.exists("DocType", "CRM Task"):
		return None
	f = [["CRM Task", "assigned_to", "=", ctx.user], ["CRM Task", "status", "not in", ["Done", "Canceled"]]]
	if due_only:
		f.append(["CRM Task", "due_date", "<=", str(ctx.today)])
	return count(ctx, "CRM Task", f, narrow=False)


@kpi("followups_open", "Open Follow-ups (mine)", doctype="CRM Task", hint="Your open CRM tasks")
def followups_open(ctx):
	return _tasks(ctx, False)


@kpi("followups_due", "Follow-ups Due (mine)", doctype="CRM Task", hint="Your CRM tasks due today or overdue")
def followups_due(ctx):
	return _tasks(ctx, True)


# ------------------------------------------------------------------------------------------------ applications
@kpi("apps_total", "Total Applications", period=True, doctype=APP, route={"doctype": APP})
def apps_total(ctx):
	return count(ctx, APP, date_field="creation", date_is_datetime=True)


@kpi("apps_active", "Active Applications", doctype=APP, hint="Not Closed / Cancelled / Rejected", route={"doctype": APP, "filters": {"status": ["not in", list(calc.TERMINAL_APP)]}})
def apps_active(ctx):
	return count(ctx, APP, _f(APP, ("status", "not in", list(calc.TERMINAL_APP))))


@kpi("apps_in_progress", "Applications In Progress", doctype=APP, hint="Active and not yet fully disbursed", route={"doctype": APP, "filters": {"status": ["not in", list(calc.IN_PROGRESS_EXCLUDE)]}})
def apps_in_progress(ctx):
	return count(ctx, APP, _f(APP, ("status", "not in", list(calc.IN_PROGRESS_EXCLUDE))))


@kpi("apps_sanctioned", "Sanctioned Applications", doctype=APP, route={"doctype": APP, "filters": {"status": ["in", list(calc.SANCTIONED_PLUS)]}})
def apps_sanctioned(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.SANCTIONED_PLUS))))


@kpi("apps_disbursed", "Disbursed Applications", doctype=APP, hint="Partially or fully disbursed", route={"doctype": APP, "filters": {"status": ["in", list(calc.DISBURSED_PLUS)]}})
def apps_disbursed(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.DISBURSED_PLUS))))


@kpi("apps_rejected", "Rejected Applications", doctype=APP, route={"doctype": APP, "filters": {"status": ["in", ["Rejected", "Internally Rejected"]]}})
def apps_rejected(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", ["Rejected", "Internally Rejected"])))


@kpi("apps_pending_approval", "Pending Internal Approval", doctype=APP, route={"doctype": APP, "filters": {"status": "Risk Assessment"}})
def apps_pending_approval(ctx):
	return count(ctx, APP, _f(APP, ("status", "=", "Risk Assessment")))


@kpi("apps_pending_docs", "Applications Awaiting Documents", doctype=APP, hint="Open applications with mandatory documents pending",
	 route={"doctype": APP, "filters": {"status": ["in", list(calc.DOC_PHASE)], "pending_mandatory_documents": [">", 0]}})
def apps_pending_docs(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.DOC_PHASE)), ("pending_mandatory_documents", ">", 0)))


@kpi("docs_pending_total", "Mandatory Documents Pending", doctype=APP, hint="Documents still to be collected on open applications")
def docs_pending_total(ctx):
	return int(total(ctx, APP, "pending_mandatory_documents", _f(APP, ("status", "in", list(calc.DOC_PHASE)))))


@kpi("apps_mine", "Assigned to Me", doctype=APP, route={"doctype": APP})
def apps_mine(ctx):
	if not ctx.employee:
		return 0
	return count(ctx, APP, _f(APP, ("assigned_employee", "=", ctx.employee), ("status", "not in", list(calc.TERMINAL_APP))))


@kpi("apps_pending_processing", "Approved, Awaiting Lender Submission", doctype=APP, route={"doctype": APP, "filters": {"status": "Internally Approved"}})
def apps_pending_processing(ctx):
	return count(ctx, APP, _f(APP, ("status", "=", "Internally Approved")))


@kpi("disb_pending", "Awaiting Disbursement", doctype=APP, hint="Ready for / partially disbursed", route={"doctype": APP, "filters": {"status": ["in", list(calc.PENDING_DISBURSEMENT)]}})
def disb_pending(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.PENDING_DISBURSEMENT))))


@kpi("apps_completed", "Completed Applications", doctype=APP, hint="Disbursed or Closed", route={"doctype": APP, "filters": {"status": ["in", list(calc.COMPLETED_APP)]}})
def apps_completed(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.COMPLETED_APP))))


@kpi("apps_awaiting_credit", "Awaiting Credit Assessment", doctype=APP, route={"doctype": APP, "filters": {"status": ["in", list(calc.CREDIT_PHASE)]}})
def apps_awaiting_credit(ctx):
	return count(ctx, APP, _f(APP, ("status", "in", list(calc.CREDIT_PHASE))))


@kpi("avg_processing_days", "Avg Days to Internal Decision", fmt="days", doctype=APP, period=True, hint="Application created to internal approval")
def avg_processing_days(ctx):
	rows = lget(ctx, APP, [[APP, "internal_approval_date", "is", "set"]], fields=["creation", "internal_approval_date"], limit=MAX_ROWS,
				date_field="internal_approval_date", date_is_datetime=True)
	return calc.avg_days([(r.creation, r.internal_approval_date) for r in rows])


@kpi("verification_progress", "Documents Verified", fmt="percent", doctype=DOC, hint="Verified or waived, as % of all requirements on open applications")
def verification_progress(ctx):
	done = count(ctx, DOC, _f(DOC, ("status", "in", ["Verified", "Waived"])))
	return calc.pct(done, count(ctx, DOC))


CUST = "Customer"


@kpi("customers_total", "Total Customers", doctype=CUST, hint="Customers owned by an organisation (lenders excluded)", route={"doctype": CUST})
def customers_total(ctx):
	return count(ctx, CUST, [[CUST, "dsa_customer_relationship_owner", "is", "set"]], date_field="creation", date_is_datetime=True)


@kpi("ra_approved", "Approved by Credit", period=True, doctype=RA, hint="Submitted assessments, decision Approved", route={"doctype": RA, "filters": {"docstatus": 1, "internal_decision": "Approved"}})
def ra_approved(ctx):
	return count(ctx, RA, [[RA, "docstatus", "=", 1], [RA, "internal_decision", "=", "Approved"]], date_field="creation", date_is_datetime=True)


@kpi("ra_rejected", "Rejected by Credit", period=True, doctype=RA, route={"doctype": RA, "filters": {"docstatus": 1, "internal_decision": "Rejected"}})
def ra_rejected(ctx):
	return count(ctx, RA, [[RA, "docstatus", "=", 1], [RA, "internal_decision", "=", "Rejected"]], date_field="creation", date_is_datetime=True)


@kpi("ra_approval_rate", "Credit Approval Rate", fmt="percent", period=True, doctype=RA, hint="Approved / (Approved + Rejected)")
def ra_approval_rate(ctx):
	a = ra_approved(ctx)
	return calc.pct(a, a + ra_rejected(ctx))


@kpi("agent_conversion", "My Referral Conversion", fmt="percent", doctype=APP, hint="Referred leads that became applications")
def agent_conversion(ctx):
	referred = own_referral_leads(ctx)
	if not referred:
		return 0.0
	leads = {r.crm_lead for r in lget(ctx, APP, [[APP, "crm_lead", "is", "set"]], fields=["crm_lead"], limit=MAX_ROWS)}
	return calc.pct(len(leads), referred)


# ------------------------------------------------------------------------------------------------ money
@kpi("sanctioned_amount", "Sanctioned Amount (accepted)", fmt="currency", doctype=SAN, period=True,
	 hint="Accepted sanctions only (agreement verified); competing offers are never added together",
	 route={"doctype": SAN, "filters": {"status": "Accepted", "docstatus": 1}})
def sanctioned_amount(ctx):
	return total(ctx, SAN, "sanctioned_amount", _f(SAN, ("docstatus", "=", 1), ("status", "=", "Accepted")), date_field="sanction_date")


@kpi("sanction_offers", "Open Sanction Offers", fmt="currency", doctype=SAN, hint="Sanctions awaiting customer acceptance / agreement",
	 route={"doctype": SAN, "filters": {"status": "Active", "docstatus": 1}})
def sanction_offers(ctx):
	return total(ctx, SAN, "sanctioned_amount", _f(SAN, ("docstatus", "=", 1), ("status", "=", "Active")))


@kpi("disbursed_amount", "Disbursed Amount", fmt="currency", doctype=DIS, period=True, hint="Confirmed disbursements only",
	 route={"doctype": DIS, "filters": {"docstatus": 1}})
def disbursed_amount(ctx):
	return total(ctx, DIS, "amount", _f(DIS, ("docstatus", "=", 1)), date_field="disbursement_date")


@kpi("disbursement_count", "Disbursements", doctype=DIS, period=True, route={"doctype": DIS, "filters": {"docstatus": 1}})
def disbursement_count(ctx):
	return count(ctx, DIS, _f(DIS, ("docstatus", "=", 1)), date_field="disbursement_date")


@kpi("disbursement_progress", "Disbursement Progress", fmt="percent", doctype=SAN, hint="Disbursed / accepted sanctions")
def disbursement_progress(ctx):
	f = _f(SAN, ("docstatus", "=", 1), ("status", "=", "Accepted"))
	return calc.pct(total(ctx, SAN, "disbursed_amount", f), total(ctx, SAN, "sanctioned_amount", f))


def _nc(dt=COM):
	return _f(dt, ("status", "not in", ["Cancelled", "Superseded"]))


@kpi("commission_earned", "Gross Commission", fmt="currency", doctype=COM, period=True, hint="Gross commission accrued (ex-GST), active versions",
	 route={"doctype": COM, "filters": {"status": ["not in", ["Cancelled", "Superseded"]]}})
def commission_earned(ctx):
	return total(ctx, COM, "gross_commission", _nc(), date_field="calculation_date")


@kpi("commission_invoiced", "Commission Invoiced", fmt="currency", doctype=COM, period=True, hint="Invoice total incl. GST",
	 route={"doctype": COM, "filters": {"status": ["in", list(calc.INVOICED_COMMISSION)]}})
def commission_invoiced(ctx):
	return total(ctx, COM, "invoice_total", _f(COM, ("status", "in", list(calc.INVOICED_COMMISSION))), date_field="calculation_date")


@kpi("commission_received", "Net Lender Receipts", fmt="currency", doctype=COM, period=True, hint="Cash after TDS, including any GST, by calculation date",
	 route={"doctype": COM, "filters": {"status": ["in", ["Partially Received", "Received"]]}})
def commission_received(ctx):
	return total(ctx, COM, "received_amount", _nc(), date_field="calculation_date")


@kpi("commission_retained", "Retained Commission", fmt="currency", doctype=COM, period=True,
	 hint="Accrued after contractual shares, including approved adjustments, excluding GST")
def commission_retained(ctx):
	return total(ctx, COM, "dsa_retained_amount", _nc(), date_field="calculation_date")


@kpi("commission_gst", "GST Invoiced", fmt="currency", doctype=COM, period=True,
	 hint="GST on invoiced commissions by calculation date")
def commission_gst(ctx):
	return total(ctx, COM, "gst_amount", _f(COM, ("status", "in", list(calc.INVOICED_COMMISSION))), date_field="calculation_date")


@kpi("commission_cgst", "CGST Invoiced", fmt="currency", doctype=COM, period=True)
def commission_cgst(ctx):
	return total(ctx, COM, "cgst_amount", _f(COM, ("status", "in", list(calc.INVOICED_COMMISSION))), date_field="calculation_date")


@kpi("commission_sgst", "SGST Invoiced", fmt="currency", doctype=COM, period=True)
def commission_sgst(ctx):
	return total(ctx, COM, "sgst_amount", _f(COM, ("status", "in", list(calc.INVOICED_COMMISSION))), date_field="calculation_date")


@kpi("commission_igst", "IGST Invoiced", fmt="currency", doctype=COM, period=True)
def commission_igst(ctx):
	return total(ctx, COM, "igst_amount", _f(COM, ("status", "in", list(calc.INVOICED_COMMISSION))), date_field="calculation_date")


@kpi("commission_tds", "TDS Deducted by Lenders", fmt="currency", doctype=COM, period=True)
def commission_tds(ctx):
	return total(ctx, COM, "tds_deducted", _nc(), date_field="calculation_date")


@kpi("commission_outstanding", "Commission Outstanding", fmt="currency", doctype=COM, hint="Invoiced but not yet received (net of TDS)",
	 route={"doctype": COM, "filters": {"status": ["in", list(calc.OPEN_RECEIVABLE)]}})
def commission_outstanding(ctx):
	return total(ctx, COM, "outstanding_amount", _f(COM, ("status", "in", list(calc.OPEN_RECEIVABLE))))


@kpi("commission_unbilled", "Unbilled Commission", fmt="currency", doctype=COM, hint="Accrued, not yet on a commission invoice",
	 route={"doctype": COM, "filters": {"status": "Accrued"}})
def commission_unbilled(ctx):
	return total(ctx, COM, "invoice_total", _f(COM, ("status", "=", "Accrued")))


@kpi("unbilled_count", "Calculations to Invoice", doctype=COM, route={"doctype": COM, "filters": {"status": "Accrued"}})
def unbilled_count(ctx):
	return count(ctx, COM, _f(COM, ("status", "=", "Accrued")))


@kpi("commission_receivable", "Commission Receivable", fmt="currency", doctype=COM, hint="Invoiced outstanding + accrued not yet invoiced (everything still to be collected)",
	 route={"doctype": COM, "filters": {"status": ["in", ["Accrued", "Invoiced", "Partially Received"]]}})
def commission_receivable(ctx):
	return commission_outstanding(ctx) + commission_unbilled(ctx)


@kpi("settlement_outstanding", "Franchise Settlements Outstanding", fmt="currency", doctype=FSET, hint="Invoiced, not yet paid (from ERPNext)",
	 route={"doctype": FSET, "filters": {"status": ["in", ["Invoiced", "Partially Paid"]]}})
def settlement_outstanding(ctx):
	return total(ctx, FSET, "outstanding_amount", _f(FSET, ("status", "in", ["Invoiced", "Partially Paid"])))


@kpi("settlement_paid", "Franchise Settlements Paid", fmt="currency", doctype=FSET, route={"doctype": FSET, "filters": {"status": ["in", ["Partially Paid", "Paid"]]}})
def settlement_paid(ctx):
	return total(ctx, FSET, "paid_amount", _f(FSET, ("status", "!=", "Cancelled")))


@kpi("beneficiary_expense", "Beneficiary Shares", fmt="currency", doctype=COM, period=True,
	 hint="Contractual expense accrued before deductions, excluding GST")
def beneficiary_expense(ctx):
	return round(commission_earned(ctx) - commission_retained(ctx), 2)


def _child_total(parents, child, field, filters):
	if not parents:
		return 0
	# Parent IDs have already been restricted by the user's permissions and dashboard filters.
	rows = frappe.get_all(child, filters={**filters, "parent": ("in", [r.name for r in parents])},
						  fields=[{"SUM": field, "as": "amount"}])
	return (rows[0].amount or 0) if rows else 0


@kpi("beneficiary_open", "Outstanding Shares", fmt="currency", doctype=COM,
	 hint="Unpaid contractual shares, including amounts awaiting lender receipts")
def beneficiary_open(ctx):
	parents = lget(ctx, COM, _nc(), fields=["name"], limit=MAX_ROWS)
	return _child_total(parents, "DSA Commission Share", "outstanding_amount",
						{"parenttype": COM, "status": ("not in", ["Cancelled", "Superseded"])})


@kpi("settlements_paid", "Payouts Settled", fmt="currency", doctype=CSET, period=True, hint="Agent / employee payouts + franchise payments")
def settlements_paid(ctx):
	a = total(ctx, CSET, "total_amount", _f(CSET, ("docstatus", "=", 1)), date_field="posting_date")
	parents = lget(ctx, FSET, _f(FSET, ("status", "!=", "Cancelled")), fields=["name"], limit=MAX_ROWS)
	if FSET in ctx.denied:
		raise frappe.PermissionError
	filters = {"parenttype": FSET}
	if ctx.date_from and ctx.date_to:
		filters["payment_date"] = ("between", [ctx.date_from, ctx.date_to])
	elif ctx.date_from:
		filters["payment_date"] = (">=", ctx.date_from)
	elif ctx.date_to:
		filters["payment_date"] = ("<=", ctx.date_to)
	return a + _child_total(parents, "DSA Settlement Payment", "amount", filters)


@kpi("batches_pending", "Invoice Batches Awaiting Approval", doctype=CINV, route={"doctype": CINV, "filters": {"status": "Pending Approval"}})
def batches_pending(ctx):
	return count(ctx, CINV, _f(CINV, ("status", "=", "Pending Approval")))


@kpi("statements_draft", "Lender Statements in Draft", doctype=STMT, route={"doctype": STMT, "filters": {"docstatus": 0}})
def statements_draft(ctx):
	return count(ctx, STMT, _f(STMT, ("docstatus", "=", 0)))


@kpi("franchise_settlements_open", "Franchise Settlements Open", doctype=FSET, route={"doctype": FSET, "filters": {"status": ["in", ["Pending Approval", "Approved", "Invoiced", "Partially Paid"]]}})
def franchise_settlements_open(ctx):
	return count(ctx, FSET, _f(FSET, ("status", "in", ["Pending Approval", "Approved", "Invoiced", "Partially Paid"])))


# ------------------------------------------------------------------------------------------------ agent / own earnings
@kpi("agent_leads", "Leads Referred by Me", doctype=LEAD, hint="Count of leads originated by your agent record")
def agent_leads(ctx):
	return own_referral_leads(ctx)


@kpi("agent_customers", "My Customers", doctype=APP, hint="Distinct customers on your applications")
def agent_customers(ctx):
	rows = lget(ctx, APP, fields=["customer"], limit=MAX_ROWS)
	return len({r.customer for r in rows if r.customer})


@kpi("own_commission_earned", "My Commission Earned", fmt="currency", hint="Your share of accrued commission")
def own_commission_earned(ctx):
	return sum(r.amount or 0 for r in own_commission_shares(ctx))


@kpi("own_commission_received", "My Commission Received", fmt="currency", hint="Paid out to you")
def own_commission_received(ctx):
	return sum(r.paid_amount or 0 for r in own_commission_shares(ctx))


@kpi("own_commission_outstanding", "My Commission Outstanding", fmt="currency", hint="Earned, not yet paid to you")
def own_commission_outstanding(ctx):
	return sum(r.outstanding_amount or 0 for r in own_commission_shares(ctx))


# ------------------------------------------------------------------------------------------------ documents
@kpi("docs_received", "Documents Received", period=True, doctype=DOC, hint="Uploaded, verified or rejected",
	 route={"doctype": DOC, "filters": {"status": ["in", ["Uploaded", "Verified", "Rejected"]]}})
def docs_received(ctx):
	return count(ctx, DOC, _f(DOC, ("status", "in", ["Uploaded", "Verified", "Rejected"])), date_field="uploaded_on", date_is_datetime=True)


@kpi("docs_pending_verification", "Pending Verification", doctype=DOC, hint="Uploaded, awaiting a verifier", route={"doctype": DOC, "filters": {"status": "Uploaded"}})
def docs_pending_verification(ctx):
	return count(ctx, DOC, _f(DOC, ("status", "=", "Uploaded")))


@kpi("docs_verified", "Documents Verified", period=True, doctype=DOC, route={"doctype": DOC, "filters": {"status": "Verified"}})
def docs_verified(ctx):
	return count(ctx, DOC, _f(DOC, ("status", "=", "Verified")), date_field="verified_on", date_is_datetime=True)


@kpi("docs_rejected", "Documents Rejected / Returned", period=True, doctype=DOC, route={"doctype": DOC, "filters": {"status": "Rejected"}})
def docs_rejected(ctx):
	return count(ctx, DOC, _f(DOC, ("status", "=", "Rejected")), date_field="modified", date_is_datetime=True)


@kpi("lender_docs_pending", "Lender Requirements Pending Verification", doctype=LDOC, route={"doctype": LDOC, "filters": {"status": ["in", ["Uploaded", "Under Verification"]]}})
def lender_docs_pending(ctx):
	return count(ctx, LDOC, _f(LDOC, ("status", "in", ["Uploaded", "Under Verification"])))


@kpi("verification_tat", "Verification Turnaround", fmt="days", doctype=DOC, period=True, hint="Average days from upload to verification")
def verification_tat(ctx):
	rows = lget(ctx, DOC, _f(DOC, ("status", "=", "Verified")), fields=["uploaded_on", "verified_on"], limit=MAX_ROWS, date_field="verified_on", date_is_datetime=True)
	return calc.avg_days([(r.uploaded_on, r.verified_on) for r in rows])


def _category_types(category):
	return frappe.get_all("DSA Document Type", filters={"category": category}, pluck="name") or [""]


def _cat_count(ctx, category, statuses):
	t = _category_types(category)
	return (count(ctx, DOC, [[DOC, "document_type", "in", t], [DOC, "status", "in", statuses]])
			+ count(ctx, LDOC, [[LDOC, "document_type", "in", t], [LDOC, "status", "in", statuses]]))


# ------------------------------------------------------------------------------------------------ credit
@kpi("ra_pending", "Risk Assessments Pending", doctype=RA, hint="Drafts awaiting decision", route={"doctype": RA, "filters": {"docstatus": 0}})
def ra_pending(ctx):
	return count(ctx, RA, _f(RA, ("docstatus", "=", 0)))


@kpi("bureau_requests", "Bureau Requests", period=True, doctype=BREQ, route={"doctype": BREQ})
def bureau_requests(ctx):
	return count(ctx, BREQ, _f(BREQ, ("status", "!=", "Cancelled")), date_field="creation", date_is_datetime=True)


@kpi("bureau_reports", "Bureau Reports Received", period=True, doctype=BREP, route={"doctype": BREP})
def bureau_reports(ctx):
	return count(ctx, BREP, date_field="report_date")


@kpi("sanction_recommendations", "Approved Assessments", period=True, doctype=RA, hint="Submitted assessments with an Approved decision",
	 route={"doctype": RA, "filters": {"docstatus": 1, "internal_decision": "Approved"}})
def sanction_recommendations(ctx):
	return count(ctx, RA, _f(RA, ("docstatus", "=", 1), ("internal_decision", "=", "Approved")), date_field="creation", date_is_datetime=True)


# ------------------------------------------------------------------------------------------------ lender operations / legal / technical
@kpi("lender_submissions", "Lender Submissions", period=True, doctype=LINK, hint="Submitted to lenders (not draft)", route={"doctype": LINK})
def lender_submissions(ctx):
	return count(ctx, LINK, _f(LINK, ("status", "!=", "Draft")), date_field="submission_date")


@kpi("queries_open", "Open Lender Queries", doctype=LINK, route={"doctype": LINK, "filters": {"status": "Query Raised"}})
def queries_open(ctx):
	return count(ctx, LINK, _f(LINK, ("status", "=", "Query Raised")))


@kpi("agreements_pending_ops", "Agreements Pending", doctype=LINK, hint="Sanctioned, agreement not yet verified",
	 route={"doctype": LINK, "filters": {"status": ["in", ["Sanctioned", "Agreement Pending"]]}})
def agreements_pending_ops(ctx):
	return count(ctx, LINK, _f(LINK, ("status", "in", ["Sanctioned", "Agreement Pending"])))


@kpi("agreements_pending_legal", "Agreements Pending Legal", doctype=AGR, hint="Draft or executed, not yet verified",
	 route={"doctype": AGR, "filters": {"status": ["in", ["Draft", "Executed"]]}})
def agreements_pending_legal(ctx):
	return count(ctx, AGR, _f(AGR, ("status", "in", ["Draft", "Executed"])))


@kpi("awaiting_legal_review", "Awaiting Legal Review", doctype=LINK, route={"doctype": LINK, "filters": {"status": "Agreement Pending"}})
def awaiting_legal_review(ctx):
	return count(ctx, LINK, _f(LINK, ("status", "=", "Agreement Pending")))


@kpi("agreements_verified", "Legal Checks Completed", period=True, doctype=AGR, route={"doctype": AGR, "filters": {"status": "Verified"}})
def agreements_verified(ctx):
	return count(ctx, AGR, _f(AGR, ("status", "=", "Verified")), date_field="verified_on", date_is_datetime=True)


@kpi("legal_docs_pending", "Legal Documents Pending", hint="Legal-category documents not yet verified")
def legal_docs_pending(ctx):
	return _cat_count(ctx, "Legal", ["Pending", "Uploaded", "Under Verification", "Rejected"])


@kpi("tech_pending", "Property Documents Pending", hint="Property-category documents not yet received")
def tech_pending(ctx):
	return _cat_count(ctx, "Property", ["Pending", "Rejected"])


@kpi("tech_in_verification", "Awaiting Technical Verification", hint="Property-category documents uploaded, not yet verified")
def tech_in_verification(ctx):
	return _cat_count(ctx, "Property", ["Uploaded", "Under Verification"])


@kpi("tech_verified", "Technically Verified", hint="Property-category documents verified")
def tech_verified(ctx):
	return _cat_count(ctx, "Property", ["Verified"])


@kpi("units_in_scope", "Units in Scope", doctype="DSA Organizational Unit", route={"doctype": "DSA Organizational Unit"})
def units_in_scope(ctx):
	return count(ctx, "DSA Organizational Unit", _f("DSA Organizational Unit", ("status", "=", "Active")), narrow=False)


# ================================================================================================ charts
def _ordered(rows, order):
	pos = {k: i for i, k in enumerate(order)}
	return sorted(rows, key=lambda r: pos.get(r.k, 999))


def _simple(rows, ordering=None, name="Count"):
	rows = [r for r in rows if r.k]
	if ordering:
		rows = _ordered(rows, ordering)
	return {"labels": [r.k for r in rows], "datasets": [{"name": name, "values": [int(r.c) for r in rows]}]}


@chart("apps_by_status", "Applications by Status", "donut", APP)
def c_apps_by_status(ctx):
	return _simple(group(ctx, APP, "status"), calc.APP_STATUS_ORDER)


@chart("lead_temperature", "Lead Temperature", "donut", LEAD)
def c_lead_temperature(ctx):
	from dsa_loan_management.engagement import TEMPERATURES

	counts = dict.fromkeys(TEMPERATURES, 0)
	for row in group(ctx, LEAD, "lead_temperature", date_field="creation", date_is_datetime=True):
		counts[row.k if row.k in counts else "Unassessed"] += int(row.c)
	return {"labels": list(counts), "datasets": [{"name": "Leads", "values": list(counts.values())}]}


@chart("leads_by_status", "Leads by Status", "donut", LEAD)
def c_leads_by_status(ctx):
	return _simple(group(ctx, LEAD, "status", date_field="creation", date_is_datetime=True), list(calc.LEAD_STATUSES))


@chart("submissions_by_status", "Lender Submissions by Status", "bar", LINK)
def c_submissions(ctx):
	return _simple(group(ctx, LINK, "status", _f(LINK, ("status", "!=", "Draft"))))


@chart("docs_by_status", "Documents by Status", "donut", DOC)
def c_docs(ctx):
	return _simple(group(ctx, DOC, "status"), ["Pending", "Uploaded", "Verified", "Rejected", "Waived"])


@chart("lender_docs_by_status", "Lender Requirements by Status", "bar", LDOC)
def c_ldocs(ctx):
	return _simple(group(ctx, LDOC, "status"), ["Pending", "Uploaded", "Under Verification", "Verified", "Rejected", "Waived"])


@chart("bureau_by_status", "Bureau Requests by Status", "bar", BREQ)
def c_bureau(ctx):
	return _simple(group(ctx, BREQ, "status"))


@chart("risk_distribution", "Risk Category Distribution", "donut", RA, hint="Submitted and draft assessments, cancelled excluded")
def c_risk(ctx):
	return _simple(group(ctx, RA, "risk_category", [[RA, "docstatus", "<", 2], [RA, "risk_category", "is", "set"]]), ["Low", "Medium", "High", "Very High"])


@chart("ra_decisions", "Assessment Decisions", "bar", RA)
def c_ra_decisions(ctx):
	rows = group(ctx, RA, "internal_decision", [[RA, "docstatus", "=", 1]])
	drafts = count(ctx, RA, _f(RA, ("docstatus", "=", 0)))
	data = _simple(rows)
	if drafts:
		data["labels"].append("Draft (pending)"); data["datasets"][0]["values"].append(drafts)
	return data


@chart("agreements_by_status", "Agreements by Status", "bar", AGR)
def c_agreements(ctx):
	return _simple(group(ctx, AGR, "status"), ["Draft", "Executed", "Verified", "Cancelled"])


@chart("tech_by_status", "Property Documents by Status", "bar")
def c_tech(ctx):
	t = _category_types("Property")
	rows = group(ctx, DOC, "status", [[DOC, "document_type", "in", t]]) + group(ctx, LDOC, "status", [[LDOC, "document_type", "in", t]])
	merged = {}
	for r in rows:
		merged[r.k] = merged.get(r.k, 0) + int(r.c)
	order = ["Pending", "Uploaded", "Under Verification", "Verified", "Rejected", "Waived"]
	ks = [k for k in order if k in merged]
	return {"labels": ks, "datasets": [{"name": "Count", "values": [merged[k] for k in ks]}]}


@chart("commission_by_status", "Commission by Status (amount)", "donut", COM)
def c_commission(ctx):
	rows = lget(ctx, COM, _nc(), fields=["status as k", {"SUM": "gross_commission", "as": "s"}], group_by="status")
	return {"labels": [r.k for r in rows], "datasets": [{"name": "Gross commission", "values": [float(r.s or 0) for r in rows]}]}


@chart("invoice_batches_by_status", "Commission Invoice Batches", "bar", CINV)
def c_batches(ctx):
	return _simple(group(ctx, CINV, "status"), ["Draft", "Pending Approval", "Approved", "Invoice Drafted", "Invoiced", "Cancelled"])


@chart("franchise_settlements_by_status", "Franchise Settlements", "bar", FSET)
def c_fsettle(ctx):
	return _simple(group(ctx, FSET, "status"), ["Draft", "Pending Approval", "Approved", "Invoiced", "Partially Paid", "Paid", "Cancelled"])


def _window(ctx):
	end = ctx.date_to or ctx.today
	start = ctx.date_from or calc.add_months(calc.month_start(end), -11)
	if (end.year - start.year) * 12 + end.month - start.month > 23:  # keep trend charts readable
		start = calc.add_months(calc.month_start(end), -23)
	return start, end


@chart("trend_applications", "Applications Created per Month", "line", APP)
def c_trend_apps(ctx):
	start, end = _window(ctx)
	saved = ctx.date_from, ctx.date_to
	ctx.date_from, ctx.date_to = start, end
	rows = lget(ctx, APP, fields=["creation"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)
	ctx.date_from, ctx.date_to = saved
	labels_, series = calc.bucket_monthly([r.creation for r in rows], start, end)
	return {"labels": labels_, "datasets": [{"name": "Applications", "values": [int(x) for x in series]}]}


@chart("trend_leads", "Leads Created per Month", "line", LEAD)
def c_trend_leads(ctx):
	start, end = _window(ctx)
	saved = ctx.date_from, ctx.date_to
	ctx.date_from, ctx.date_to = start, end
	rows = lget(ctx, LEAD, fields=["creation"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)
	ctx.date_from, ctx.date_to = saved
	labels_, series = calc.bucket_monthly([r.creation for r in rows], start, end)
	return {"labels": labels_, "datasets": [{"name": "Leads", "values": [int(x) for x in series]}]}


@chart("trend_disbursed", "Disbursed Amount per Month", "bar", DIS)
def c_trend_disb(ctx):
	start, end = _window(ctx)
	saved = ctx.date_from, ctx.date_to
	ctx.date_from, ctx.date_to = start, end
	rows = lget(ctx, DIS, _f(DIS, ("docstatus", "=", 1)), fields=["disbursement_date", "amount"], limit=MAX_ROWS, date_field="disbursement_date")
	ctx.date_from, ctx.date_to = saved
	labels_, series = calc.bucket_monthly([r.disbursement_date for r in rows], start, end, [r.amount for r in rows])
	return {"labels": labels_, "datasets": [{"name": "Disbursed", "values": series}]}


@chart("trend_commission", "Commission Earned per Month", "bar", COM)
def c_trend_com(ctx):
	start, end = _window(ctx)
	saved = ctx.date_from, ctx.date_to
	ctx.date_from, ctx.date_to = start, end
	rows = lget(ctx, COM, _nc(), fields=["calculation_date", "gross_commission"], limit=MAX_ROWS, date_field="calculation_date")
	ctx.date_from, ctx.date_to = saved
	labels_, series = calc.bucket_monthly([r.calculation_date for r in rows], start, end, [r.gross_commission for r in rows])
	return {"labels": labels_, "datasets": [{"name": "Gross commission", "values": series}]}


# ================================================================================================ tables
def _unit_names(ids):
	return labels("DSA Organizational Unit", ids, "unit_name")


@table("branch_performance", "Branch / Unit Performance", APP)
def t_branch(ctx):
	rows = lget(ctx, APP, fields=["assigned_unit", "status", "disbursed_amount", "sanctioned_amount"], limit=MAX_ROWS)
	agg = {}
	for r in rows:
		a = agg.setdefault(r.assigned_unit or "-", {"apps": 0, "sanctioned": 0, "disbursed": 0.0, "rejected": 0})
		a["apps"] += 1
		a["sanctioned"] += r.status in calc.SANCTIONED_PLUS
		a["disbursed"] += float(r.disbursed_amount or 0)
		a["rejected"] += r.status in ("Rejected", "Internally Rejected")
	names = _unit_names(agg)
	data = [{"label": names.get(k, k), **v} for k, v in agg.items()]
	return {"columns": [("label", "Unit", "text"), ("apps", "Applications", "int"), ("sanctioned", "Sanctioned", "int"), ("rejected", "Rejected", "int"), ("disbursed", "Disbursed", "currency")],
			"rows": sorted(data, key=lambda r: -r["apps"])[:25]}


@table("staff_performance", "Staff Performance", APP)
def t_staff(ctx):
	rows = lget(ctx, APP, fields=["assigned_employee", "status", "disbursed_amount"], limit=MAX_ROWS)
	agg = {}
	for r in rows:
		a = agg.setdefault(r.assigned_employee or "-", {"apps": 0, "sanctioned": 0, "disbursed": 0.0})
		a["apps"] += 1
		a["sanctioned"] += r.status in calc.SANCTIONED_PLUS
		a["disbursed"] += float(r.disbursed_amount or 0)
	names = labels("Employee", agg, "employee_name")
	data = [{"label": names.get(k, "Unassigned" if k == "-" else k), **v} for k, v in agg.items()]
	return {"columns": [("label", "Employee", "text"), ("apps", "Applications", "int"), ("sanctioned", "Sanctioned", "int"), ("disbursed", "Disbursed", "currency")],
			"rows": sorted(data, key=lambda r: -r["apps"])[:25]}


@table("sales_team", "Sales Team Performance", LEAD)
def t_sales(ctx):
	leads = lget(ctx, LEAD, fields=["dsa_assigned_employee", "status"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)
	apps = lget(ctx, APP, fields=["assigned_employee", "status"], limit=MAX_ROWS, date_field="creation", date_is_datetime=True)
	agg = {}
	for r in leads:
		a = agg.setdefault(r.dsa_assigned_employee or "-", {"leads": 0, "qualified": 0, "apps": 0, "disbursed": 0})
		a["leads"] += 1
		a["qualified"] += r.status == "Qualified"
	for r in apps:
		a = agg.setdefault(r.assigned_employee or "-", {"leads": 0, "qualified": 0, "apps": 0, "disbursed": 0})
		a["apps"] += 1
		a["disbursed"] += r.status in calc.DISBURSED_PLUS
	names = labels("Employee", agg, "employee_name")
	data = [{"label": names.get(k, "Unassigned" if k == "-" else k), **v, "rate": calc.pct(v["apps"], v["leads"])} for k, v in agg.items()]
	return {"columns": [("label", "Employee", "text"), ("leads", "Leads", "int"), ("qualified", "Qualified", "int"), ("apps", "Applications", "int"), ("disbursed", "Disbursed Cases", "int"), ("rate", "Apps / Leads %", "percent")],
			"rows": sorted(data, key=lambda r: -r["leads"])[:25]}


@table("lender_performance", "Lender Performance", LINK)
def t_lender(ctx):
	rows = lget(ctx, LINK, _f(LINK, ("status", "!=", "Draft")), fields=["lender", "status", "sanctioned_amount", "total_disbursed"], limit=MAX_ROWS)
	agg = {}
	for r in rows:
		a = agg.setdefault(r.lender, {"submitted": 0, "sanctioned": 0, "rejected": 0, "disbursed": 0.0})
		a["submitted"] += 1
		a["sanctioned"] += r.status in ("Sanctioned", "Agreement Pending", "Agreement Executed", "Partially Disbursed", "Disbursed")
		a["rejected"] += r.status == "Rejected"
		a["disbursed"] += float(r.total_disbursed or 0)
	names = labels("DSA Lender", agg, "lender_name")
	data = [{"label": names.get(k) or k, **v, "approval": calc.pct(v["sanctioned"], v["submitted"])} for k, v in agg.items()]
	return {"columns": [("label", "Lender", "text"), ("submitted", "Submissions", "int"), ("sanctioned", "Sanctioned", "int"), ("rejected", "Rejected", "int"), ("approval", "Sanction Rate", "percent"), ("disbursed", "Disbursed", "currency")],
			"rows": sorted(data, key=lambda r: -r["submitted"])[:25]}


@table("bottlenecks", "Processing Bottlenecks (open applications)", APP)
def t_bottlenecks(ctx):
	rows = lget(ctx, APP, _f(APP, ("status", "not in", list(calc.TERMINAL_APP) + ["Disbursed", "Draft"])), fields=["status", "modified"], limit=MAX_ROWS)
	agg = {}
	for r in rows:
		a = agg.setdefault(r.status, {"apps": 0, "age_sum": 0.0, "oldest": 0.0})
		age = max((ctx.today - r.modified.date()).days, 0) if hasattr(r.modified, "date") else 0
		a["apps"] += 1; a["age_sum"] += age; a["oldest"] = max(a["oldest"], age)
	data = [{"label": k, "apps": v["apps"], "avg_age": round(v["age_sum"] / v["apps"], 1), "oldest": v["oldest"]} for k, v in agg.items()]
	order = {s: i for i, s in enumerate(calc.APP_STATUS_ORDER)}
	return {"columns": [("label", "Stage", "text"), ("apps", "Applications", "int"), ("avg_age", "Avg Days Since Last Update", "float"), ("oldest", "Oldest (days)", "int")],
			"rows": sorted(data, key=lambda r: -r["avg_age"])}


@table("franchise_units", "Franchise Units and Branches", "DSA Organizational Unit")
def t_units(ctx):
	rows = lget(ctx, "DSA Organizational Unit", _f("DSA Organizational Unit", ("status", "=", "Active")), fields=["name", "unit_name", "unit_type", "city", "entity"], narrow=False, limit=200)
	apps = lget(ctx, APP, fields=["assigned_unit"], limit=MAX_ROWS)
	n = {}
	for a in apps:
		n[a.assigned_unit] = n.get(a.assigned_unit, 0) + 1
	return {"columns": [("label", "Unit", "text"), ("unit_type", "Type", "text"), ("city", "City", "text"), ("apps", "Applications", "int")],
			"rows": [{"label": r.unit_name, "unit_type": r.unit_type, "city": r.city or "", "apps": n.get(r.name, 0)} for r in rows]}


# ================================================================================================ lists (no personal data: ids, product, stage, age)
def _age(ctx, ts):
	return max((ctx.today - ts.date()).days, 0) if hasattr(ts, "date") else 0


@lst("recent_applications", "Recent Activity", APP)
def l_recent(ctx):
	rows = lget(ctx, APP, fields=["name", "loan_product", "status", "requested_amount", "modified"], order_by="modified desc", limit=8)
	names = labels("DSA Loan Product", [r.loan_product for r in rows], "product_name")
	return [{"id": r.name, "title": r.name, "sub": f"{names.get(r.loan_product) or r.loan_product} - {r.status}", "badge": f"{_age(ctx, r.modified)}d ago", "route": ["Form", APP, r.name]} for r in rows]


@lst("pending_docs_list", "Applications Awaiting Documents", APP)
def l_pending_docs(ctx):
	rows = lget(ctx, APP, _f(APP, ("status", "in", list(calc.DOC_PHASE)), ("pending_mandatory_documents", ">", 0)), fields=["name", "status", "pending_mandatory_documents", "modified"],
				order_by="modified asc", limit=8)
	return [{"id": r.name, "title": r.name, "sub": f"{r.status} - {r.pending_mandatory_documents} pending", "badge": f"{_age(ctx, r.modified)}d idle", "route": ["Form", APP, r.name]} for r in rows]


@lst("awaiting_credit_list", "Awaiting Credit Decision", APP)
def l_credit(ctx):
	rows = lget(ctx, APP, _f(APP, ("status", "in", list(calc.CREDIT_PHASE))), fields=["name", "loan_product", "status", "modified"], order_by="modified asc", limit=8)
	names = labels("DSA Loan Product", [r.loan_product for r in rows], "product_name")
	return [{"id": r.name, "title": r.name, "sub": f"{names.get(r.loan_product) or r.loan_product} - {r.status}", "badge": f"{_age(ctx, r.modified)}d", "route": ["Form", APP, r.name]} for r in rows]


@lst("queries_list", "Open Lender Queries", LINK)
def l_queries(ctx):
	rows = lget(ctx, LINK, _f(LINK, ("status", "=", "Query Raised")), fields=["name", "lender", "application", "modified"], order_by="modified asc", limit=8)
	names = labels("DSA Lender", [r.lender for r in rows], "lender_name")
	return [{"id": r.name, "title": r.name, "sub": f"{names.get(r.lender) or r.lender} - {r.application}", "badge": f"{_age(ctx, r.modified)}d", "route": ["Form", LINK, r.name]} for r in rows]


@lst("agreements_list", "Agreements Awaiting Legal Verification", AGR)
def l_agreements(ctx):
	rows = lget(ctx, AGR, _f(AGR, ("status", "in", ["Draft", "Executed"])), fields=["name", "lender", "status", "modified"], order_by="modified asc", limit=8)
	names = labels("DSA Lender", [r.lender for r in rows], "lender_name")
	return [{"id": r.name, "title": r.name, "sub": f"{names.get(r.lender) or r.lender} - {r.status}", "badge": f"{_age(ctx, r.modified)}d", "route": ["Form", AGR, r.name]} for r in rows]


@lst("verification_queue", "Verification Queue", DOC)
def l_verif(ctx):
	rows = lget(ctx, DOC, _f(DOC, ("status", "=", "Uploaded")), fields=["name", "application", "document_type", "uploaded_on"], order_by="uploaded_on asc", limit=8)
	return [{"id": r.name, "title": f"{r.document_type}", "sub": r.application, "badge": f"{_age(ctx, r.uploaded_on)}d waiting" if r.uploaded_on else "", "route": ["Form", DOC, r.name]} for r in rows]


@lst("pending_money_list", "Pending Financial Actions", CINV)
def l_money(ctx):
	items = []
	for dt, filt, label in ((CINV, _f(CINV, ("status", "in", ["Pending Approval", "Approved", "Invoice Drafted"])), "Commission invoice"),
							(STMT, _f(STMT, ("docstatus", "=", 0)), "Lender statement (draft)"),
							(FSET, _f(FSET, ("status", "in", ["Pending Approval", "Approved", "Invoiced", "Partially Paid"])), "Franchise settlement")):
		for r in lget(ctx, dt, filt, fields=["name", "modified"] + (["status"] if dt != STMT else []), order_by="modified asc", limit=5):
			items.append({"id": r.name, "title": r.name, "sub": f"{label}{' - ' + r.status if dt != STMT else ''}", "badge": f"{_age(ctx, r.modified)}d", "route": ["Form", dt, r.name]})
	return items[:10]
