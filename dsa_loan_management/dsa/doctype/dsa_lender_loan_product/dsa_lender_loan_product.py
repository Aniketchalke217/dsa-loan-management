import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class DSALenderLoanProduct(Document):
	def validate(self):
		for lo, hi, label in (("min_loan_amount", "max_loan_amount", "loan amount"), ("min_tenure_months", "max_tenure_months", "tenure"),
							  ("interest_rate_min", "interest_rate_max", "interest rate")):
			if self.get(lo) and self.get(hi) and self.get(lo) > self.get(hi):
				frappe.throw(_("Minimum {0} exceeds maximum.").format(label), frappe.ValidationError)
		if self.valid_from and self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
			frappe.throw(_("Valid To precedes Valid From."), frappe.ValidationError)
		dup = frappe.db.get_value("DSA Lender Loan Product", {"lender": self.lender, "loan_product": self.loan_product,
								  "scheme_name": self.scheme_name or "", "name": ("!=", self.name or "")}, "name")
		if dup:
			frappe.throw(_("{0} already maps this lender, product and scheme.").format(dup), frappe.ValidationError)
		for r in self.eligibility:
			if r.min_age and r.max_age and r.min_age > r.max_age:
				frappe.throw(_("Min age exceeds max age in eligibility row {0}.").format(r.idx), frappe.ValidationError)
