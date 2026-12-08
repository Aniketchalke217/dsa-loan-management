import frappe
from frappe import _
from frappe.model.document import Document


class DSALender(Document):
	def validate(self):
		if sum(1 for c in self.contacts if c.is_primary) > 1:
			frappe.throw(_("Only one primary contact is allowed."), frappe.ValidationError)
		if self.integration_mode == "API" and not self.integration_provider:
			frappe.throw(_("Integration Provider Key is required for API mode."), frappe.ValidationError)
