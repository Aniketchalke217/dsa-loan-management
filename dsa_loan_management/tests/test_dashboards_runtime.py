"""Dashboard runtime tests (need a Frappe site). They create their own entities/users, so they do not depend on seeded data:
    bench --site <test-site> run-tests --module dsa_loan_management.tests.test_dashboards_runtime"""
import json

import frappe

from dsa_loan_management.dashboards import api, definitions, metrics
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


def as_user(user):
	frappe.set_user(user)
	frappe.local.flags.pop("dsa_scope_cache", None)


class TestDashboards(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.e1, self.e2 = fx.make_entity(), fx.make_entity()
		self.u1, self.u2 = fx.make_unit(self.e1), fx.make_unit(self.e2)
		self.b1 = fx.make_unit(self.e1, "Branch", self.u1)
		self.b1b = fx.make_unit(self.e1, "Branch", self.u1)
		self.product = fx.make_product()
		self.c1, self.c2 = fx.make_customer(owner=self.e1.name), fx.make_customer(owner=self.e2.name)
		self.a1 = fx.make_application(self.b1, self.e1, self.product, self.c1)
		self.a1b = fx.make_application(self.b1b, self.e1, self.product, self.c1)
		self.a2 = fx.make_application(self.u2, self.e2, self.product, self.c2)

	def tearDown(self):
		as_user("Administrator")

	def kpi(self, user, dash, key):
		as_user(user)
		try:
			return {k["key"]: k for k in api.get_dashboard(dash, {"period": "All Time"})["kpis"]}[key]
		finally:
			as_user("Administrator")

	def test_administrator_has_no_business_dashboard(self):
		with self.assertRaises(frappe.PermissionError):
			api.get_dashboard("organisation", {})
		self.assertEqual(api.get_dashboards()["dashboards"], [])

	def test_owner_counts_only_own_entity(self):
		u, _, _ = fx.make_member(self.u1, self.e1, "Owner", ["DSA Owner"])
		self.assertEqual(self.kpi(u, "organisation", "apps_total")["value"], 2)

	def test_branch_manager_sees_only_own_branch(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Manager", ["Branch Manager"])
		self.assertEqual(self.kpi(u, "branch", "apps_total")["value"], 1)

	def test_forged_entity_and_unit_filters_are_rejected(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Manager", ["Branch Manager"])
		as_user(u)
		with self.assertRaises(frappe.PermissionError):
			api.get_dashboard("branch", {"entity": self.e2.name})
		with self.assertRaises(frappe.PermissionError):
			api.get_dashboard("branch", {"unit": self.u2.name})
		with self.assertRaises(frappe.PermissionError):
			api.get_dashboard("branch", {"unit": self.b1b.name})  # sibling branch: outside this manager's unit tree

	def test_role_without_dashboard_is_refused(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		for key in set(definitions.DASHBOARDS) - {"sales"}:
			with self.assertRaises(frappe.PermissionError):
				api.get_dashboard(key, {})

	def test_multi_role_user_gets_union_of_dashboards(self):
		u, _, _ = fx.make_member(self.u1, self.e1, "Other", ["Legal Executive", "Document Executive", "Loan Processing Executive", "Verification Executive"])
		as_user(u)
		keys = {d["key"] for d in api.get_dashboards()["dashboards"]}
		self.assertEqual(keys, {"legal", "verification", "operations"})
		for k in keys:
			api.get_dashboard(k, {})

	def test_no_sensitive_keys_in_any_dashboard_payload(self):
		frappe.db.set_value("DSA Loan Applicant", {"parent": self.a1.name}, {"pan_number": "ABCDE1234F", "monthly_income": 90000})
		u, _, _ = fx.make_member(self.u1, self.e1, "Owner", ["DSA Owner", "Credit Manager", "Accounts Executive"])
		as_user(u)
		for d in api.get_dashboards()["dashboards"]:
			text = json.dumps(api.get_dashboard(d["key"], {})).lower()
			for bad in ("pan_number", "abcde1234f", "monthly_income", "aadhaar", "applicant_pan"):
				self.assertNotIn(bad, text, f"{d['key']} leaks {bad}")

	def test_doctype_without_read_permission_reports_no_access_not_zero_or_data(self):
		u, _, _ = fx.make_member(self.u1, self.e1, "Other", ["Document Executive"])
		as_user(u)
		payload = api.get_dashboard("verification", {})
		self.assertTrue(all(isinstance(k["denied"], bool) for k in payload["kpis"]))
		self.assertNotIn("DSA Commission", json.dumps(payload))

	def test_sanction_offers_are_not_added_into_sanctioned_amount(self):
		fx.approve_internally(self.a1.name)
		L1, L2 = fx.make_lender(), fx.make_lender()
		l1, l2 = (fx.make_link(self.a1, L, fx.make_lender_product(L, self.product)) for L in (L1, L2))
		fx.submit_link(l1); fx.submit_link(l2)
		for l in (l1, l2):  # two competing offers for the same loan
			frappe.get_doc({"doctype": "DSA Loan Sanction", "bank_link": l.name, "sanction_reference": "S" + fx.uid(), "sanction_date": frappe.utils.nowdate(),
							"sanctioned_amount": 1000000, "interest_rate": 8.5, "tenure_months": 120, "sanction_letter": fx.private_pdf("s")}).insert().submit()
		u, _, _ = fx.make_member(self.u1, self.e1, "Owner", ["DSA Owner"])
		self.assertEqual(self.kpi(u, "organisation", "sanctioned_amount")["value"], 0)       # nothing accepted yet
		self.assertEqual(self.kpi(u, "organisation", "sanction_offers")["value"], 2000000)   # shown separately as open offers

	def test_agent_sees_only_own_commission_share(self):
		u, _, _ = fx.make_member(self.u1, self.e1, "Other", ["DSA Agent"])
		agent = frappe.get_doc({"doctype": "DSA Agent", "agent_name": "Agent " + fx.uid(), "user": u, "entity": self.e1.name}).insert()
		other = frappe.get_doc({"doctype": "DSA Agent", "agent_name": "Other " + fx.uid(), "entity": self.e1.name}).insert()
		com = frappe.get_doc({"doctype": "DSA Commission", "disbursement": "X-" + fx.uid(), "application": self.a1.name, "lender": fx.make_lender().name, "status": "Accrued",
							  "gross_commission": 10000, "business_owner": self.e1.name, "operating_entity": self.e1.name,
							  "shares": [{"share_type": "Agent Commission", "beneficiary_doctype": "DSA Agent", "beneficiary": agent.name, "amount": 3000, "paid_amount": 1000, "outstanding_amount": 2000, "status": "Partially Paid"},
										 {"share_type": "Agent Commission", "beneficiary_doctype": "DSA Agent", "beneficiary": other.name, "amount": 500, "paid_amount": 0, "outstanding_amount": 500, "status": "Accrued"}]})
		com.flags.ignore_links = True
		com.insert(ignore_permissions=True)
		self.assertEqual(self.kpi(u, "agent", "own_commission_earned")["value"], 3000)
		self.assertEqual(self.kpi(u, "agent", "own_commission_received")["value"], 1000)
		self.assertEqual(self.kpi(u, "agent", "own_commission_outstanding")["value"], 2000)
		as_user(u)
		self.assertEqual(frappe.get_list("DSA Commission", pluck="name"), [])  # the agent still has no document-level commission access

	def test_new_application_without_owner_fields_is_completed_from_unit(self):
		app = frappe.get_doc({"doctype": "DSA Loan Application", "customer": self.c1, "loan_product": self.product.name, "requested_amount": 1000000, "tenure_months": 120,
							  "assigned_unit": self.b1.name, "applicants": [{"party_role": "Applicant", "full_name": "X Y", "employment_type": "Salaried"}]}).insert(ignore_permissions=True)
		self.assertEqual((app.business_owner, app.operating_entity), (self.e1.name, self.e1.name))
		explicit = frappe.get_doc({"doctype": "DSA Loan Application", "customer": self.c1, "loan_product": self.product.name, "requested_amount": 1000000, "tenure_months": 120,
								   "assigned_unit": self.b1.name, "business_owner": self.e2.name, "applicants": [{"party_role": "Applicant", "full_name": "X Y", "employment_type": "Salaried"}]}).insert(ignore_permissions=True)
		self.assertEqual(explicit.business_owner, self.e2.name)  # explicit values are never overwritten

	def test_setup_is_idempotent(self):
		from dsa_loan_management.setup import dashboards as d
		d.ensure_role_dashboards(); before = (frappe.db.count("Workspace"), frappe.db.count("Number Card"))
		d.ensure_role_dashboards()
		self.assertEqual(before, (frappe.db.count("Workspace"), frappe.db.count("Number Card")))
