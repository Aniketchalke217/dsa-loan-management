"""Isolation tests (need a Frappe site)."""
import frappe

from dsa_loan_management import permissions
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


class TestIsolation(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.e1, self.e2 = fx.make_entity(), fx.make_entity()
		self.u1, self.u2 = fx.make_unit(self.e1), fx.make_unit(self.e2)
		self.b1 = fx.make_unit(self.e1, "Branch", self.u1)
		self.b1b = fx.make_unit(self.e1, "Branch", self.u1)
		self.product = fx.make_product()
		self.c1, self.c2 = fx.make_customer(owner=self.e1.name), fx.make_customer(owner=self.e2.name)
		self.app1 = fx.make_application(self.b1, self.e1, self.product, self.c1)
		self.app1b = fx.make_application(self.b1b, self.e1, self.product, self.c1)
		self.app2 = fx.make_application(self.u2, self.e2, self.product, self.c2)
		permissions.frappe.local.__dict__.pop("dsa_scope_cache", None)

	def names(self, user):
		frappe.set_user(user)
		permissions.frappe.local.__dict__.pop("dsa_scope_cache", None)
		try:
			return set(frappe.get_list("DSA Loan Application", pluck="name"))
		finally:
			frappe.set_user("Administrator")

	def test_owner_sees_own_entity_only(self):
		email, _, _ = fx.make_member(self.u1, self.e1, "Owner", ["DSA Owner"])
		self.assertEqual(self.names(email), {self.app1.name, self.app1b.name})

	def test_branch_manager_sees_only_own_branch(self):
		email, _, _ = fx.make_member(self.b1, self.e1, "Manager", ["Branch Manager"])
		self.assertEqual(self.names(email), {self.app1.name})

	def test_sales_executive_sees_only_assigned(self):
		email, emp, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		self.assertEqual(self.names(email), set())
		frappe.db.set_value("DSA Loan Application", self.app1.name, "assigned_employee", emp)
		self.assertEqual(self.names(email), {self.app1.name})

	def test_has_permission_denies_other_entity(self):
		email, _, _ = fx.make_member(self.u1, self.e1, "Owner", ["DSA Owner"])
		frappe.set_user(email)
		permissions.frappe.local.__dict__.pop("dsa_scope_cache", None)
		self.assertFalse(frappe.has_permission("DSA Loan Application", "read", self.app2.name))
		self.assertTrue(frappe.has_permission("DSA Loan Application", "read", self.app1.name))
		frappe.set_user("Administrator")

	def test_sensitive_fields_hidden_from_telecaller_and_accounts(self):
		meta = frappe.get_meta("DSA Loan Applicant")
		for fn in ("pan_number", "monthly_income", "existing_monthly_emi", "aadhaar_last4"):
			self.assertEqual(meta.get_field(fn).permlevel, 1)
		perms = {(p.role, p.permlevel) for p in frappe.get_meta("DSA Loan Application").permissions}
		self.assertNotIn(("Telecaller", 1), perms)
		self.assertNotIn(("Accounts Executive", 1), perms)

	def test_credit_report_not_visible_to_sales(self):
		perms = {p.role for p in frappe.get_meta("DSA Credit Bureau Report").permissions}
		self.assertNotIn("Sales Executive", perms)
		self.assertNotIn("System Manager", perms)
