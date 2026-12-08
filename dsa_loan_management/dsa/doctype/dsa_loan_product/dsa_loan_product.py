import frappe
from frappe import _
from frappe.model.document import Document


class DSALoanProduct(Document):
	def validate(self):
		if self.min_loan_amount and self.max_loan_amount and self.min_loan_amount > self.max_loan_amount:
			frappe.throw(_("Minimum loan amount exceeds maximum."), frappe.ValidationError)
		if self.min_tenure_months and self.max_tenure_months and self.min_tenure_months > self.max_tenure_months:
			frappe.throw(_("Minimum tenure exceeds maximum."), frappe.ValidationError)
		if frappe.db.get_value("DSA Loan Type", self.loan_type, "status") != "Active":
			frappe.throw(_("Loan Type is inactive."), frappe.ValidationError)
