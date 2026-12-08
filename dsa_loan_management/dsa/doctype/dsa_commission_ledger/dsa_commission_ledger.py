import frappe
from frappe import _
from frappe.model.document import Document


class DSACommissionLedger(Document):
	"""Append-only ledger: rows are created by the commission engine and can never be edited or deleted."""

	def validate(self):
		if not self.is_new():
			frappe.throw(_("Commission ledger entries are immutable."), frappe.ValidationError)
		if (self.debit or 0) < 0 or (self.credit or 0) < 0 or ((self.debit or 0) and (self.credit or 0)):
			frappe.throw(_("A ledger row has either a debit or a credit, both non-negative."), frappe.ValidationError)

	def on_trash(self):
		frappe.throw(_("Commission ledger entries cannot be deleted."), frappe.ValidationError)
