from uuid import uuid4

import frappe
from erpnext.setup.doctype.employee.test_employee import make_employee
from dsa_loan_management.tests.compat import DSATestCase as FrappeTestCase


class TestDSAUnitMembership(FrappeTestCase):
	def setUp(self):
		super().setUp()
		companies = frappe.get_all("Company", limit_page_length=1, pluck="name")
		if not companies:
			self.skipTest("An ERPNext Company is required for the Employee fixture.")

		self.employee = make_employee(f"dsa-membership-{uuid4().hex}@example.com", companies[0])

	def unique_name(self, prefix):
		return f"{prefix} {uuid4().hex}"

	def create_entity(self, status="Active"):
		entity = frappe.get_doc(
			{
				"doctype": "DSA Entity",
				"entity_name": self.unique_name("Membership Test Entity"),
				"entity_type": "DSA",
				"status": status,
			}
		)
		entity.insert(ignore_permissions=True)
		return entity

	def create_unit(self, entity, status="Active"):
		unit = frappe.get_doc(
			{
				"doctype": "DSA Organizational Unit",
				"unit_name": self.unique_name("Membership Test Unit"),
				"naming_series": "DSA-UNIT-.YYYY.-",
				"entity": entity.name,
				"unit_type": "Head Office",
				"status": status,
			}
		)
		unit.insert(ignore_permissions=True)
		return unit

	def create_membership(self, employee=None, entity=None, unit=None, **values):
		entity = entity or self.create_entity()
		unit = unit or self.create_unit(entity)
		membership = frappe.get_doc(
			{
				"doctype": "DSA Unit Membership",
				"naming_series": "DSA-MEM-.YYYY.-",
				"employee": employee or self.employee,
				"entity": entity.name,
				"organizational_unit": unit.name,
				"membership_role": "Manager",
				**values,
			}
		)
		membership.insert(ignore_permissions=True)
		return membership

	def test_create_membership(self):
		membership = self.create_membership()

		self.assertEqual(membership.status, "Active")
		self.assertEqual(membership.employee, self.employee)
		self.assertFalse(membership.is_primary)

	def test_reject_inactive_employee_for_active_membership(self):
		employee = frappe.get_doc("Employee", self.employee)
		employee.status = "Inactive"
		employee.save(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			self.create_membership()

	def test_reject_inactive_entity_for_active_membership(self):
		entity = self.create_entity()
		unit = self.create_unit(entity)
		entity.status = "Inactive"
		entity.save(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			self.create_membership(entity=entity, unit=unit)

	def test_reject_inactive_unit_for_active_membership(self):
		entity = self.create_entity()
		unit = self.create_unit(entity, status="Inactive")

		with self.assertRaises(frappe.ValidationError):
			self.create_membership(entity=entity, unit=unit)

	def test_reject_unit_from_another_entity(self):
		entity = self.create_entity()
		other_entity = self.create_entity()
		unit = self.create_unit(other_entity)

		with self.assertRaises(frappe.ValidationError):
			self.create_membership(entity=entity, unit=unit)

	def test_reject_end_date_before_start_date(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_membership(start_date="2026-02-01", end_date="2026-01-31")

	def test_reject_duplicate_active_membership(self):
		entity = self.create_entity()
		unit = self.create_unit(entity)
		self.create_membership(entity=entity, unit=unit)

		with self.assertRaises(frappe.ValidationError):
			self.create_membership(entity=entity, unit=unit)

	def test_allow_memberships_in_different_units(self):
		entity = self.create_entity()
		first_unit = self.create_unit(entity)
		second_unit = self.create_unit(entity)

		first = self.create_membership(entity=entity, unit=first_unit)
		second = self.create_membership(entity=entity, unit=second_unit)

		self.assertNotEqual(first.organizational_unit, second.organizational_unit)

	def test_allow_only_one_active_primary_membership(self):
		entity = self.create_entity()
		first_unit = self.create_unit(entity)
		second_unit = self.create_unit(entity)
		self.create_membership(entity=entity, unit=first_unit, is_primary=1)

		with self.assertRaises(frappe.ValidationError):
			self.create_membership(entity=entity, unit=second_unit, is_primary=1)

	def test_allow_new_primary_after_previous_membership_is_inactive(self):
		entity = self.create_entity()
		first_unit = self.create_unit(entity)
		second_unit = self.create_unit(entity)
		first = self.create_membership(entity=entity, unit=first_unit, is_primary=1)
		first.status = "Inactive"
		first.save(ignore_permissions=True)

		second = self.create_membership(entity=entity, unit=second_unit, is_primary=1)

		self.assertEqual(second.status, "Active")

	def test_allow_deactivation_for_inactive_employee_to_preserve_history(self):
		membership = self.create_membership()
		employee = frappe.get_doc("Employee", self.employee)
		employee.status = "Inactive"
		employee.save(ignore_permissions=True)

		membership.status = "Inactive"
		membership.save(ignore_permissions=True)

		self.assertEqual(membership.status, "Inactive")

	def test_prevent_entity_deactivation_while_active_membership_exists(self):
		membership = self.create_membership()
		entity = frappe.get_doc("DSA Entity", membership.entity)
		entity.status = "Inactive"

		with self.assertRaises(frappe.ValidationError):
			entity.save(ignore_permissions=True)

	def test_prevent_unit_deactivation_while_active_membership_exists(self):
		membership = self.create_membership()
		unit = frappe.get_doc("DSA Organizational Unit", membership.organizational_unit)
		unit.status = "Inactive"

		with self.assertRaises(frappe.ValidationError):
			unit.save(ignore_permissions=True)

	def test_membership_identity_cannot_be_changed(self):
		membership = self.create_membership()
		membership.organizational_unit = self.create_unit(self.create_entity()).name

		with self.assertRaisesRegex(frappe.ValidationError, "cannot be changed"):
			membership.save(ignore_permissions=True)
