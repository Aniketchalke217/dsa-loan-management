import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class DSACommissionRule(Document):
	def validate(self):
		if (self.value or 0) < 0:
			frappe.throw(_("Value cannot be negative."), frappe.ValidationError)
		if self.calculation_type == "Percentage" and self.value > 100:
			frappe.throw(_("Percentage cannot exceed 100."), frappe.ValidationError)
		if self.rule_type == "Lender Commission" and self.calculation_base != "Disbursed Amount":
			frappe.throw(_("Lender commission is calculated on the disbursed amount."), frappe.ValidationError)
		if self.rule_type != "Lender Commission" and (self.gst_applicable or self.tds_applicable):
			frappe.throw(_("GST / TDS flags apply only to Lender Commission rules."), frappe.ValidationError)
		if self.min_commission and self.max_commission and self.min_commission > self.max_commission:
			frappe.throw(_("Minimum commission exceeds maximum."), frappe.ValidationError)
		if self.valid_from and self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
			frappe.throw(_("Valid To precedes Valid From."), frappe.ValidationError)
		if self.lender_loan_product and self.lender:
			if frappe.db.get_value("DSA Lender Loan Product", self.lender_loan_product, "lender") != self.lender:
				frappe.throw(_("Lender Loan Product does not belong to the selected lender."), frappe.ValidationError)
		if self.rule_type == "Employee Commission" and self.employee_basis == "Fixed Employee" and not self.fixed_employee:
			frappe.throw(_("Select the fixed employee."), frappe.ValidationError)
