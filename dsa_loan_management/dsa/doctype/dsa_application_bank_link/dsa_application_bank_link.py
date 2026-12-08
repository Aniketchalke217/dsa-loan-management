import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate

from dsa_loan_management import attribution, checklist, workflow
from dsa_loan_management.lenders import providers

SUBMITTABLE_APP_STATUSES = ("Internally Approved", "Lender Submission", "Rejected", "Sanctioned", "Agreement Processing",
							"Ready for Disbursement", "Partially Disbursed")


class DSAApplicationBankLink(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		workflow.guard_direct_status_edit(self)
		llp = frappe.db.get_value("DSA Lender Loan Product", self.lender_loan_product, ["lender", "status"], as_dict=True)
		if not llp or llp.lender != self.lender:
			frappe.throw(_("Lender Loan Product does not belong to the selected lender."), frappe.ValidationError)
		self.validate_lender_relationships()
		if self.is_new() and llp.status != "Active":
			frappe.throw(_("Lender Loan Product is inactive."), frappe.ValidationError)
		if self.is_new() and frappe.db.get_value("DSA Lender", self.lender, "status") != "Active":
			frappe.throw(_("Lender is inactive."), frappe.ValidationError)
		dup = frappe.db.get_value("DSA Application Bank Link", {
			"application": self.application, "lender_loan_product": self.lender_loan_product,
			"status": ("not in", ("Rejected", "Withdrawn")), "name": ("!=", self.name or "")}, "name")
		if dup:
			frappe.throw(_("An active submission {0} already exists for this lender product.").format(dup), frappe.ValidationError)
		if not self.is_new():
			for row in self.queries:
				if row.status == "Responded" and not row.response:
					frappe.throw(_("A response is required."), frappe.ValidationError)

	def validate_lender_relationships(self):
		"""Lender, product, scheme and branch consistency, enforced on the server."""
		p = frappe.db.get_value("DSA Lender Loan Product", self.lender_loan_product,
								["loan_product", "min_loan_amount", "max_loan_amount", "valid_from", "valid_to", "scheme_name"], as_dict=True)
		app = frappe.db.get_value("DSA Loan Application", self.application, ["loan_product", "requested_amount"], as_dict=True)
		if p.loan_product != app.loan_product:
			frappe.throw(_("Lender product {0} is for a different loan product than the application.").format(self.lender_loan_product),
						 frappe.ValidationError)
		if self.is_new():
			if p.valid_from and getdate(p.valid_from) > getdate(nowdate()) or p.valid_to and getdate(p.valid_to) < getdate(nowdate()):
				frappe.throw(_("Lender product is not valid today."), frappe.ValidationError)
			if not self.requested_amount:
				self.requested_amount = app.requested_amount
		if (self.requested_amount or 0) <= 0 or self.requested_amount > app.requested_amount + 0.005:
			frappe.throw(_("Requested amount must be positive and not exceed the application amount."), frappe.ValidationError)
		if p.min_loan_amount and self.requested_amount < p.min_loan_amount or p.max_loan_amount and self.requested_amount > p.max_loan_amount:
			frappe.throw(_("Requested amount is outside the lender product limits."), frappe.ValidationError)
		if self.lender_branch:
			ok = frappe.db.exists("DSA Lender Branch", {"parent": self.lender, "branch_name": self.lender_branch, "is_active": 1})
			if not ok:
				frappe.throw(_("{0} is not an active branch of {1}.").format(self.lender_branch, self.lender), frappe.ValidationError)

	def after_insert(self):
		checklist.generate_submission_checklist(self.name)

	# ---- actions -------------------------------------------------------------------------------------------
	def _guard(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)

	@frappe.whitelist()
	def submit_to_lender(self, lender_reference=None):
		self._guard()
		app = frappe.db.get_value("DSA Loan Application", self.application, ["status", "internal_approval_status"], as_dict=True)
		if app.internal_approval_status != "Approved" or app.status not in SUBMITTABLE_APP_STATUSES:
			frappe.throw(_("Application needs internal DSA approval before lender submission."), frappe.ValidationError)
		checklist.generate_submission_checklist(self.name)  # picks up newly effective lender rules
		missing = checklist.lender_documents_ready(self.name)
		pending = frappe.db.get_value("DSA Loan Application", self.application, "pending_mandatory_documents")
		if missing or pending:
			frappe.throw(_("Mandatory documents not verified: {0}").format(", ".join(missing) or _("{0} application-level pending").format(pending)),
						 frappe.ValidationError)
		provider = providers.get_provider(self.lender)
		ref, mode = lender_reference, "Manual"
		if provider:
			mode = "API"
			ref = provider.submit_application(self, frappe.get_doc("DSA Loan Application", self.application)).get("lender_reference")
		workflow.transition_link(self.name, "Submitted", {"submission_date": nowdate(), "submitted_by": frappe.session.user,
														   "lender_reference": ref or self.lender_reference, "submission_mode": mode})
		return "Submitted"

	@frappe.whitelist()
	def raise_query(self, query, due_in_days=3):
		self._guard()
		if self.status not in ("Submitted", "Under Review", "Query Raised"):
			frappe.throw(_("Queries can be raised only on active submissions."), frappe.ValidationError)
		self.append("queries", {"raised_on": nowdate(), "query": query, "due_date": add_days(nowdate(), int(due_in_days)), "status": "Open"})
		self.flags.dsa_status_ok = True
		self.save()
		if self.status != "Query Raised":
			workflow.transition_link(self.name, "Query Raised")
		return "Query Raised"

	@frappe.whitelist()
	def respond_query(self, row_name, response):
		self._guard()
		row = next((r for r in self.queries if r.name == row_name), None)
		if not row or row.status != "Open":
			frappe.throw(_("Open query not found."), frappe.ValidationError)
		row.update({"response": response, "status": "Responded", "responded_on": nowdate(), "responded_by": frappe.session.user})
		self.save()
		if not any(r.status == "Open" for r in self.queries) and self.status == "Query Raised":
			workflow.transition_link(self.name, "Under Review")
		return "Responded"

	@frappe.whitelist()
	def mark_under_review(self):
		self._guard()
		workflow.transition_link(self.name, "Under Review")

	@frappe.whitelist()
	def record_rejection(self, reason):
		self._guard()
		if not reason:
			frappe.throw(_("Rejection reason is required."), frappe.ValidationError)
		workflow.transition_link(self.name, "Rejected", {"rejection_reason": reason})

	@frappe.whitelist()
	def withdraw(self, reason=None):
		self._guard()
		workflow.transition_link(self.name, "Withdrawn", {"rejection_reason": reason})
