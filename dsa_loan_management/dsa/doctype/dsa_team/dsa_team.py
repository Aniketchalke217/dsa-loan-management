import frappe
from frappe import _
from frappe.model.document import Document


class DSATeam(Document):
	def validate(self):
		unit = frappe.db.get_value("DSA Organizational Unit", self.organizational_unit, ["entity", "status"], as_dict=True)
		if not unit or unit.entity != self.entity:
			frappe.throw(_("Unit must belong to the team's DSA Entity."), frappe.ValidationError)
		seen = set()
		for m in self.members:
			if m.employee in seen:
				frappe.throw(_("Employee {0} is listed twice.").format(m.employee), frappe.ValidationError)
			seen.add(m.employee)
			if not frappe.db.exists("DSA Unit Membership", {"employee": m.employee, "organizational_unit": self.organizational_unit, "status": "Active"}):
				frappe.throw(_("Employee {0} has no active membership in this unit.").format(m.employee), frappe.ValidationError)
