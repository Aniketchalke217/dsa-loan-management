import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from dsa_loan_management import attribution, workflow
from dsa_loan_management.utils import finance


class DSARiskAssessment(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		app = frappe.db.get_value("DSA Loan Application", self.application, ["status", "property_value"], as_dict=True)
		if app.status not in ("Risk Assessment", "Internally Rejected", "Internally Approved") and self.docstatus == 0:
			frappe.throw(_("Application must be in Risk Assessment (currently {0}).").format(app.status), frappe.ValidationError)
		self.assessed_by = self.assessed_by or frappe.session.user
		self.calculate()

	def calculate(self):
		app = frappe.get_doc("DSA Loan Application", self.application)
		report = self.credit_report or frappe.db.get_value(
			"DSA Credit Bureau Report", {"application": self.application}, "name", order_by="report_date desc")
		self.credit_report = report
		rep = report and frappe.db.get_value("DSA Credit Bureau Report", report,
											 ["credit_score", "monthly_obligations", "overdue_accounts"], as_dict=True)
		self.credit_score = rep.credit_score if rep else 0
		declared = sum(r.existing_monthly_emi or 0 for t in (app.applicants, app.co_applicants) for r in t)
		self.existing_obligations = max(declared, rep.monthly_obligations if rep else 0)
		self.proposed_emi = finance.calc_emi(app.requested_amount, self.assumed_interest_rate, app.tenure_months)
		self.foir = finance.calc_ratio_pct((self.existing_obligations or 0) + self.proposed_emi, self.verified_monthly_income)
		self.ltv = finance.calc_ratio_pct(app.requested_amount, app.property_value) if app.property_value else 0
		s = frappe.get_cached_doc("DSA Settings")
		thresholds = {"max_foir": s.risk_max_foir, "max_ltv": s.risk_max_ltv, "min_credit_score": s.risk_min_credit_score,
					  "low_max": s.risk_low_max_score, "medium_max": s.risk_medium_max_score, "high_max": s.risk_high_max_score}
		self.risk_score, self.risk_category, self.eligibility_result, _r = finance.score_risk(
			self.credit_score, self.foir, self.ltv, self.cheque_bounces_6m, rep.overdue_accounts if rep else 0,
			self.income_verified, self.employment_verified, {k: v for k, v in thresholds.items() if v})

	def before_submit(self):
		if not frappe.has_permission(self.doctype, "submit", self):
			frappe.throw(_("Only authorised credit approvers can submit."), frappe.PermissionError)
		if frappe.db.get_value("DSA Loan Application", self.application, "status", for_update=True) != "Risk Assessment":
			frappe.throw(_("Reopen Risk Assessment before submitting a new decision."))
		if self.internal_decision == "Approved":
			if self.eligibility_result == "Not Eligible":
				frappe.throw(_("Application is Not Eligible per risk model; it cannot be approved. Reject or refer back."),
							 frappe.ValidationError)
			if not (self.income_verified and self.employment_verified):
				frappe.throw(_("Income and employment must be verified before approval."), frappe.ValidationError)
			if not self.credit_report:
				frappe.throw(_("A credit bureau report is required before approval."), frappe.ValidationError)
		other = frappe.db.get_value("DSA Risk Assessment", {"application": self.application, "docstatus": 1,
									"internal_decision": "Approved", "name": ("!=", self.name)}, "name", for_update=True)
		if other:
			frappe.throw(_("A final decision {0} already exists. Cancel it first.").format(other), frappe.ValidationError)

	def on_submit(self):
		d = self.internal_decision
		extra = {"internal_approver": frappe.session.user, "internal_approval_date": now_datetime(),
				 "internal_decision_reason": self.decision_reason or self.conditions}
		if d == "Approved":
			workflow.transition(self.application, "Internally Approved", "Internal approval", extra={**extra, "internal_approval_status": "Approved"})
		elif d == "Rejected":
			workflow.transition(self.application, "Internally Rejected", self.decision_reason, extra={**extra, "internal_approval_status": "Rejected"})
		else:
			workflow.transition(self.application, "Document Collection", "Referred back: " + (self.decision_reason or ""),
								extra={"internal_approval_status": "Pending"})

	def before_cancel(self):
		status = frappe.db.get_value("DSA Loan Application", self.application, "status", for_update=True)
		if status in ("Lender Submission", "Sanctioned", "Agreement Processing", "Ready for Disbursement",
					  "Partially Disbursed", "Disbursed", "Closed"):
			frappe.throw(_("Cannot cancel an assessment after lender submission has started."), frappe.ValidationError)
		if status == "On Hold":
			frappe.throw(_("Resume the application before cancelling an assessment."))
		if status in ("Internally Approved", "Internally Rejected"):
			if self.internal_decision != status.removeprefix("Internally "):
				frappe.throw(_("This assessment is not the current decision."))
			current = frappe.db.get_value("DSA Risk Assessment", {"application": self.application, "docstatus": 1},
										  "name", order_by="modified desc", for_update=True)
			if current != self.name:
				frappe.throw(_("A newer decision exists."))
			workflow.transition(self.application, "Risk Assessment", "Assessment cancelled",
								extra={"internal_approval_status": "Pending"})
