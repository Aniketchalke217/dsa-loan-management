import unittest
from types import SimpleNamespace as Row
from unittest.mock import patch

import frappe

from dsa_loan_management import accounting
from dsa_loan_management.utils.gst import components, select_profile


class TestGST(unittest.TestCase):
	def setUp(self):
		self.p = Row(company="A", lender="L", effective_from="2026-04-01", treatment="Forward Charge",
			supplier_state="27", place_of_supply="27", sales_template="Local")
		self.local = [Row(account_head=f"Output {key} - A", rate=9) for key in ("CGST", "SGST")]
		self.inter = [Row(account_head="Output IGST - A", rate=18)]

	def test_local_and_rounding(self):
		self.assertEqual(components(self.p, self.local, 100000), {"cgst_amount": 9000, "sgst_amount": 9000})
		self.assertEqual(sum(components(self.p, self.local, 0.06).values()), 0.02)

	def test_interstate(self):
		self.p.place_of_supply = "09"
		self.assertEqual(components(self.p, self.inter, 100000), {"igst_amount": 18000})
		with self.assertRaises(ValueError):
			components(self.p, self.local, 100)

	def test_invalid_ledger(self):
		for rows in (self.inter, self.local[::-1], self.local[:1]):
			with self.assertRaises(ValueError):
				components(self.p, rows, 100)

	def test_reverse_charge(self):
		self.p.treatment = "Reverse Charge"
		with self.assertRaises(ValueError):
			components(self.p, [], 100)
		self.p.sales_template = None
		self.assertEqual(components(self.p, [], 100), {})

	def test_effective_date(self):
		rows = [self.p, Row(company="A", lender="L", effective_from="2027-04-01")]
		self.assertIs(select_profile(rows, "A", "L", "2026-04-01"), self.p)
		self.assertIsNone(select_profile(rows, "B", "L", "2026-04-01"))
		for lender, on in [("M", "2027-04-01"), ("L", "2026-03-31")]:
			with self.assertRaises(ValueError):
				select_profile(rows, "A", lender, on)

	def test_snapshot_and_invoice(self):
		with patch.object(accounting, "profile_taxes", return_value=self.local), patch.object(accounting, "currency", side_effect=float):
			rate, amount, fields = accounting.commission_gst({"gst_profiles": [self.p]}, "A", "L", "2026-05-01", 100)
			self.assertEqual((rate, amount), (18, 18))
			row = frappe._dict(fields, gst_rate=rate)
			with patch.object(frappe, "get_all", return_value=[row]):
				args = accounting.batch_gst(Row(company="A", items=[Row(commission="C")]), None)
			self.assertEqual(args, ("Local", [("Output CGST - A", 9), ("Output SGST - A", 9)], False))
			inv = Row(taxes_and_charges="Local", taxes=[Row(account_head=t.account_head, tax_amount=9) for t in self.local])
			accounting.validate_gst_invoice(inv, *args)
			inv.taxes.reverse()
			with patch.object(accounting, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
				with self.assertRaises(ValueError):
					accounting.validate_gst_invoice(inv, *args)

	def test_reverse_invoice_review(self):
		inv = Row(taxes=[], remarks=accounting.RCM_NOTE)
		accounting.validate_gst_invoice(inv, None, [], True)
		with patch.object(accounting, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
			inv.remarks = ""
			with self.assertRaises(ValueError):
				accounting.validate_gst_invoice(inv, None, [], True)
			inv.remarks = accounting.RCM_NOTE
			inv.taxes = self.local
			with self.assertRaises(ValueError):
				accounting.validate_gst_invoice(inv, None, [], True)

	def test_mixed_batch(self):
		rows = [frappe._dict(gst_treatment=t) for t in ("Forward Charge", "Reverse Charge")]
		with patch.object(frappe, "get_all", return_value=rows), patch.object(accounting, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
			with self.assertRaises(ValueError):
				accounting.batch_gst(Row(items=[Row(commission="A"), Row(commission="B")]), None)

	def test_branch_and_unit_profiles(self):
		d = vars(self.p)
		branch = Row(**d, lender_branch="Pune")
		unit = Row(**d, assigned_unit="U")
		both = Row(**d, assigned_unit="U", lender_branch="Pune")
		rows = [self.p, branch, unit]
		def select(unit, branch):
			return select_profile(rows, "A", "L", "2026-05-01", unit, branch)
		self.assertIs(select("Other", " pune "), branch)
		self.assertIs(select("U", None), unit)
		self.assertIs(select(None, None), self.p)
		with self.assertRaises(ValueError):
			select("U", "Pune")
		rows.append(both)
		self.assertIs(select("U", "Pune"), both)

	def test_automatic_company_templates(self):
		cfg = Row(sales_intrastate_gst="Local", sales_interstate_gst="Inter")
		self.p.sales_template = None
		self.assertEqual(accounting.resolve_sales_profile(self.p, cfg).sales_template, "Local")
		self.p.place_of_supply = "24"
		self.assertEqual(accounting.resolve_sales_profile(self.p, cfg).sales_template, "Inter")
		self.p.treatment = "Reverse Charge"
		self.assertIsNone(accounting.resolve_sales_profile(self.p, cfg).sales_template)

	def test_withholding_separate_from_input(self):
		from dsa_loan_management import purchase_gst
		tax = frappe._dict(account_head="Input IGST", rate=18, tax_amount_after_discount_amount=180, add_deduct_tax="Add")
		tds = frappe._dict(is_tax_withholding_account=1, add_deduct_tax="Deduct")
		with patch.object(purchase_gst, "currency", side_effect=float), patch.object(purchase_gst, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
			purchase_gst.verify_invoice(Row(taxes=[tax, tds]), [("Input IGST", 18, 180)])
			with self.assertRaises(ValueError):
				purchase_gst.verify_invoice(Row(taxes=[tax, tds]), [("Input IGST", 18, 179)])

	def test_registration_review(self):
		from dsa_loan_management.dsa.doctype.dsa_gst_registration import dsa_gst_registration as reg
		from datetime import date
		row = frappe._dict(party_type="Customer", party="L", reviewed_by="reviewer", status="Unregistered",
			state_code="27", valid_from=date(2026, 4, 1), valid_to=date(2026, 9, 30))
		with patch.object(frappe, "get_doc", return_value=row), patch.object(reg, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
			self.assertIs(reg.checked("R", "Customer", "L", "2026-05-01", registered=False), row)
			for party, on, required in [("L", "2026-05-01", True), ("Other", "2026-05-01", False), ("L", "2026-10-01", False)]:
				with self.assertRaises(ValueError):
					reg.checked("R", "Customer", party, on, registered=required)
			row.status = "Pending"
			with self.assertRaises(ValueError):
				reg.checked("R", "Customer", "L", "2026-05-01", registered=False)

	def test_invoice_review_uses_historical_dates(self):
		from datetime import date
		from dsa_loan_management.dsa.report.dsa_gst_invoice_review.dsa_gst_invoice_review import registration
		on = date(2026, 12, 18)
		r = frappe._dict(name="R", status="Pending")
		self.assertEqual(registration([r], on), ("R", "Pending evidence"))
		r.update(dict(status="Registered", reviewed_by="accounts", valid_from="2026-01-01", valid_to="2026-12-17"))
		self.assertEqual(registration([r], on)[1], "Expired before invoice")
		r.valid_to = on
		self.assertEqual(registration([r], on), ("R", "Registered"))
		self.assertEqual(registration([r, r], on), (None, "Multiple registrations"))

	def test_template_populates_before_insert(self):
		from erpnext.controllers.accounts_controller import AccountsController
		for side in ("Sales", "Purchase"):
			master = side + " Taxes and Charges Template"
			inv = frappe._dict(taxes=[], is_new=lambda: False)
			inv.meta = Row(get_field=lambda field: Row(options=master))
			inv.extend = lambda field, rows: inv[field].extend(rows)
			inv.append_taxes_from_master = lambda: AccountsController.append_taxes_from_master(inv)
			with patch("erpnext.controllers.accounts_controller._get_taxes_and_charges", return_value=self.local) as fetch:
				accounting.apply_gst_template(inv, "Local")
				fetch.assert_called_once_with(master, "Local")
				self.assertEqual(inv.taxes, self.local)
			with patch.object(accounting, "_", lambda s: s), patch.object(frappe, "throw", side_effect=ValueError):
				with self.assertRaises(ValueError):
					accounting.apply_gst_template(inv, "Local")
