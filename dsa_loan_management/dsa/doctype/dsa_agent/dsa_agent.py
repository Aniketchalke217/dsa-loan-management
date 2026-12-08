import frappe
from frappe import _
from frappe.model.document import Document


class DSAAgent(Document):
	def validate(self):
		if self.organizational_unit and frappe.db.get_value("DSA Organizational Unit", self.organizational_unit, "entity") != self.entity:
			frappe.throw(_("Unit must belong to the agent's DSA Entity."), frappe.ValidationError)
		if self.user:
			clash = frappe.db.get_value("DSA Agent", {"user": self.user, "name": ("!=", self.name or "")}, "name")
			if clash:
				frappe.throw(_("User is already linked to agent {0}.").format(clash), frappe.ValidationError)
