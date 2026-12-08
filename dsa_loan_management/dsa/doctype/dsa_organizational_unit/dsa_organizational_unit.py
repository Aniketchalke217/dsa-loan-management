import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import validate_email_address


REFERENCE_FIELDS = {
	"DSA Organizational Unit": ("parent_unit",),
	"DSA Unit Membership": ("organizational_unit",),
}


class DSAOrganizationalUnit(Document):
	def validate(self):
		self.validate_unit_name()
		self.validate_status()
		self.validate_unit_type()
		self.validate_entity()
		self.validate_entity_is_unchanged()
		self.validate_business_model()
		self.validate_parent()
		self.validate_duplicate_name()
		self.validate_contact()
		self.validate_email()
		self.validate_deactivation()

	def validate_unit_name(self):
		if not self.unit_name or not self.unit_name.strip():
			frappe.throw(_("Unit Name is required."), frappe.ValidationError)
		self.unit_name = self.unit_name.strip()

	def validate_status(self):
		if self.status not in {"Active", "Inactive"}:
			frappe.throw(
				_("Status must be either Active or Inactive."),
				frappe.ValidationError,
			)

	def validate_unit_type(self):
		if self.unit_type not in {"Head Office", "Branch", "Franchise"}:
			frappe.throw(
				_("Unit Type must be Head Office, Branch, or Franchise."),
				frappe.ValidationError,
			)

	def validate_entity(self):
		if not self.entity:
			frappe.throw(_("DSA Entity is required."), frappe.ValidationError)

		entity_status = frappe.db.get_value("DSA Entity", self.entity, "status")
		if not entity_status:
			frappe.throw(
				_("DSA Entity {0} does not exist.").format(frappe.bold(self.entity)),
				frappe.ValidationError,
			)
		if entity_status != "Active":
			frappe.throw(
				_("DSA Entity {0} is Inactive.").format(frappe.bold(self.entity)),
				frappe.ValidationError,
			)

	def validate_entity_is_unchanged(self):
		if self.is_new():
			return
		previous = self.get_doc_before_save()
		if previous and previous.entity != self.entity:
			frappe.throw(
				_("The DSA Entity cannot be changed after the organizational unit is created."),
				frappe.ValidationError,
			)

	def validate_business_model(self):
		"""Business model rules (only enforced when owner / operator are set explicitly)."""
		owner = self.business_owner or self.entity
		operator = self.operating_entity or self.entity
		types = {e: frappe.db.get_value("DSA Entity", e, "entity_type") for e in {owner, operator} if e}
		if not self.business_owner and not self.operating_entity:
			return
		o, p = types.get(owner), types.get(operator)
		if o == "DSA" and p == "DSA":
			model = "DSA Owned & DSA Operated"
		elif o == "DSA" and p == "Franchise":
			model = "DSA Owned & Franchise Operated"
		elif o == "Franchise" and p == "Franchise" and owner == operator:
			model = "Franchise Owned & Franchise Operated"
		else:
			frappe.throw(_("Invalid combination of Business Owner and Operating Entity."), frappe.ValidationError)
		if self.business_model and self.business_model != model:
			frappe.throw(_("Business Model {0} does not match the owner/operator ({1}).").format(self.business_model, model),
						 frappe.ValidationError)
		self.business_model = model
		if self.entity not in (owner, operator):
			frappe.throw(_("The unit's DSA Entity must be its business owner or operating entity."), frappe.ValidationError)

	def validate_parent(self):
		if self.unit_type == "Head Office":
			if self.parent_unit:
				frappe.throw(
					_("A Head Office must not have a parent unit."),
					frappe.ValidationError,
				)
			return

		if not self.parent_unit:
			frappe.throw(
				_("{0} units must have a parent unit.").format(self.unit_type),
				frappe.ValidationError,
			)

		if self.parent_unit == self.name:
			frappe.throw(_("A unit cannot be its own parent."), frappe.ValidationError)

		if not frappe.db.exists("DSA Organizational Unit", self.parent_unit):
			frappe.throw(
				_("Parent Unit {0} does not exist.").format(frappe.bold(self.parent_unit)),
				frappe.ValidationError,
			)

		parent_status = frappe.db.get_value(
			"DSA Organizational Unit", self.parent_unit, "status"
		)
		if parent_status != "Active":
			frappe.throw(
				_("Parent Unit {0} must be Active.").format(frappe.bold(self.parent_unit)),
				frappe.ValidationError,
			)

		parent_entity = frappe.db.get_value(
			"DSA Organizational Unit", self.parent_unit, "entity"
		)
		if parent_entity != self.entity:
			frappe.throw(
				_("Parent Unit must belong to the same DSA Entity."),
				frappe.ValidationError,
			)

		self.validate_no_circular_hierarchy()

	def validate_no_circular_hierarchy(self):
		current = self.parent_unit
		visited = set()
		while current:
			if current == self.name:
				frappe.throw(
					_("Circular parent-child relationships are not allowed."),
					frappe.ValidationError,
				)
			if current in visited:
				frappe.throw(
					_("Circular parent-child relationships are not allowed."),
					frappe.ValidationError,
				)
			visited.add(current)
			current = frappe.db.get_value(
				"DSA Organizational Unit", current, "parent_unit"
			)

	def validate_duplicate_name(self):
		filters = {
			"entity": self.entity,
			"unit_name": self.unit_name,
			"parent_unit": self.parent_unit or None,
		}
		existing = frappe.db.get_value(
			"DSA Organizational Unit",
			filters,
			"name",
		)
		if existing and existing != self.name:
			frappe.throw(
				_("A unit with the name {0} already exists under the same parent and entity.").format(
					frappe.bold(self.unit_name)
				),
				frappe.ValidationError,
			)

	def validate_contact(self):
		if self.contact_person and not frappe.db.exists("Contact", self.contact_person):
			frappe.throw(
				_("Contact {0} does not exist.").format(frappe.bold(self.contact_person)),
				frappe.ValidationError,
			)

	def validate_email(self):
		if self.email:
			try:
				validate_email_address(self.email, throw=True)
			except frappe.InvalidEmailAddressError:
				frappe.throw(
					_("Invalid Email Address: {0}").format(self.email),
					frappe.ValidationError,
				)

	def validate_deactivation(self):
		if self.is_new() or self.status != "Inactive":
			return

		previous = self.get_doc_before_save()
		if not previous or previous.status != "Active":
			return

		active_child = frappe.db.exists(
			"DSA Organizational Unit",
			{"parent_unit": self.name, "status": "Active"},
		)
		if active_child:
			frappe.throw(
				_("This unit cannot be deactivated while active child units exist."),
				frappe.ValidationError,
			)

		membership_doctype = "DSA Unit Membership"
		if frappe.db.exists("DocType", membership_doctype) and frappe.db.table_exists(
			membership_doctype
		):
			active_membership = frappe.db.exists(
				membership_doctype,
				{"organizational_unit": self.name, "status": "Active"},
			)
			if active_membership:
				frappe.throw(
					_("This unit cannot be deactivated while active memberships exist."),
					frappe.ValidationError,
				)

	def on_trash(self):
		references = _has_references(self.name)
		if references:
			frappe.throw(
				_("This organizational unit cannot be deleted because it is referenced by {0}.").format(
					frappe.bold(references)
				),
				frappe.ValidationError,
			)


def _has_references(unit_name):
	for doctype, fieldnames in REFERENCE_FIELDS.items():
		if not frappe.db.exists("DocType", doctype) or not frappe.db.table_exists(doctype):
			continue

		meta = frappe.get_meta(doctype)
		for fieldname in fieldnames:
			if meta.has_field(fieldname) and frappe.db.exists(
				doctype, {fieldname: unit_name}
			):
				return doctype

	return None
