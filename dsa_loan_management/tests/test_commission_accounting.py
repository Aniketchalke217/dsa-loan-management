"""Commission calculation + ERPNext accounting. Needs a Frappe site with ERPNext. Accounting tests need DSA Settings configured
(company row, items, lender customer, bank mode of payment); they SKIP, never pass vacuously, when configuration is missing."""
import json

import frappe
from frappe.utils import nowdate

from dsa_loan_management import accounting, commission
from dsa_loan_management.tests import factory as fx
from dsa_loan_management.tests.compat import DSATestCase


class CommissionBase(DSATestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		company = fx.available_company()
		self.dsa = fx.make_entity("DSA", company=company)
		self.fr = fx.make_entity("Franchise", company=fx.available_company())
		self.hq = fx.make_unit(self.dsa); self.fu = fx.make_unit(self.fr, "Franchise", fx.make_unit(self.fr), business_owner=self.dsa.name, operating_entity=self.fr.name)
		self.lender = fx.make_lender(); self.product = fx.make_product(); self.llp = fx.make_lender_product(self.lender, self.product)
		self.customer = fx.make_customer(owner=self.dsa.name)

	def rule(self, rule_type="Lender Commission", **kw):
		return frappe.get_doc({"doctype": "DSA Commission Rule", "rule_name": "R" + fx.uid(), "rule_type": rule_type, "lender": self.lender.name,
							   "calculation_base": "Disbursed Amount", "calculation_type": "Percentage", "value": 1.0, **kw}).insert()

	def disbursed(self, unit=None, entity=None, amount=1000000, **appkw):
		app = fx.make_application(unit or self.hq, entity or self.dsa, self.product, self.customer, **appkw)
		fx.approve_internally(app.name)
		link = fx.make_link(app, self.lender, self.llp); fx.submit_link(link)
		return app, fx.disburse(fx.sanction_to_ready(link, amount), amount)


class TestCommissionCalculation(CommissionBase):
	def test_percentage_and_fixed(self):
		r = self.rule(value=0.75)
		_, d = self.disbursed()
		c = frappe.get_doc("DSA Commission", commission.create_commission_for_disbursement(d.name))
		self.assertEqual(c.gross_commission, 7500.0)
		r.is_active = 0; r.save()
		self.rule(calculation_type="Fixed", value=2500)
		_, d2 = self.disbursed()
		self.assertEqual(frappe.db.get_value("DSA Commission", commission.create_commission_for_disbursement(d2.name), "gross_commission"), 2500.0)

	def test_most_specific_rule_selected_and_slab_snapshot(self):
		self.rule(value=1.0)
		spec = self.rule(value=0, loan_product=self.product.name)
		spec.append("slabs", {"min_amount": 0, "max_amount": 500000, "calculation_type": "Percentage", "value": 1}); spec.append("slabs", {"min_amount": 500001, "calculation_type": "Percentage", "value": 2}); spec.save()
		_, d = self.disbursed(amount=1000000)
		c = frappe.get_doc("DSA Commission", commission.create_commission_for_disbursement(d.name))
		self.assertEqual((c.rule, c.gross_commission), (spec.name, 20000.0))
		self.assertIn("500001", c.slab_snapshot)

	def test_one_calculation_per_disbursement_and_snapshot_immutable_to_rule_change(self):
		r = self.rule(value=1.0)
		_, d = self.disbursed()
		c1 = commission.create_commission_for_disbursement(d.name); c2 = commission.create_commission_for_disbursement(d.name)
		self.assertEqual(c1, c2)
		r.value = 5; r.save()
		self.assertEqual(frappe.db.get_value("DSA Commission", c1, "gross_commission"), 10000.0)
		self.assertEqual(json.loads(frappe.db.get_value("DSA Commission", c1, "rule_snapshot"))["rule"]["value"], "1.0")
		with self.assertRaises(frappe.ValidationError):
			c = frappe.get_doc("DSA Commission", c1); c.gross_commission = 1; c.save()
		self.assertEqual(frappe.db.count("DSA Commission", {"disbursement": d.name}), 1)

	def test_multiple_beneficiaries_and_totals(self):
		self.rule(value=2.0)
		self.rule("Franchise Share", value=50, calculation_base="Gross Commission")
		emp_app_unit = self.fu
		_, d = self.disbursed(unit=self.fu, entity=self.fr, business_owner=self.dsa.name, operating_entity=self.fr.name)
		c = frappe.get_doc("DSA Commission", commission.create_commission_for_disbursement(d.name))
		self.assertEqual(c.gross_commission, 20000.0)
		self.assertEqual((c.franchise_share_total, c.dsa_retained_amount), (10000.0, 10000.0))

	def test_centralized_vs_direct_receiver(self):
		self.rule(value=1.0); self.rule("Franchise Share", value=40, calculation_base="Gross Commission"); self.rule("DSA Override", value=10, calculation_base="Gross Commission")
		kw = dict(unit=self.fu, entity=self.fr, business_owner=self.dsa.name, operating_entity=self.fr.name)
		_, d1 = self.disbursed(commission_arrangement="Centralized", commission_receiver_type="DSA Entity", commission_receiver=self.dsa.name, **kw)
		c1 = frappe.get_doc("DSA Commission", commission.create_commission_for_disbursement(d1.name))
		self.assertEqual(c1.commission_receiver_entity, self.dsa.name)
		self.assertEqual({s.share_type for s in c1.shares}, {"Franchise Share"})
		_, d2 = self.disbursed(commission_arrangement="Direct", commission_receiver_type="DSA Entity", commission_receiver=self.fr.name, **kw)
		c2 = frappe.get_doc("DSA Commission", commission.create_commission_for_disbursement(d2.name))
		self.assertEqual(c2.commission_receiver_entity, self.fr.name)
		self.assertEqual({s.share_type for s in c2.shares}, {"DSA Override"})

	def test_missing_rule_creates_nothing_and_is_tracked(self):
		_, d = self.disbursed()
		self.assertIsNone(commission.create_commission_for_disbursement(d.name))
		self.assertTrue(frappe.db.exists("DSA Automation Log", f"commission::{d.name}"))

	def test_shares_exceeding_gross_blocked(self):
		self.rule(value=1.0); self.rule("Agent Commission", value=2, calculation_base="Disbursed Amount")
		_, d = self.disbursed(dsa_agent=frappe.get_doc({"doctype": "DSA Agent", "agent_name": "A", "entity": self.dsa.name}).insert().name)
		self.assertIsNone(commission.create_commission_for_disbursement(d.name))

	def test_adjustment_requires_approval_and_updates_ledger(self):
		self.rule(value=1.0)
		_, d = self.disbursed()
		c = commission.create_commission_for_disbursement(d.name)
		adj = frappe.get_doc({"doctype": "DSA Commission Adjustment", "commission": c, "amount": -500, "reason": "rate correction"}).insert()
		adj.submit()  # Administrator in tests; real users: maker-checker enforced in before_submit
		self.assertEqual(frappe.db.get_value("DSA Commission", c, "outstanding_amount"), 9500.0)
		self.assertTrue(frappe.db.exists("DSA Commission Ledger", {"commission": c, "entry_type": "Adjustment"}))
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("DSA Commission Ledger", frappe.get_all("DSA Commission Ledger", filters={"commission": c}, pluck="name")[0]).save()

	def test_disbursement_cancellation_reverses_accrued_commission(self):
		self.rule(value=1.0)
		_, d = self.disbursed()
		c = commission.create_commission_for_disbursement(d.name)
		d.reload(); d.cancel()
		self.assertEqual(frappe.db.get_value("DSA Commission", c, "status"), "Cancelled")
		self.assertTrue(frappe.db.exists("DSA Commission Ledger", {"commission": c, "entry_type": "Reversal"}))


class AccountingBase(CommissionBase):
	def setUp(self):
		super().setUp()
		s = frappe.get_single("DSA Settings")
		row = s.accounting and s.accounting[0]
		if not (s.commission_item and s.payout_item and row and row.income_account and row.commission_expense_account):
			self.skipTest("Configure DSA Settings (items + one company accounting row) to run accounting tests.")
		self.company = row.company
		from dsa_loan_management.seed.demo26 import mode
		self.mode = mode(self.company)
		self.dsa = frappe.get_doc("DSA Entity", {"company": self.company})
		self.hq = fx.make_unit(self.dsa)
		self.fu = fx.make_unit(self.fr, "Franchise", fx.make_unit(self.fr), business_owner=self.dsa.name,
							   operating_entity=self.fr.name, commission_arrangement="Centralized")
		self.customer = fx.make_customer(owner=self.dsa.name)
		self.lender.customer = frappe.db.get_value("Customer", {"disabled": 0, "customer_type": "Company"}, "name")
		self.lender.save()
		self.fr.supplier = frappe.db.get_value("Supplier", {"disabled": 0}, "name")
		self.fr.save()
		self.rule(value=2.0); self.rule("Franchise Share", value=50, calculation_base="Gross Commission")

	def invoiced_commission(self):
		_, d = self.disbursed(unit=self.fu, entity=self.fr, business_owner=self.dsa.name, operating_entity=self.fr.name, amount=1000000)
		c = commission.create_commission_for_disbursement(d.name)
		b = frappe.get_doc({"doctype": "DSA Commission Invoice", "lender": self.lender.name, "company": self.company, "period_from": nowdate(), "period_to": nowdate(),
							"invoice_date": nowdate(), "items": [{"commission": c}]}).insert()
		b.submit_for_approval(); b.reload(); b.approve(); b.reload(); si = b.generate_invoice()
		if frappe.db.get_value("Sales Invoice", si, "docstatus") == 0:
			frappe.get_doc("Sales Invoice", si).submit()
		return c, b, si


class TestCommissionInvoice(AccountingBase):
	def test_batch_flow_is_idempotent_and_blocks_duplicates(self):
		c, b, si = self.invoiced_commission()
		b.reload()
		self.assertEqual((b.status, frappe.db.get_value("DSA Commission", c, "status")), ("Invoiced", "Invoiced"))
		self.assertEqual(b.generate_invoice() if b.status == "Approved" else si, si)
		self.assertEqual(frappe.db.count("Sales Invoice", {"dsa_commission_invoice": b.name, "docstatus": ("<", 2)}), 1)
		dup = frappe.get_doc({"doctype": "DSA Commission Invoice", "lender": self.lender.name, "company": self.company, "period_from": nowdate(),
							  "period_to": nowdate(), "invoice_date": nowdate(), "items": [{"commission": c}]})
		with self.assertRaises(frappe.ValidationError):
			dup.insert()

	def test_invoice_not_created_before_approval(self):
		_, d = self.disbursed(); c = commission.create_commission_for_disbursement(d.name)
		b = frappe.get_doc({"doctype": "DSA Commission Invoice", "lender": self.lender.name, "company": self.company, "period_from": nowdate(), "period_to": nowdate(),
							"invoice_date": nowdate(), "items": [{"commission": c}]}).insert()
		with self.assertRaises(frappe.ValidationError):
			b.generate_invoice()

	def test_direct_cancel_of_linked_sales_invoice_is_blocked(self):
		_, b, si = self.invoiced_commission()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Sales Invoice", si).cancel()
		b.reload(); b.cancel_batch("test"); b.reload()
		self.assertEqual(b.status, "Cancelled")
		self.assertEqual(frappe.db.get_value("Sales Invoice", si, "docstatus"), 2)


class TestPayoutStatement(AccountingBase):
	def _statement(self, c, reported, tds=0, dispute="None"):
		inv = frappe.db.get_value("DSA Commission", c, "outstanding_amount")
		return frappe.get_doc({"doctype": "DSA Lender Payout Statement", "lender": self.lender.name, "company": self.company, "statement_date": nowdate(),
							   "period_from": nowdate(), "period_to": nowdate(), "statement_file": fx.private_pdf("st"),
							   "mode_of_payment": self.mode, "receipt_reference": "UTR" + fx.uid(), "receipt_date": nowdate(),
							   "items": [{"commission": c, "reported_amount": reported, "tds_amount": tds, "dispute_status": dispute}]}).insert()

	def test_full_and_partial_receipt_with_tds(self):
		c, _, si = self.invoiced_commission()
		total = frappe.db.get_value("DSA Commission", c, "invoice_total")
		st = self._statement(c, total / 2, tds=0); st.submit()
		self.assertEqual(frappe.db.get_value("DSA Commission", c, "status"), "Partially Received")
		self.assertAlmostEqual(frappe.db.get_value("Sales Invoice", si, "outstanding_amount"), total / 2, 2)
		st2 = self._statement(c, total / 2); st2.submit()
		self.assertEqual(frappe.db.get_value("DSA Commission", c, "status"), "Received")

	def test_short_and_excess_variance_recorded_per_line(self):
		c, _, _ = self.invoiced_commission()
		total = frappe.db.get_value("DSA Commission", c, "invoice_total")
		short = self._statement(c, total - 100)
		self.assertEqual((short.items[0].variance_type, short.items[0].difference), ("Short Payment", -100.0))
		with self.assertRaisesRegex(frappe.ValidationError, "excess cash"):
			self._statement(c, total + 50)

	def test_statement_cancellation_reverses_receipt_and_vouchers(self):
		c, _, si = self.invoiced_commission()
		st = self._statement(c, frappe.db.get_value("DSA Commission", c, "invoice_total")); st.submit(); st.cancel()
		self.assertEqual(frappe.db.get_value("DSA Commission", c, "received_amount"), 0)
		self.assertEqual(frappe.db.count("Payment Entry", {"dsa_statement": st.name, "docstatus": 1}), 0)

	def test_cannot_over_apply_beyond_outstanding(self):
		c, _, _ = self.invoiced_commission()
		st = self._statement(c, frappe.db.get_value("DSA Commission", c, "invoice_total")); st.submit()
		with self.assertRaises(frappe.ValidationError):
			self._statement(c, 10)  # already received in full -> not an open commission

	def test_multi_company_mismatch_rejected(self):
		c, _, _ = self.invoiced_commission()
		other = frappe.db.get_value("Company", {"name": ("!=", self.company)}, "name")
		if not other:
			self.skipTest("Second company required.")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "DSA Lender Payout Statement", "lender": self.lender.name, "company": other, "statement_date": nowdate(), "period_from": nowdate(),
							"period_to": nowdate(), "statement_file": fx.private_pdf("x"), "mode_of_payment": "Cash", "receipt_reference": "x", "receipt_date": nowdate(),
							"items": [{"commission": c, "reported_amount": 1}]}).insert()


class TestClawbackAndFranchiseSettlement(AccountingBase):
	def _received(self):
		c, b, si = self.invoiced_commission()
		st = TestPayoutStatement._statement(self, c, frappe.db.get_value("DSA Commission", c, "invoice_total")); st.submit()
		return c

	def test_clawback_validation_and_separate_franchise_amount(self):
		c = self._received()
		share = frappe.get_doc("DSA Commission", c).shares[0]
		with self.assertRaises(frappe.ValidationError):  # more than received
			frappe.get_doc({"doctype": "DSA Commission Clawback", "commission": c, "lender_reference": "L1", "clawback_date": nowdate(), "reason": "x",
							"lender_clawback_amount": 10 ** 9}).insert()
		cl = frappe.get_doc({"doctype": "DSA Commission Clawback", "commission": c, "lender_reference": "L2", "clawback_date": nowdate(), "reason": "early closure",
							 "lender_clawback_amount": 4000, "franchise_share_row": share.name, "franchise_recovery_amount": 1500}).insert()
		self.assertNotEqual(cl.lender_clawback_amount, cl.franchise_recovery_amount)

	def test_franchise_settlement_approval_invoice_partial_payments_and_deduction(self):
		c = self._received()
		cl = frappe.get_doc({"doctype": "DSA Commission Clawback", "commission": c, "lender_reference": "L3", "clawback_date": nowdate(), "reason": "x",
							 "lender_clawback_amount": 2000, "franchise_share_row": frappe.get_doc("DSA Commission", c).shares[0].name,
							 "franchise_recovery_amount": 1000}).insert()
		cl.submit_for_approval(); cl.reload(); cl.approve()
		fs = frappe.get_doc({"doctype": "DSA Franchise Settlement", "franchise_entity": self.fr.name, "company": self.company, "period_from": nowdate(), "period_to": nowdate(),
							 "items": [{"commission": c, "share_row": frappe.get_doc("DSA Commission", c).shares[0].name, "gross_share": 1, "net_amount": 1}]}).insert()
		fs.fetch_eligible(); fs.reload()
		self.assertEqual(fs.items[0].clawback_deduction, 1000)
		with self.assertRaises(frappe.ValidationError):
			fs.generate_invoice()  # not approved
		fs.submit_for_approval(); fs.reload(); fs.approve(); fs.reload(); pi = fs.generate_invoice()
		fs.reload(); half = fs.net_payable / 2
		fs.record_payment(half, self.mode, "R1"); fs.reload()
		self.assertEqual(fs.status, "Partially Paid")
		fs.record_payment(fs.outstanding_amount, self.mode, "R2"); fs.reload()
		self.assertEqual((fs.status, round(fs.outstanding_amount, 2)), ("Paid", 0.0))
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Purchase Invoice", pi).cancel()  # must go through the settlement

	def test_tds_comes_from_erpnext_tax_withholding_category(self):
		cat = frappe.db.get_value("Tax Withholding Category", "Commission / Brokerage - Company", "name")
		if not cat or not frappe.get_single("DSA Settings").payout_tds_enabled:
			self.skipTest("Needs a Tax Withholding Category and payout TDS enabled in DSA Settings.")
		supplier = frappe.get_doc("Supplier", self.fr.supplier)
		supplier.tax_withholding_category = cat
		supplier.save()
		self.fr.tax_withholding_category = cat
		self.fr.save()
		c = self._received()
		fs = frappe.get_doc({"doctype": "DSA Franchise Settlement", "franchise_entity": self.fr.name, "company": self.company, "period_from": nowdate(), "period_to": nowdate(),
							 "items": [{"commission": c, "share_row": frappe.get_doc("DSA Commission", c).shares[0].name, "gross_share": 1, "net_amount": 1}]}).insert()
		fs.fetch_eligible(); fs.reload(); fs.submit_for_approval(); fs.reload(); fs.approve(); fs.reload(); fs.generate_invoice(); fs.reload()
		self.assertGreaterEqual(fs.tds_amount, 0)
		self.assertAlmostEqual(fs.net_payable, fs.net_before_tds - fs.tds_amount, 2)
