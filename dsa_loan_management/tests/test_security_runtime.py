"""Authenticated, behavioural security tests (real reads as real users). Needs a Frappe site; not executed in the build sandbox."""
import frappe

from dsa_loan_management import api, permissions
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase

SENSITIVE = ("pan_number", "monthly_income", "existing_monthly_emi", "aadhaar_last4")


def as_user(user):
	frappe.set_user(user)
	frappe.local.flags.pop("dsa_scope_cache", None)


class TestSecurityRuntime(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.e1, self.e2 = fx.make_entity(), fx.make_entity()
		self.u1, self.u2 = fx.make_unit(self.e1), fx.make_unit(self.e2)
		self.b1 = fx.make_unit(self.e1, "Branch", self.u1)
		self.b1b = fx.make_unit(self.e1, "Branch", self.u1)
		self.f1 = fx.make_unit(self.e1, "Franchise", self.u1)
		self.product = fx.make_product()
		self.c1, self.c2 = fx.make_customer(owner=self.e1.name), fx.make_customer(owner=self.e2.name)
		self.app1 = fx.make_application(self.b1, self.e1, self.product, self.c1)
		self.app1b = fx.make_application(self.b1b, self.e1, self.product, self.c1)
		self.app2 = fx.make_application(self.u2, self.e2, self.product, self.c2)
		self.roles = {}

	def user(self, role, unit=None, entity=None, membership="Other", frappe_roles=None):
		email, emp, _ = fx.make_member(unit or self.b1, entity or self.e1, membership, frappe_roles or [role])
		self.roles[role] = (email, emp)
		return email, emp

	def visible(self, user, dt="DSA Loan Application"):
		as_user(user)
		try:
			return set(frappe.get_list(dt, pluck="name", limit_page_length=0))
		finally:
			as_user("Administrator")

	# ---- isolation per role group ------------------------------------------------------------------
	def test_entity_wide_roles_are_isolated_from_other_entity(self):
		for role, membership in (("DSA Owner", "Owner"), ("DSA Admin", "Admin"), ("Credit Manager", "Other"), ("Accounts Executive", "Other")):
			u, _ = self.user(role, self.u1, self.e1, membership)
			seen = self.visible(u)
			self.assertIn(self.app1.name, seen, role); self.assertIn(self.app1b.name, seen, role); self.assertNotIn(self.app2.name, seen, role)

	def test_branch_level_roles_see_only_their_branch(self):
		for role in ("Branch Manager", "Sales Manager", "Document Executive", "Verification Executive", "Loan Processing Executive", "Credit Analyst",
					 "Legal Executive", "Technical Executive"):
			u, _ = self.user(role, self.b1)
			seen = self.visible(u)
			self.assertEqual(seen, {self.app1.name}, role)

	def test_assigned_only_roles(self):
		for role in ("Sales Executive", "Telecaller", "Relationship Manager"):
			u, emp = self.user(role, self.b1)
			self.assertEqual(self.visible(u), set(), role)
			frappe.db.set_value("DSA Loan Application", self.app1.name, "assigned_employee", emp)
			self.assertEqual(self.visible(u), {self.app1.name}, role)
			frappe.db.set_value("DSA Loan Application", self.app1.name, "assigned_employee", None)

	def test_franchise_user_isolated_from_branch_and_other_franchise(self):
		fapp = fx.make_application(self.f1, self.e1, self.product, self.c1)
		u, _ = self.user("Franchise Manager", self.f1)
		self.assertEqual(self.visible(u), {fapp.name})

	def test_dsa_agent_sees_only_own_referrals(self):
		email, _ = self.user("DSA Agent", self.b1)
		agent = frappe.get_doc({"doctype": "DSA Agent", "agent_name": "A", "user": email, "entity": self.e1.name, "organizational_unit": self.b1.name}).insert()
		frappe.db.set_value("DSA Loan Application", self.app1.name, "dsa_agent", agent.name)
		self.assertEqual(self.visible(email), {self.app1.name})

	def test_user_without_membership_sees_nothing(self):
		fx.make_user("lonely@example.com", ["DSA Admin"])
		self.assertEqual(self.visible("lonely@example.com"), set())

	# ---- System Manager is technical ------------------------------------------------------------------
	def test_system_manager_cannot_read_sensitive_financial_data(self):
		fx.make_user("sysmgr@example.com", ["System Manager"])
		for dt in ("DSA Credit Bureau Report", "DSA Credit Bureau Request", "DSA Loan Document", "DSA Lender Submission Document", "DSA Loan Application"):
			as_user("sysmgr@example.com")
			try:
				self.assertEqual(frappe.get_list(dt, limit_page_length=0), [], dt)
				self.assertFalse(frappe.has_permission(dt, "read", user="sysmgr@example.com") and frappe.db.count(dt), dt)
			except frappe.PermissionError:
				pass
			finally:
				as_user("Administrator")

	# ---- sensitive fields, incl. child tables, via real reads ------------------------------------------
	def _sensitive_present(self, payload):
		text = frappe.as_json(payload)
		return [f for f in SENSITIVE if f'"{f}": "' in text or (f'"{f}": ' in text and f'"{f}": null' not in text and f'"{f}": 0' not in text)]

	def test_child_table_sensitive_fields_hidden_from_unauthorised_users(self):
		frappe.db.set_value("DSA Loan Applicant", {"parent": self.app1.name}, {"pan_number": "ABCDE1234F", "monthly_income": 90000, "existing_monthly_emi": 5000})
		for role in ("Telecaller", "Accounts Executive", "DSA Agent"):
			u, emp = self.user(role, self.b1)
			frappe.db.set_value("DSA Loan Application", self.app1.name, {"assigned_employee": emp, "dsa_agent": None})
			if role == "DSA Agent":
				ag = frappe.get_doc({"doctype": "DSA Agent", "agent_name": role, "user": u, "entity": self.e1.name}).insert()
				frappe.db.set_value("DSA Loan Application", self.app1.name, "dsa_agent", ag.name)
			as_user(u)
			try:
				doc = frappe.get_doc("DSA Loan Application", self.app1.name)
				doc.apply_fieldlevel_read_permissions()
				self.assertEqual(self._sensitive_present(doc.as_dict()), [], role)
				got = frappe.client.get("DSA Loan Application", self.app1.name)
				self.assertEqual(self._sensitive_present(got), [], role)
				rows = frappe.get_list("DSA Loan Applicant", parent_doctype="DSA Loan Application", filters={"parent": self.app1.name},
									   fields=["full_name", "pan_number", "monthly_income"])
				self.assertEqual([r for r in rows if r.get("pan_number") or r.get("monthly_income")], [], role)
			finally:
				as_user("Administrator")

	def test_authorised_user_can_read_sensitive_fields(self):
		frappe.db.set_value("DSA Loan Applicant", {"parent": self.app1.name}, "pan_number", "ABCDE1234F")
		u, _ = self.user("Credit Analyst", self.b1)
		as_user(u)
		try:
			doc = frappe.get_doc("DSA Loan Application", self.app1.name); doc.apply_fieldlevel_read_permissions()
			self.assertEqual(doc.applicants[0].pan_number, "ABCDE1234F")
		finally:
			as_user("Administrator")

	def test_bureau_data_denied_to_sales_roles(self):
		req = frappe.get_doc({"doctype": "DSA Credit Bureau Request", "application": self.app1.name, "applicant_name": "A"}).insert()
		for role in ("Sales Executive", "Telecaller", "Accounts Executive", "Legal Executive"):
			u, emp = self.user(role, self.b1)
			as_user(u)
			try:
				with self.assertRaises(frappe.PermissionError):
					frappe.get_doc("DSA Credit Bureau Request", req.name).check_permission("read")
			finally:
				as_user("Administrator")

	# ---- API authorisation -----------------------------------------------------------------------------
	def test_api_rejects_cross_entity_and_unauthorised_calls(self):
		u, _ = self.user("Branch Manager", self.b1)
		as_user(u)
		try:
			with self.assertRaises(frappe.PermissionError):
				api.reassign_application(self.app2.name, reason="x", assigned_unit=self.b1.name)
			with self.assertRaises(frappe.PermissionError):
				api.check_lender_eligibility(self.app2.name)
			with self.assertRaises(frappe.PermissionError):
				api.generate_document_checklist(self.app2.name)
		finally:
			as_user("Administrator")

	def test_reassignment_cannot_target_foreign_unit(self):
		u, _ = self.user("Branch Manager", self.b1)
		as_user(u)
		try:
			with self.assertRaises(frappe.PermissionError):
				api.reassign_application(self.app1.name, assigned_unit=self.u2.name, reason="x")
		finally:
			as_user("Administrator")

	def test_duplicate_lookup_does_not_leak_other_organisation(self):
		u, _ = self.user("Sales Executive", self.b1)
		mobile = frappe.db.get_value("Customer", self.c2, "dsa_mobile_normalized")
		as_user(u)
		try:
			res = api.find_duplicate_customer(mobile_no=mobile)
			self.assertEqual(res["duplicates"], []); self.assertTrue(res["exists_in_other_organization"])
		finally:
			as_user("Administrator")

	# ---- private files / reports / masking -------------------------------------------------------------
	def test_public_file_rejected_for_sensitive_documents(self):
		pan = fx.make_doc_type("PANX")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "DSA Loan Document", "application": self.app1.name, "document_type": pan, "party_role": "Applicant",
							"party_name": "Test Applicant", "file": "/files/public.pdf"}).insert()

	def test_private_file_download_requires_read_on_parent_document(self):
		pan = fx.make_doc_type("PANY")
		doc = frappe.get_doc({"doctype": "DSA Loan Document", "application": self.app1.name, "document_type": pan, "party_role": "Applicant",
							  "party_name": "Test Applicant"}).insert()
		f = frappe.get_doc({"doctype": "File", "file_name": "p.txt", "content": "x", "is_private": 1, "attached_to_doctype": "DSA Loan Document",
							"attached_to_name": doc.name}).insert()
		u2, _ = self.user("Branch Manager", self.b1b)  # different branch
		as_user(u2)
		try:
			self.assertFalse(frappe.has_permission("File", "read", f.name))
		finally:
			as_user("Administrator")

	def test_reports_are_permission_scoped(self):
		from dsa_loan_management.dsa.report.dsa_application_pipeline import dsa_application_pipeline as rp
		u, _ = self.user("Branch Manager", self.b1)
		as_user(u)
		try:
			cols, rows = rp.execute({"group_by": "Status"})
			self.assertEqual(sum(r["applications"] for r in rows), 1)
		finally:
			as_user("Administrator")

	def test_mask_helper(self):
		self.assertEqual(permissions.mask("ABCDE1234F"), "XXXXXX234F")
		self.assertEqual(permissions.mask("12"), "XX")
