import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from dsa_loan_management import accounting, commission
from dsa_loan_management.files import assert_private
from dsa_loan_management.permissions import assert_role

APPROVE_ROLES = ("Accounts Manager", "DSA Admin", "DSA Owner")


class DSACommissionClawback(Document):
	"""Lender clawback and franchise recovery are separate amounts, separately validated; the franchise amount is NOT assumed equal."""

	def before_save(self):
		accounting.guard_approval_save(self)

	def validate(self):
		self.validate_terms()
		if not self.is_new():
			b = self.get_doc_before_save()
			if b and b.status != self.status and not self.flags.get("dsa_status_ok"):
				frappe.throw(_("Use the clawback actions to change status."), frappe.ValidationError)

	def validate_terms(self):
		c = frappe.db.get_value("DSA Commission", self.commission, ["status", "received_amount", "tds_deducted", "sales_invoice"], as_dict=True)
		if c.status in commission.INACTIVE or not c.sales_invoice:
			frappe.throw(_("Clawback needs an invoiced, live commission."), frappe.ValidationError)
		assert_private(self.evidence, _("Evidence"))
		if flt(self.lender_clawback_amount) <= 0:
			frappe.throw(_("Lender clawback amount must be positive."), frappe.ValidationError)
		if flt(self.lender_clawback_amount) > flt(c.received_amount) + flt(c.tds_deducted) + 0.005:
			frappe.throw(_("Clawback cannot exceed the commission received so far."), frappe.ValidationError)
		if flt(self.franchise_recovery_amount) < 0:
			frappe.throw(_("Franchise recovery cannot be negative."), frappe.ValidationError)
		if flt(self.franchise_recovery_amount):
			row = frappe.db.get_value("DSA Commission Share", {"parent": self.commission, "name": self.franchise_share_row or ""},
									  ["share_type", "amount"], as_dict=True)
			if not row or row.share_type != "Franchise Share":
				frappe.throw(_("Select the Franchise Share row to recover from."), frappe.ValidationError)
			if flt(self.franchise_recovery_amount) > flt(row.amount) + 0.005:
				frappe.throw(_("Franchise recovery exceeds that share."), frappe.ValidationError)

	def _go(self, to, frm):
		if self.status not in frm:
			frappe.throw(_("Action not allowed in status {0}.").format(self.status), frappe.ValidationError)
		self.db_set("status", to)

	@frappe.whitelist()
	def submit_for_approval(self):
		assert_role("Accounts Executive", "DSA Admin", "DSA Owner")
		frappe.has_permission(self.doctype, "write", self, throw=True)
		self._go("Pending Approval", ("Draft",))

	@frappe.whitelist()
	def approve(self, remarks=None):
		assert_role(*APPROVE_ROLES)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		frappe.db.get_value(self.doctype, self.name, "name", for_update=True)
		self.reload()
		if self.status in ("Approved", "Applied") and self.credit_note:
			return self.credit_note
		if self.status != "Pending Approval":
			frappe.throw(_("Submit the clawback for approval first."))
		if self.owner == frappe.session.user and frappe.session.user != "Administrator":
			frappe.throw(_("Maker-checker: the preparer cannot approve."), frappe.PermissionError)
		c = frappe.db.get_value("DSA Commission", self.commission,
			["received_amount", "tds_deducted", "lender"], as_dict=True, for_update=True)
		self.validate_terms()
		if self.lender != c.lender:
			frappe.throw(_("The clawback lender must match the commission."))
		prior = frappe.db.sql("""select lender_reference, lender_clawback_amount, franchise_share_row,
			franchise_recovery_amount from `tabDSA Commission Clawback`
			where commission=%s and status in ('Approved', 'Applied') for update""", self.commission, as_dict=True)
		if any(r.lender_reference == self.lender_reference for r in prior):
			frappe.throw(_("This lender reference has already been approved for the commission."))
		if sum(flt(r.lender_clawback_amount) for r in prior) + flt(self.lender_clawback_amount) > flt(c.received_amount) + flt(c.tds_deducted) + 0.005:
			frappe.throw(_("Total clawbacks exceed the lender receipts."))
		if self.franchise_recovery_amount:
			recovered = sum(flt(r.franchise_recovery_amount) for r in prior if r.franchise_share_row == self.franchise_share_row)
			amount = frappe.db.get_value("DSA Commission Share", self.franchise_share_row, "amount", for_update=True)
			if recovered + flt(self.franchise_recovery_amount) > flt(amount) + 0.005:
				frappe.throw(_("Total recoveries exceed the franchise share."))
		note = accounting.create_credit_note(self.commission, flt(self.lender_clawback_amount), f"Clawback {self.lender_reference}: {self.reason}")
		self.db_set({"status": "Approved", "approved_by": frappe.session.user, "approved_on": now_datetime(),
					 "approval_remarks": remarks, "credit_note": note})
		c = frappe.db.get_value("DSA Commission", self.commission, ["disbursement"], as_dict=True)
		commission._ledger(self.commission, self.clawback_date, "Receivable", "Adjustment", "DSA Lender", self.lender,
						   credit=flt(self.lender_clawback_amount), ref=("DSA Commission Clawback", self.name),
						   remarks=f"Lender clawback {self.lender_reference}", disbursement=c.disbursement)
		if flt(self.franchise_recovery_amount):
			commission._ledger(self.commission, self.clawback_date, "Payable", "Adjustment", "DSA Entity",
							   frappe.db.get_value("DSA Commission Share", self.franchise_share_row, "beneficiary"),
							   debit=flt(self.franchise_recovery_amount), share_row=self.franchise_share_row,
							   ref=("DSA Commission Clawback", self.name), remarks="Franchise recovery approved (pending settlement)", disbursement=c.disbursement)

	@frappe.whitelist()
	def reject(self, remarks):
		assert_role(*APPROVE_ROLES)
		self._go("Rejected", ("Pending Approval",))
		self.db_set("approval_remarks", remarks)
