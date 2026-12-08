import frappe
from frappe import _
from frappe.model.document import Document

from dsa_loan_management import attribution, workflow


class DSACreditBureauReport(Document):
	def validate(self):
		req = frappe.db.get_value("DSA Credit Bureau Request", self.request, ["application", "status", "consent_obtained"], as_dict=True)
		if not req.consent_obtained:
			frappe.throw(_("Cannot record a report without bureau consent."), frappe.ValidationError)
		if req.status in ("Cancelled", "Failed") and self.is_new():
			frappe.throw(_("Request is {0}.").format(req.status), frappe.ValidationError)
		self.application = req.application
		attribution.sync_scope_from_application(self)
		if not 300 <= int(self.credit_score or 0) <= 900:
			frappe.throw(_("Credit score must be between 300 and 900."), frappe.ValidationError)
		if self.report_file and not self.report_file.startswith("/private/"):
			frappe.throw(_("Credit reports must be private files."), frappe.ValidationError)
		active = [l for l in self.liabilities if l.account_status in ("Active", "Overdue")]
		self.total_outstanding = sum(l.outstanding_amount or 0 for l in active)
		self.monthly_obligations = sum(l.monthly_emi or 0 for l in active)
		if self.liabilities:
			self.total_active_loans = len(active)
			self.overdue_accounts = len([l for l in self.liabilities if l.account_status == "Overdue"])

	def after_insert(self):
		frappe.db.set_value("DSA Credit Bureau Request", self.request, {"status": "Report Received", "report": self.name})
		if frappe.db.get_value("DSA Loan Application", self.application, "status") == "Credit Verification":
			workflow.transition(self.application, "Risk Assessment", "Credit bureau report received")
