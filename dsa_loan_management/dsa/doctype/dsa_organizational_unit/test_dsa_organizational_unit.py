from uuid import uuid4

import frappe
from dsa_loan_management.tests.compat import DSATestCase as FrappeTestCase


class TestDSAOrganizationalUnit(FrappeTestCase):
	def unique_name(self, prefix):
		return f"{prefix} {uuid4().hex}"

	def create_entity(self, status="Active"):
		doc = frappe.get_doc(
			{
				"doctype": "DSA Entity",
				"entity_name": self.unique_name("Test DSA Entity"),
				"entity_type": "DSA",
				"status": status,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def create_unit(self, entity, unit_type="Head Office", **values):
		doc = frappe.get_doc(
			{
				"doctype": "DSA Organizational Unit",
				"unit_name": self.unique_name("Test Unit"),
				"naming_series": "DSA-UNIT-.YYYY.-",
				"entity": entity.name,
				"unit_type": unit_type,
				"status": "Active",
				**values,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def create_contact(self):
		doc = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": self.unique_name("Test Contact"),
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def test_create_head_office(self):
		entity = self.create_entity()
		unit = self.create_unit(entity)
		self.assertEqual(unit.unit_type, "Head Office")
		self.assertTrue(unit.name.startswith("DSA-UNIT-"))

	def test_create_branch(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		branch = self.create_unit(entity, "Branch", parent_unit=head.name)
		self.assertEqual(branch.parent_unit, head.name)

	def test_create_franchise_unit(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		franchise = self.create_unit(entity, "Franchise", parent_unit=head.name)
		self.assertEqual(franchise.unit_type, "Franchise")

	def test_missing_entity(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(frappe._dict(name=self.unique_name("Missing Entity")))

	def test_inactive_entity(self):
		entity = self.create_entity(status="Inactive")
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity)

	def test_entity_cannot_be_changed(self):
		entity = self.create_entity()
		other_entity = self.create_entity()
		unit = self.create_unit(entity)
		unit.entity = other_entity.name
		with self.assertRaisesRegex(
			frappe.ValidationError, "cannot be changed after the organizational unit is created"
		):
			unit.save(ignore_permissions=True)

	def test_invalid_unit_type(self):
		entity = self.create_entity()
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, "Regional Office")

	def test_head_office_with_parent(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, "Head Office", parent_unit=head.name)

	def test_branch_without_parent(self):
		entity = self.create_entity()
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, "Branch")

	def test_parent_belonging_to_another_entity(self):
		entity = self.create_entity()
		other_entity = self.create_entity()
		other_head = self.create_unit(other_entity)
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, "Branch", parent_unit=other_head.name)

	def test_self_parenting(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		branch = self.create_unit(entity, "Branch", parent_unit=head.name)
		branch.parent_unit = branch.name
		with self.assertRaisesRegex(frappe.ValidationError, "A unit cannot be its own parent"):
			branch.save(ignore_permissions=True)

	def test_circular_hierarchy(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		branch = self.create_unit(entity, "Branch", parent_unit=head.name)
		franchise = self.create_unit(entity, "Franchise", parent_unit=branch.name)
		branch.db_set("parent_unit", franchise.name, update_modified=False)
		branch.reload()
		branch.parent_unit = franchise.name
		with self.assertRaises(frappe.ValidationError):
			branch.save(ignore_permissions=True)

	def test_duplicate_unit_name_within_same_parent(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		self.create_unit(entity, "Branch", unit_name="Same Branch", parent_unit=head.name)
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, "Branch", unit_name="Same Branch", parent_unit=head.name)

	def test_valid_contact(self):
		entity = self.create_entity()
		contact = self.create_contact()
		unit = self.create_unit(entity, contact_person=contact.name)
		self.assertEqual(unit.contact_person, contact.name)

	def test_invalid_contact(self):
		entity = self.create_entity()
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, contact_person=self.unique_name("Missing Contact"))

	def test_invalid_email(self):
		entity = self.create_entity()
		with self.assertRaises(frappe.ValidationError):
			self.create_unit(entity, email="not-an-email")

	def test_valid_email(self):
		entity = self.create_entity()
		unit = self.create_unit(entity, email="branch@example.com")
		self.assertEqual(unit.email, "branch@example.com")

	def test_parent_must_be_active(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		head.status = "Inactive"
		head.save(ignore_permissions=True)
		with self.assertRaisesRegex(frappe.ValidationError, "must be Active"):
			self.create_unit(entity, "Branch", parent_unit=head.name)

	def test_prevent_deactivation_with_active_child_units(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		self.create_unit(entity, "Branch", parent_unit=head.name)
		head.status = "Inactive"
		with self.assertRaises(frappe.ValidationError):
			head.save(ignore_permissions=True)

	def test_prevent_deletion_when_referenced_by_child_unit(self):
		entity = self.create_entity()
		head = self.create_unit(entity)
		self.create_unit(entity, "Branch", parent_unit=head.name)
		with self.assertRaisesRegex(
			frappe.ValidationError, "referenced by DSA Organizational Unit"
		):
			head.delete(ignore_permissions=True)
