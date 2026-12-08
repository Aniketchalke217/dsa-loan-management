from uuid import uuid4

import frappe
from dsa_loan_management.tests.compat import DSATestCase as FrappeTestCase


class TestDSAEntity(FrappeTestCase):
	def unique_name(self, prefix):
		return f"{prefix} {uuid4().hex}"

	def create_entity(self, **values):
		doc = frappe.get_doc(
			{
				"doctype": "DSA Entity",
				"entity_name": self.unique_name("Test DSA Entity"),
				"entity_type": "DSA",
				**values,
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def get_available_company(self):
		for company in frappe.get_all("Company", pluck="name"):
			if not frappe.db.exists("DSA Entity", {"company": company}):
				return company

		self.skipTest("No unlinked ERPNext Company is available for this test.")

	def test_create_dsa_entity(self):
		entity = self.create_entity()

		self.assertEqual(entity.entity_type, "DSA")
		self.assertEqual(entity.status, "Active")
		self.assertEqual(entity.naming_series, "DSA-ENT-.YYYY.-")
		self.assertTrue(entity.name.startswith("DSA-ENT-"))

	def test_create_franchise_entity(self):
		entity = self.create_entity(entity_type="Franchise")

		self.assertEqual(entity.entity_type, "Franchise")

	def test_company_is_optional_and_multiple_entities_can_omit_it(self):
		first = self.create_entity()
		second = self.create_entity(entity_type="Franchise")

		self.assertFalse(first.company)
		self.assertFalse(second.company)

	def test_create_entity_linked_to_company(self):
		company = self.get_available_company()
		entity = self.create_entity(company=company)

		self.assertEqual(entity.company, company)

	def test_reject_invalid_entity_type(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_entity(entity_type="Partner")

	def test_reject_invalid_status(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_entity(status="Pending")

	def test_reject_blank_entity_name(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_entity(entity_name="   ")

	def test_reject_nonexistent_linked_records(self):
		with self.assertRaises(frappe.ValidationError):
			self.create_entity(company=self.unique_name("Missing Company"))

		with self.assertRaises(frappe.ValidationError):
			self.create_entity(primary_contact=self.unique_name("Missing Contact"))

	def test_reject_duplicate_company_link(self):
		company = self.get_available_company()
		self.create_entity(company=company)

		with self.assertRaises(frappe.ValidationError):
			self.create_entity(company=company)
