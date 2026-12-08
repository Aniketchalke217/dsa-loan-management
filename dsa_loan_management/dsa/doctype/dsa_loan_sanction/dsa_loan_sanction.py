import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from dsa_loan_management import attribution, workflow
from dsa_loan_management.files import assert_private
from dsa_loan_management.utils import finance


class DSALoanSanction(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		link = frappe.db.get_value("DSA Application Bank Link", self.bank_link,
								   ["status", "submission_date", "lender_loan_product", "sanction"], as_dict=True)
		if self.docstatus == 0 and link.status not in ("Submitted", "Under Review", "Query Raised"):
			frappe.throw(_("Sanction can be recorded only against a submitted lender application (status: {0}).").format(link.status),
						 frappe.ValidationError)
		if self.sanction_date and link.submission_date and getdate(self.sanction_date) < getdate(link.submission_date):
			frappe.throw(_("Sanction date cannot precede the submission date."), frappe.ValidationError)
		if self.valid_till and getdate(self.valid_till) < getdate(self.sanction_date):
			frappe.throw(_("Valid Till cannot precede Sanction Date."), frappe.ValidationError)
		if link.lender_loan_product and self.lender and frappe.db.get_value("DSA Application Bank Link", self.bank_link, "lender") != self.lender:
			frappe.throw(_("Lender does not match the lender submission."), frappe.ValidationError)
		if self.sanctioned_amount <= 0 or self.tenure_months <= 0 or self.interest_rate < 0:
			frappe.throw(_("Sanctioned amount, tenure and rate must be valid."), frappe.ValidationError)
		llp = frappe.db.get_value("DSA Lender Loan Product", link.lender_loan_product, ["max_loan_amount", "max_tenure_months"], as_dict=True)
		if llp.max_loan_amount and self.sanctioned_amount > llp.max_loan_amount:
			frappe.throw(_("Sanctioned amount exceeds the lender product maximum."), frappe.ValidationError)
		assert_private(self.sanction_letter, _("Sanction letter"))
		self.emi = finance.calc_emi(self.sanctioned_amount, self.interest_rate, self.tenure_months)
		self.total_charges = (self.processing_fee or 0) + sum(c.amount or 0 for c in self.other_charges)
		self.pending_amount = (self.sanctioned_amount or 0) - (self.disbursed_amount or 0)

	def before_submit(self):
		other = frappe.db.get_value("DSA Loan Sanction", {"bank_link": self.bank_link, "docstatus": 1,
									"status": ("in", ("Active", "Accepted")), "name": ("!=", self.name)}, "name")
		if other:
			frappe.throw(_("Active sanction {0} already exists for this lender submission.").format(other), frappe.ValidationError)

	def on_submit(self):
		workflow.transition_link(self.bank_link, "Sanctioned", {"sanction": self.name, "sanctioned_amount": self.sanctioned_amount})

	def on_cancel(self):
		child = frappe.db.get_value("DSA Loan Agreement", {"sanction": self.name, "status": ("!=", "Cancelled")}, "name") or \
			frappe.db.get_value("DSA Loan Disbursement", {"sanction": self.name, "docstatus": 1}, "name")
		if child:
			frappe.throw(_("Cannot cancel: dependent document {0} exists.").format(child), frappe.ValidationError)
		self.db_set("status", "Cancelled")
		frappe.db.set_value("DSA Application Bank Link", self.bank_link, {"sanction": None, "sanctioned_amount": 0, "status": "Under Review"})
		workflow.refresh_application(self.application)
