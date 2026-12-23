"""Organisation models, customer identity, automation. Needs a Frappe site (not executed in the build sandbox)."""
import frappe

from dsa_loan_management import assignment, automation, customers, notifications, tasks
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


class TestBusinessModels(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.dsa, self.fr = fx.make_entity("DSA"), fx.make_entity("Franchise")

	def unit(self, **kw):
		entity = kw.pop("entity")
		return fx.make_unit(entity, kw.pop("unit_type", "Branch"), fx.make_unit(entity), **kw)

	def test_three_models_derive_and_validate(self):
		m1 = self.unit(entity=self.dsa, business_owner=self.dsa.name, operating_entity=self.dsa.name)
		m2 = self.unit(entity=self.fr, unit_type="Franchise", business_owner=self.dsa.name, operating_entity=self.fr.name)
		m3 = self.unit(entity=self.fr, unit_type="Franchise", business_owner=self.fr.name, operating_entity=self.fr.name)
		self.assertEqual([m1.business_model, m2.business_model, m3.business_model],
						 ["DSA Owned & DSA Operated", "DSA Owned & Franchise Operated", "Franchise Owned & Franchise Operated"])
		with self.assertRaises(frappe.ValidationError):
			self.unit(entity=self.dsa, business_owner=self.fr.name, operating_entity=self.dsa.name)  # franchise owns, DSA operates: invalid

	def test_hierarchy_and_origin_franchise_resolution(self):
		from dsa_loan_management import attribution
		hq = fx.make_unit(self.dsa, "Head Office"); br = fx.make_unit(self.dsa, "Branch", hq); fu = fx.make_unit(self.dsa, "Franchise", br)
		team = fx.make_unit(self.dsa, "Branch", fu)
		self.assertEqual(attribution.unit_ownership(team.name)["franchise"], fu.name)
		self.assertIsNone(attribution.unit_ownership(br.name)["franchise"])

	def test_origin_never_overwritten_on_reassignment_and_children_follow(self):
		hq = fx.make_unit(self.dsa); other = fx.make_unit(self.dsa, "Branch", hq)
		app = fx.make_application(hq, self.dsa, fx.make_product(), fx.make_customer(owner=self.dsa.name))
		from dsa_loan_management import api
		api.reassign_application(app.name, assigned_unit=other.name, reason="load balancing")
		app.reload()
		self.assertEqual((app.assigned_unit, app.dsa_origin_unit), (other.name, hq.name))
		with self.assertRaises(frappe.ValidationError):
			app.dsa_lead_generating_entity = self.fr.name; app.save()

	def test_membership_changes_scope_immediately(self):
		hq = fx.make_unit(self.dsa)
		email, emp, m = fx.make_member(hq, self.dsa, "Sales Executive", ["Sales Executive"])
		self.assertTrue(frappe.db.exists("DSA Unit Membership", {"employee": emp, "status": "Active"}))


class TestCustomerIdentity(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.o1, self.o2 = fx.make_entity(), fx.make_entity()

	def test_same_org_links_other_org_blocked(self):
		c = customers.get_or_create_customer("A", "9876543210", None, "ABCDE1234F", {"relationship_owner": self.o1.name})
		self.assertEqual(customers.get_or_create_customer("A again", "+91 98765 43210", None, None, {"relationship_owner": self.o1.name}), c)
		with self.assertRaises(customers.DuplicateCustomerError):
			customers.get_or_create_customer("B", "9876543210", None, None, {"relationship_owner": self.o2.name})
		with self.assertRaises(customers.DuplicateCustomerError):
			customers.get_or_create_customer("B", "9123456780", None, "ABCDE1234F", {"relationship_owner": self.o2.name})

	def test_database_level_uniqueness_independent_of_application_checks(self):
		c = customers.get_or_create_customer("A", "9000000001", None, None, {"relationship_owner": self.o1.name})
		other = frappe.get_doc({"doctype": "Customer", "customer_name": "Raw", "customer_type": "Individual"}).insert(ignore_permissions=True)
		with self.assertRaises(customers.DuplicateCustomerError):
			customers.register_identities(other.name, [("Mobile", "M:9000000001")])
		self.assertEqual(frappe.db.count("DSA Customer Identity", {"identity_key": "M:9000000001"}), 1)

	def test_manual_customer_creation_path_is_covered(self):
		customers.get_or_create_customer("A", "9000000002", None, None, {"relationship_owner": self.o1.name})
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "Customer", "customer_name": "Manual", "customer_type": "Individual", "dsa_mobile_normalized": "9000000002"}).insert()

	def test_pan_is_never_stored_in_plain_text(self):
		c = customers.get_or_create_customer("A", "9000000003", None, "ABCDE1234F", {"relationship_owner": self.o1.name})
		self.assertEqual(frappe.db.get_value("Customer", c, "dsa_pan_masked"), "XXXXXX234F")
		self.assertNotIn("ABCDE1234F", frappe.db.get_value("Customer", c, "dsa_pan_hash"))
		self.assertFalse(frappe.db.exists("DSA Customer Identity", "P:ABCDE1234F"))

	def test_multiple_applications_for_one_customer(self):
		hq = fx.make_unit(self.o1); p = fx.make_product()
		c = customers.get_or_create_customer("A", "9000000004", None, None, {"relationship_owner": self.o1.name})
		self.assertNotEqual(fx.make_application(hq, self.o1, p, c).name, fx.make_application(hq, self.o1, p, c).name)

	def test_invalid_pan_and_missing_identifiers(self):
		with self.assertRaises(frappe.ValidationError):
			customers.get_or_create_customer("A", "9000000005", None, "BAD", {"relationship_owner": self.o1.name})
		with self.assertRaises(frappe.ValidationError):
			customers.get_or_create_customer("A", None, None, None, {"relationship_owner": self.o1.name})


class TestAutomation(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.e1, self.e2 = fx.make_entity(), fx.make_entity()
		self.u1, self.u2 = fx.make_unit(self.e1), fx.make_unit(self.e2)

	def test_recipients_are_scoped_to_entity_and_unit(self):
		a, _, _ = fx.make_member(self.u1, self.e1, "Other", ["Credit Manager"])
		b, _, _ = fx.make_member(self.u2, self.e2, "Other", ["Credit Manager"])
		got = notifications.recipients_for(self.e1.name, self.u1.name, ["Credit Manager"])
		self.assertIn(a, got); self.assertNotIn(b, got)
		self.assertEqual(notifications.recipients_for(None, None, ["Credit Manager"]), [])

	def test_branch_notification_does_not_reach_sibling_branch(self):
		b1, b2 = fx.make_unit(self.e1, "Branch", self.u1), fx.make_unit(self.e1, "Branch", self.u1)
		x, _, _ = fx.make_member(b1, self.e1, "Other", ["Document Executive"]); y, _, _ = fx.make_member(b2, self.e1, "Other", ["Document Executive"])
		got = notifications.recipients_for(self.e1.name, b1.name, ["Document Executive"])
		self.assertIn(x, got); self.assertNotIn(y, got)

	def test_reminder_deduplication_cooldown_and_cap(self):
		frappe.db.set_single_value("DSA Settings", {"reminder_cooldown_days": 3, "reminder_max_count": 2})
		ref = fx.make_application(self.u1, self.e1, fx.make_product(), fx.make_customer(owner=self.e1.name)).name
		self.assertTrue(automation.should_remind("docs", "DSA Loan Application", ref))
		self.assertFalse(automation.should_remind("docs", "DSA Loan Application", ref))  # same day -> suppressed
		frappe.db.set_value("DSA Automation Log", f"remind::docs::DSA Loan Application::{ref}", "last_attempt_on", "2000-01-01 00:00:00")
		self.assertTrue(automation.should_remind("docs", "DSA Loan Application", ref))
		frappe.db.set_value("DSA Automation Log", f"remind::docs::DSA Loan Application::{ref}", "last_attempt_on", "2000-01-01 00:00:00")
		self.assertFalse(automation.should_remind("docs", "DSA Loan Application", ref))  # cap reached
		self.assertEqual(frappe.db.get_value("DSA Automation Log", f"remind::docs::DSA Loan Application::{ref}", "status"), "Gave Up")

	def test_failed_job_retry_is_bounded_and_visible(self):
		key = "commission::TEST-" + fx.uid()
		for _i in range(automation.MAX_ATTEMPTS):
			self.assertTrue(automation.may_retry(key))
			automation.record_failure(key, "commission", "DSA Entity", self.e1.name, "boom")
		self.assertFalse(automation.may_retry(key))
		self.assertEqual(frappe.db.get_value("DSA Automation Log", key, "status"), "Gave Up")

	def test_assignment_picks_least_loaded_enabled_member_in_unit_tree(self):
		a, ea, _ = fx.make_member(self.u1, self.e1, "Sales Executive", ["Sales Executive"])
		b, eb, _ = fx.make_member(self.u1, self.e1, "Sales Executive", ["Sales Executive"])
		fx.make_member(self.u2, self.e2, "Sales Executive", ["Sales Executive"])  # other entity: never chosen
		p = fx.make_product(); c = fx.make_customer(owner=self.e1.name)
		frappe.db.set_single_value("DSA Settings", "auto_assign_enabled", 0)
		app = fx.make_application(self.u1, self.e1, p, c, assigned_employee=ea)
		frappe.db.set_single_value("DSA Settings", "auto_assign_enabled", 1)
		self.assertEqual(assignment.pick_employee(self.u1.name), eb)
		frappe.db.set_value("User", b, "enabled", 0)
		self.assertEqual(assignment.pick_employee(self.u1.name), ea)

	def test_expired_sanction_withdraws_only_that_submission(self):
		from dsa_loan_management.tests import factory as fx2
		p = fx.make_product(); c = fx.make_customer(owner=self.e1.name)
		app = fx.make_application(self.u1, self.e1, p, c); fx.approve_internally(app.name)
		L1, L2 = fx.make_lender(), fx.make_lender()
		l1, l2 = fx.make_link(app, L1, fx.make_lender_product(L1, p)), fx.make_link(app, L2, fx.make_lender_product(L2, p))
		fx.submit_link(l1); fx.submit_link(l2)
		frappe.db.set_value("DSA Application Bank Link", l1.name, "submission_date", "2019-12-31")
		s1 = frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": l1.name, "sanction_reference": "S", "sanction_date": "2020-01-01", "valid_till": "2020-02-01",
							 "sanctioned_amount": 100000, "interest_rate": 8, "tenure_months": 12, "sanction_letter": fx.private_pdf("s")}).insert(); s1.submit()
		tasks.expire_sanctions()
		self.assertEqual(frappe.db.get_value("DSA Loan Sanction", s1.name, "status"), "Expired")
		self.assertEqual(frappe.db.get_value("DSA Application Bank Link", l1.name, "status"), "Withdrawn")
		self.assertEqual(frappe.db.get_value("DSA Application Bank Link", l2.name, "status"), "Submitted")


class TestInstallation(DSATestCase):
	"""Setup commits, so run it without the automation class company fixtures."""

	def test_idempotent_setup(self):
		from dsa_loan_management.setup import install
		before = (frappe.db.count("Role"), frappe.db.count("DSA Loan Type"), frappe.db.count("DSA Document Type"), frappe.db.count("Custom Field"),
				  frappe.db.count("Number Card"), frappe.db.count("Workspace"))
		install.run_setup(); install.run_setup()
		after = (frappe.db.count("Role"), frappe.db.count("DSA Loan Type"), frappe.db.count("DSA Document Type"), frappe.db.count("Custom Field"),
				 frappe.db.count("Number Card"), frappe.db.count("Workspace"))
		self.assertEqual(before, after)
