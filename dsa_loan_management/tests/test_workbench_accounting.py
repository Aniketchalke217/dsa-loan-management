"""Workbench APIs and accounting mapping/audit. Need a Frappe site (not executed in the authoring sandbox):
    bench --site <staging-site> run-tests --module dsa_loan_management.tests.test_workbench_accounting"""
import json

import frappe

from dsa_loan_management import accounting, accounting_audit, workbench
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


def as_user(u):
	frappe.set_user(u)
	frappe.local.flags.pop("dsa_scope_cache", None)


class TestWorkbench(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.e1, self.e2 = fx.make_entity(), fx.make_entity()
		self.u1, self.u2 = fx.make_unit(self.e1), fx.make_unit(self.e2)
		self.b1 = fx.make_unit(self.e1, "Branch", self.u1)
		self.product = fx.make_product()
		self.c2 = fx.make_customer(owner=self.e2.name)
		self.other = fx.make_application(self.u2, self.e2, self.product, self.c2)

	def tearDown(self):
		as_user("Administrator")

	def payload(self, mobile, amount=1500000, name="Test Customer"):
		return {"customer": {"full_name": name, "mobile_no": mobile, "pan_number": None}, "loan": {"loan_product": self.product.name, "requested_amount": amount, "tenure_months": 120},
				"applicant": {"employment_type": "Salaried", "monthly_income": 90000}}

	def test_navigation_is_role_filtered(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Telecaller", ["Telecaller"])
		as_user(u)
		labels = {i["label"] for g in workbench.get_navigation()["groups"] for i in g["items"]}
		self.assertNotIn("Commission Rules", labels)
		self.assertNotIn("Accounts Console", labels)

	def test_create_application_is_idempotent_and_saves_a_draft(self):
		u, emp, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		mobile = "9" + fx.uid().translate(str.maketrans("abcdef", "123456")).ljust(9, "0")[:9]
		r1 = workbench.create_application(self.payload(mobile), "key-1")
		r2 = workbench.create_application(self.payload(mobile), "key-1")
		self.assertTrue(r1["created"]); self.assertFalse(r2["created"]); self.assertEqual(r1["name"], r2["name"])
		app = frappe.get_doc("DSA Loan Application", r1["name"])
		self.assertEqual((app.status, app.assigned_unit, app.operating_entity, app.assigned_employee), ("Draft", self.b1.name, self.e1.name, emp))
		self.assertEqual(app.dsa_origin_unit, self.b1.name)

	def test_duplicate_open_application_is_blocked(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		mobile = "9" + fx.uid().translate(str.maketrans("abcdef", "123456")).ljust(9, "1")[:9]
		workbench.create_application(self.payload(mobile), "k-a")
		with self.assertRaises(frappe.ValidationError):
			workbench.create_application(self.payload(mobile), "k-b")

	def test_cannot_create_for_a_unit_outside_scope(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		p = self.payload("9000000011"); p["assigned_unit"] = self.u2.name
		with self.assertRaises(frappe.PermissionError):
			workbench.create_application(p, "k-c")

	def test_money_fields_cannot_be_injected(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		p = self.payload("9000000012"); p["loan"]["sanctioned_amount"] = 999999999
		with self.assertRaises(frappe.ValidationError):
			workbench.create_application(p, "k-d")

	def test_360_view_enforces_scope_and_hides_sensitive_fields(self):
		own = fx.make_application(self.b1, self.e1, self.product, fx.make_customer(owner=self.e1.name))
		frappe.db.set_value("DSA Loan Applicant", {"parent": own.name}, {"pan_number": "ABCDE1234F", "monthly_income": 88000})
		tele, _, _ = fx.make_member(self.b1, self.e1, "Telecaller", ["Telecaller"])
		frappe.db.set_value("DSA Loan Application", own.name, "owner", tele)
		as_user(tele)
		d = workbench.get_application_360(own.name)
		self.assertNotIn("ABCDE1234F", json.dumps(d)); self.assertTrue(all(p["income"] is None for p in d["parties"]))
		with self.assertRaises(frappe.PermissionError):
			workbench.get_application_360(self.other.name)  # other entity

	def test_draft_edit_only_in_draft_and_only_whitelisted_fields(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Sales Executive", ["Sales Executive"])
		as_user(u)
		name = workbench.create_application(self.payload("9000000013"), "k-e")["name"]
		workbench.update_application_draft(name, "loan", {"purpose": "Home purchase"})
		with self.assertRaises(frappe.ValidationError):
			workbench.update_application_draft(name, "loan", {"sanctioned_amount": 5})
		frappe.db.set_value("DSA Loan Application", name, "status", "Document Collection")
		with self.assertRaises(frappe.ValidationError):
			workbench.update_application_draft(name, "loan", {"purpose": "x"})

	def test_attach_requires_private_file_owned_by_caller(self):
		u, _, _ = fx.make_member(self.b1, self.e1, "Document Executive", ["Document Executive"])
		app = fx.make_application(self.b1, self.e1, self.product, fx.make_customer(owner=self.e1.name))
		from dsa_loan_management import checklist
		checklist.generate_checklist(app.name)
		doc = frappe.get_all("DSA Loan Document", filters={"application": app.name}, pluck="name")
		if not doc:
			self.skipTest("Product has no required documents.")
		as_user(u)
		pub = frappe.get_doc({"doctype": "File", "file_name": "x.txt", "content": fx.uid(), "is_private": 0}).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			workbench.attach_document_file("DSA Loan Document", doc[0], pub.file_url)
		priv = frappe.get_doc({"doctype": "File", "file_name": "y.txt", "content": fx.uid(), "is_private": 1}).insert(ignore_permissions=True)
		self.assertEqual(workbench.attach_document_file("DSA Loan Document", doc[0], priv.file_url)["status"], "Uploaded")


class TestAccountingMapping(DSATestCase):
	def test_mapping_rules_cover_required_accounts(self):
		for f in ("commission_receivable_account", "franchise_payable_account", "agent_payable_account", "tds_receivable_account", "tds_payable_account",
				  "gst_output_account", "gst_input_account", "cash_account", "income_account", "commission_expense_account"):
			self.assertIn(f, accounting.ACCOUNT_RULES)

	def test_wrong_account_type_is_rejected(self):
		s = frappe.get_single("DSA Settings")
		if not s.accounting:
			self.skipTest("Configure one company accounting row first.")
		row = s.accounting[0]
		income = frappe.db.get_value("Account", {"company": row.company, "root_type": "Income", "is_group": 0}, "name")
		if not income:
			self.skipTest("No income ledger account.")
		row.commission_expense_account = income  # an Income account where an Expense account is required
		with self.assertRaises(frappe.ValidationError):
			accounting.validate_company_config(row)

	def test_audit_runs_and_reports_structure(self):
		frappe.set_user("Administrator")
		res = accounting_audit.run()
		self.assertIn("scanned", res); self.assertIn("issues", res)
		for i in res["issues"]:
			self.assertTrue({"check", "doctype", "name", "detail"} <= set(i))

	def test_audit_endpoints_are_role_gated(self):
		entity = fx.make_entity()
		u, _, _ = fx.make_member(fx.make_unit(entity), entity, "Sales Executive", ["Sales Executive"])
		as_user(u)
		with self.assertRaises(frappe.PermissionError):
			accounting_audit.accounting_audit()
		as_user("Administrator")
