import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


MEMBERSHIP_ROLES = (
	"Owner",
	"Admin",
	"Manager",
	"Sales Executive",
	"Document Executive",
	"Loan Processing Executive",
	"Other",
	"Franchise Owner",
	"Franchise Manager",
	"Branch Manager",
	"Sales Manager",
	"Telecaller",
	"Verification Executive",
	"Credit Manager",
	"Credit Analyst",
	"Relationship Manager",
	"Legal Executive",
	"Technical Executive",
	"Accounts Executive",
	"Agent",
)


class DSAUnitMembership(Document):
	def validate(self):
		self.validate_status()
		self.validate_membership_role()
		self.validate_identity_is_unchanged()
		self.validate_employee()
		self.validate_entity_and_unit()
		self.validate_dates()
		self.validate_active_membership()

	def validate_status(self):
		if self.status not in {"Active", "Inactive"}:
			frappe.throw(
				_("Status must be either Active or Inactive."),
				frappe.ValidationError,
			)

	def validate_membership_role(self):
		if self.membership_role and self.membership_role not in MEMBERSHIP_ROLES:
			frappe.throw(
				_("Membership Role must be one of the available organizational roles."),
				frappe.ValidationError,
			)

	def validate_identity_is_unchanged(self):
		if self.is_new():
			return

		previous = self.get_doc_before_save()
		if previous and any(
			previous.get(fieldname) != self.get(fieldname)
			for fieldname in ("employee", "entity", "organizational_unit")
		):
			frappe.throw(
				_("Employee, DSA Entity, and Organizational Unit cannot be changed after membership creation."),
				frappe.ValidationError,
			)

	def validate_employee(self):
		if not self.employee:
			frappe.throw(_("Employee is required."), frappe.ValidationError)

		employee_status = frappe.db.get_value("Employee", self.employee, "status")
		if employee_status is None:
			frappe.throw(
				_("Employee {0} does not exist.").format(frappe.bold(self.employee)),
				frappe.ValidationError,
			)
		if self.status == "Active" and employee_status != "Active":
			frappe.throw(
				_("Employee {0} must be Active for an active membership.").format(
					frappe.bold(self.employee)
				),
				frappe.ValidationError,
			)

	def validate_entity_and_unit(self):
		if not self.entity:
			frappe.throw(_("DSA Entity is required."), frappe.ValidationError)

		entity_status = frappe.db.get_value("DSA Entity", self.entity, "status")
		if entity_status is None:
			frappe.throw(
				_("DSA Entity {0} does not exist.").format(frappe.bold(self.entity)),
				frappe.ValidationError,
			)
		if self.status == "Active" and entity_status != "Active":
			frappe.throw(
				_("DSA Entity {0} must be Active for an active membership.").format(
					frappe.bold(self.entity)
				),
				frappe.ValidationError,
			)

		if not self.organizational_unit:
			frappe.throw(_("Organizational Unit is required."), frappe.ValidationError)

		unit = frappe.db.get_value(
			"DSA Organizational Unit",
			self.organizational_unit,
			["entity", "status"],
			as_dict=True,
		)
		if not unit:
			frappe.throw(
				_("Organizational Unit {0} does not exist.").format(
					frappe.bold(self.organizational_unit)
				),
				frappe.ValidationError,
			)
		if unit.entity != self.entity:
			frappe.throw(
				_("Organizational Unit must belong to the selected DSA Entity."),
				frappe.ValidationError,
			)
		if self.status == "Active" and unit.status != "Active":
			frappe.throw(
				_("Organizational Unit {0} must be Active for an active membership.").format(
					frappe.bold(self.organizational_unit)
				),
				frappe.ValidationError,
			)

	def validate_dates(self):
		if self.start_date and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(
				_("End Date cannot be earlier than Start Date."),
				frappe.ValidationError,
			)

	def validate_active_membership(self):
		if self.status != "Active":
			return

		existing_membership = frappe.db.get_value(
			"DSA Unit Membership",
			{
				"employee": self.employee,
				"organizational_unit": self.organizational_unit,
				"status": "Active",
			},
			"name",
		)
		if existing_membership and existing_membership != self.name:
			frappe.throw(
				_("This Employee already has an active membership in this Organizational Unit."),
				frappe.ValidationError,
			)

		if not self.is_primary:
			return

		existing_primary = frappe.db.get_value(
			"DSA Unit Membership",
			{"employee": self.employee, "status": "Active", "is_primary": 1},
			"name",
		)
		if existing_primary and existing_primary != self.name:
			frappe.throw(
				_("An Employee can have only one active primary membership."),
				frappe.ValidationError,
			)
