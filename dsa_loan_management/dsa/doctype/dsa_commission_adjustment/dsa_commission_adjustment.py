import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from dsa_loan_management import commission


class DSACommissionAdjustment(Document):
	"""Approved (submitted) adjustment/recalculation of a commission. Historic snapshots are never edited; the delta is posted
	to the append-only ledger. Submitting needs DSA Admin/Owner/Accounts Manager (maker-checker)."""

	def validate(self):
		if not flt(self.amount) or not self.reason:
			frappe.throw(_("Amount and reason are required."), frappe.ValidationError)
		com = frappe.db.get_value("DSA Commission", self.commission, "status")
		if com in commission.INACTIVE:
			frappe.throw(_("Commission is inactive."), frappe.ValidationError)

	def before_submit(self):
		if self.owner == frappe.session.user and frappe.session.user != "Administrator":
			frappe.throw(_("Maker-checker: the preparer cannot approve their own adjustment."), frappe.PermissionError)

	def on_submit(self):
		commission.post_adjustment(self.commission, flt(self.amount), self.reason, self.share_row or None)

	def on_cancel(self):
		commission.post_adjustment(self.commission, -flt(self.amount), "Reversal of adjustment " + self.name, self.share_row or None)
