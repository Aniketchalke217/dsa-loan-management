import frappe
from frappe import _
from frappe.model.document import Document

PROTECTED_LINK_FIELDS = {
	"DSA Organizational Unit": ("business_owner", "operating_entity"),
	"CRM Lead": (
		"dsa_origin_business_owner",
		"dsa_origin_operating_entity",
		"dsa_lead_generating_entity",
	),
	"CRM Deal": (
		"dsa_origin_business_owner",
		"dsa_origin_operating_entity",
		"dsa_lead_generating_entity",
	),
	"Loan Application": (
		"dsa_origin_business_owner",
		"dsa_origin_operating_entity",
		"dsa_lead_generating_entity",
	),
	"DSA Commission": (
		"business_owner",
		"operating_entity",
		"commission_receiver_entity",
	),
}

PROTECTED_DYNAMIC_LINK_FIELDS = {
	"Loan Application": ("commission_receiver_type", "commission_receiver"),
	"DSA Commission": ("commission_receiver_type", "commission_receiver"),
}


class DSAEntity(Document):
	def validate(self):
		self.validate_entity_name()
		self.validate_entity_type()
		self.validate_status()
		self.validate_linked_records()
		self.validate_company_uniqueness()
		self.validate_deactivation()

	def validate_entity_name(self):
		if not self.entity_name or not self.entity_name.strip():
			frappe.throw(_("Entity Name is required."), frappe.ValidationError)

		self.entity_name = self.entity_name.strip()

	def validate_entity_type(self):
		if self.entity_type not in {"DSA", "Franchise"}:
			frappe.throw(
				_("Entity Type must be either DSA or Franchise."),
				frappe.ValidationError,
			)

	def validate_status(self):
		if self.status not in {"Active", "Inactive"}:
			frappe.throw(
				_("Status must be either Active or Inactive."),
				frappe.ValidationError,
			)

	def validate_linked_records(self):
		if self.company and not frappe.db.exists("Company", self.company):
			frappe.throw(
				_("Company {0} does not exist.").format(frappe.bold(self.company)),
				frappe.ValidationError,
			)

		if self.primary_contact and not frappe.db.exists("Contact", self.primary_contact):
			frappe.throw(
				_("Contact {0} does not exist.").format(frappe.bold(self.primary_contact)),
				frappe.ValidationError,
			)

	def validate_company_uniqueness(self):
		if not self.company:
			return

		existing_entity = frappe.db.get_value("DSA Entity", {"company": self.company}, "name")
		if existing_entity and existing_entity != self.name:
			frappe.throw(
				_("Company {0} is already linked to DSA Entity {1}.").format(
					frappe.bold(self.company),
					frappe.bold(existing_entity),
				),
				frappe.ValidationError,
			)

	def validate_deactivation(self):
		if self.is_new() or self.status != "Inactive":
			return

		previous = self.get_doc_before_save()
		if not previous or previous.status != "Active":
			return

		if _has_protected_references(self.name, active_only=True):
			frappe.throw(
				_("This entity cannot be deactivated while active organizational or business records reference it."),
				frappe.ValidationError,
			)

	def on_trash(self):
		if _has_protected_references(self.name):
			frappe.throw(
				_("This entity cannot be deleted while organizational or business records reference it."),
				frappe.ValidationError,
			)


def _has_protected_references(entity_name, active_only=False):
	for doctype, fieldnames in PROTECTED_LINK_FIELDS.items():
		if not frappe.db.exists("DocType", doctype):
			continue

		meta = frappe.get_meta(doctype)
		filters = {}
		if active_only and doctype == "DSA Organizational Unit" and meta.has_field("status"):
			filters["status"] = "Active"

		for fieldname in fieldnames:
			if meta.has_field(fieldname) and frappe.db.exists(
				doctype, {fieldname: entity_name, **filters}
			):
				return True

		dynamic_fields = PROTECTED_DYNAMIC_LINK_FIELDS.get(doctype)
		if dynamic_fields:
			doctype_field, value_field = dynamic_fields
			if meta.has_field(doctype_field) and meta.has_field(value_field):
				dynamic_filters = {doctype_field: "DSA Entity", value_field: entity_name}
				if frappe.db.exists(doctype, dynamic_filters):
					return True

	if _has_membership_references(entity_name, active_only=active_only):
		return True

	return False


def _has_membership_references(entity_name, active_only=False):
	unit_doctype = "DSA Organizational Unit"
	membership_doctype = "DSA Unit Membership"
	if (
		not frappe.db.exists("DocType", unit_doctype)
		or not frappe.db.exists("DocType", membership_doctype)
		or not frappe.db.table_exists(unit_doctype)
		or not frappe.db.table_exists(membership_doctype)
	):
		return False

	unit_meta = frappe.get_meta(unit_doctype)
	membership_meta = frappe.get_meta(membership_doctype)
	if membership_meta.has_field("entity"):
		membership_filters = {"entity": entity_name}
		if active_only and membership_meta.has_field("status"):
			membership_filters["status"] = "Active"
		if frappe.db.exists(membership_doctype, membership_filters):
			return True

	if not unit_meta.has_field("business_owner") or not unit_meta.has_field("operating_entity"):
		return False
	if not membership_meta.has_field("organizational_unit"):
		return False

	unit_filters = {}
	if active_only and unit_meta.has_field("status"):
		unit_filters["status"] = "Active"

	unit_names = set()
	for fieldname in ("business_owner", "operating_entity"):
		unit_names.update(
			frappe.get_all(
				unit_doctype,
				filters={fieldname: entity_name, **unit_filters},
				pluck="name",
			)
		)

	if not unit_names:
		return False

	membership_filters = {"organizational_unit": ("in", list(unit_names))}
	if active_only and membership_meta.has_field("status"):
		membership_filters["status"] = "Active"

	return bool(frappe.db.exists(membership_doctype, membership_filters))
