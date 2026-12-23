"""Isolated regressions. No site connection or document writes."""
import unittest
from types import SimpleNamespace as Row
from unittest.mock import MagicMock, patch

import frappe

from dsa_loan_management import accounting, api, commission
from dsa_loan_management.dashboards import metrics
from dsa_loan_management.dsa.doctype.dsa_commission_invoice import dsa_commission_invoice as batch
from dsa_loan_management.dsa.doctype.dsa_franchise_settlement.dsa_franchise_settlement import DSAFranchiseSettlement
from dsa_loan_management.dsa.doctype.dsa_lender_payout_statement.dsa_lender_payout_statement import DSALenderPayoutStatement
from dsa_loan_management.dsa.doctype.dsa_commission_settlement.dsa_commission_settlement import DSACommissionSettlement


class TestBalances(unittest.TestCase):
	def setUp(self):
		self.precision = self.enterContext(patch.object(accounting, "get_currency_precision", return_value=2))
		self.enterContext(patch.object(frappe, "get_system_settings", return_value="Commercial Rounding"))
		self.db = self.enterContext(patch.object(frappe, "db", MagicMock()))
		self.doc = self.enterContext(patch.object(frappe, "get_doc"))
		self.enterContext(patch.object(frappe, "throw", side_effect=frappe.ValidationError))
		self.ledger = self.enterContext(patch.object(commission, "_ledger"))
		self.enterContext(patch.object(api, "_", str))
		self.enterContext(patch.object(accounting, "_", str))

	def test_currency_and_minor_units(self):
		self.assertEqual(accounting.currency(3.456), 3.46)
		self.assertEqual(accounting.allocate_invoice(10, [3.3]*3), [3.34, 3.33, 3.33])
		self.precision.return_value = 3
		self.assertEqual(accounting.allocate_invoice(1, [.5]*3), [.334, .333, .333])
		self.assertEqual(accounting.invoice_due(Row(rounded_total=0, grand_total=3.456)), 3.456)

	def test_rounding_delta_in_both_directions_and_reversal(self):
		for amount, posted in [(10.5, 10), (10.6, 11)]:
			b = Row(name="B", lender="L", sales_invoice="SI")
			item = Row(commission="C")
			c = Row(status="Accrued", commission_invoice="B", invoice_total=amount, received_amount=0,
					tds_deducted=0, disbursement="D")
			self.db.get_value.return_value = c
			batch._sync_receivable(b, item, posted, "2026-12-18")
			row = self.ledger.call_args.kwargs
			self.assertAlmostEqual(row["debit"] - row["credit"], posted-amount)
			self.assertEqual(self.db.set_value.call_args.args[2]["outstanding_amount"], posted)
			c.status, c.invoice_total = "Invoiced", posted
			batch._sync_receivable(b, item, amount, "2026-12-18", reverse=True)
			row = self.ledger.call_args.kwargs
			self.assertAlmostEqual(row["debit"] - row["credit"], amount-posted)

	def test_partial_payment_and_overallocation(self):
		for dt in ("Sales Invoice", "Purchase Invoice"):
			self.db.get_value.return_value = frappe._dict(company="Co", docstatus=1, outstanding_amount=99.6)
			self.assertEqual(accounting.payment_amount(dt,"I","Co",30.125,{}), 30.13)
			self.assertTrue(self.db.get_value.call_args.kwargs["for_update"])
			with self.assertRaises(frappe.ValidationError):
				accounting.payment_amount(dt,"I","Co",100,{})
		with self.assertRaises(frappe.ValidationError):
			accounting.verify_allocation(Row(references=[], unallocated_amount=1), "I", 1)

	def test_posted_batch_uses_erp_total_once(self):
		self.doc.return_value = Row(name="B", company="Co", sales_invoice="I",
			items=[Row(line_total=60.3), Row(line_total=40.3)])
		inv = Row(docstatus=1, company="Co", grand_total=100.6, rounded_total=101,
				  dsa_commission_invoice="B", posting_date="2026-12-18")
		self.db.get_value.side_effect = ["Invoice Drafted", inv, "Invoiced"]
		with patch.object(batch, "_sync_receivable") as sync:
			batch.mark_invoiced("B")
			batch.mark_invoiced("B")
			self.assertEqual(sync.call_count, 2)
			self.assertEqual(sum(call.args[2] for call in sync.call_args_list), 101)
			self.assertEqual(self.db.set_value.call_args.args[2]["invoice_total"], 101)

	def test_scoped_card_refresh_preserves_custom_filters(self):
		import json
		from dsa_loan_management.setup import dashboards

		self.db.exists.return_value = True
		self.db.get_value.side_effect = [json.dumps([["DSA Commission","status","!=","Cancelled"]]), "[]", "[]"]
		dashboards.reconcile_standard_cards(commission_only=True)
		self.db.set_value.assert_called_once()
		self.assertEqual(json.loads(self.db.set_value.call_args.args[-1])[0][2:], ["not in",["Cancelled","Superseded"]])

	def test_partial_receipt(self):
		self.doc.return_value = Row(name="C", invoice_total=100, received_amount=12.1, tds_deducted=0, disbursement="D")
		st = Row(name="S", lender="L", receipt_reference="R", receipt_date="2026-12-18", db_set=MagicMock(),
				 items=[Row(name="I", commission="C", applied_amount=40.23, tds_amount=0)])
		with patch.object(accounting, "post_lender_receipts", return_value=["PE"]):
			DSALenderPayoutStatement.on_submit(st)
		self.assertEqual(st.items[0].posted, 1)
		values = self.db.set_value.call_args_list[0].args[2]
		self.assertEqual((values["status"], values["outstanding_amount"]), ("Partially Received",47.67))

	def test_partial_beneficiary(self):
		self.doc.return_value = Row(name="R", amount=100.1, paid_amount=0, beneficiary_doctype="DSA Agent", beneficiary="A")
		DSACommissionSettlement._apply(Row(name="S", posting_date="2026-12-18"),
			Row(commission="C", share_row="R", amount=33.33), 1)
		self.assertEqual(self.db.set_value.call_args.args[2]["outstanding_amount"], 66.77)

	def test_franchise_cumulative_rounding(self):
		inv = Row(grand_total=99.6, rounded_total=100, outstanding_amount=60)
		self.db.get_value.return_value = inv
		share = Row(name="S", amount=99.6, paid_amount=0)
		self.doc.return_value = share
		st = Row(name="F", purchase_invoice="PI", payments=[], franchise_entity="X", flags=Row(),
				 items=[Row(share_row="S", gross_share=99.6, net_amount=99.6, commission="C")],
				 append=MagicMock(), save=MagicMock())
		DSAFranchiseSettlement._sync_after_payment(st,"PE",40,"2026-12-18","REF")
		self.assertEqual(st.status, "Partially Paid")
		share.paid_amount = self.db.set_value.call_args.args[2]["paid_amount"]
		self.assertEqual(share.paid_amount, 39.84)
		st.payments.append(Row(amount=40))
		inv.outstanding_amount = 0
		DSAFranchiseSettlement._sync_after_payment(st,"PE2",60,"2026-12-18","REF2")
		self.assertEqual(st.status, "Paid")
		self.assertEqual(self.db.set_value.call_args.args[2]["outstanding_amount"], 0)

	def test_earned_ignores_history(self):
		def total(ctx, dt, field, filters, **kwargs):
			self.assertEqual(filters[0][:3], [dt,"status","not in"])
			return sum(n for status,n in [("Superseded",15),("Cancelled",12),("Received",9),("Accrued",4)]
					   if status not in filters[0][3])
		with patch.object(metrics, "total", total):
			self.assertEqual(metrics.commission_earned(None), 13)




	def close(self, versions, shares=(), balance=0):
		rows = [Row(application="A", name="C"+d, disbursement=d, status=status, invoice_total=100,
					received_amount=100, tds_deducted=0, outstanding_amount=0, sales_invoice="I",
					commission_invoice="B", company="Co") for d,status in versions]
		def sql(query, params, **kwargs):
			if "tabDSA Loan Disbursement" in query:
				return ["1","2"]
			if "tabDSA Commission Ledger" in query:
				return [0]
			if "tabDSA Commission`" in query:
				self.assertIn("status not in", query)
				return [r for r in rows if r.status not in params[-1]]
			return shares if "tabDSA Commission Share" in query else []
		self.db.sql.side_effect = sql
		self.db.get_value.side_effect = lambda dt,*a,**k: "Disbursed" if dt == "DSA Loan Application" else Row(
			docstatus=1, outstanding_amount=balance, company="Co", dsa_commission_invoice="B")
		self.db.exists.return_value = False
		with patch.object(frappe, "has_permission"), patch.object(api.permissions, "assert_role"), patch.object(api.workflow, "transition") as move:
			result = api.close_application("A")
			move.assert_called_once_with("A","Closed","Closed",system=True)
			return result

	def test_missing_duplicate_and_unpaid(self):
		for versions in [[], [("1","Received")], [("1","Received")]*2,
						 [("1","Received"),("2","Invoiced")]]:
			with self.assertRaises(frappe.ValidationError):
				self.close(versions)

	def test_obligations_block_closure(self):
		ok = [("1","Received"),("2","Received")]
		with self.assertRaises(frappe.ValidationError):
			self.close(ok,[Row(status="Accrued")])
		with self.assertRaises(frappe.ValidationError):
			self.close(ok,balance=.01)

	def test_settled_multiple_with_history(self):
		self.assertEqual(self.close([("1","Received"),("1","Superseded"),("2","Cancelled"),("2","Received")]),"Closed")

