"""Focused workflow, contract and settlement regressions without site writes."""
import unittest
from datetime import date
from types import SimpleNamespace as Row
from unittest.mock import MagicMock, patch

import frappe

from dsa_loan_management import accounting, accounting_audit, api, checklist, commission, workflow
from dsa_loan_management.dsa.doctype.dsa_commission_rule.dsa_commission_rule import DSACommissionRule
from dsa_loan_management.dsa.doctype.dsa_franchise_settlement.dsa_franchise_settlement import DSAFranchiseSettlement
from dsa_loan_management.dsa.doctype.dsa_risk_assessment.dsa_risk_assessment import DSARiskAssessment
from dsa_loan_management.utils import finance


class TestStabilization(unittest.TestCase):
	def setUp(self):
		self.db = self.enterContext(patch.object(frappe, "db", MagicMock()))
		self.db.exists.return_value = False
		self.enterContext(patch.object(frappe, "session", Row(user="checker")))
		self.roles = self.enterContext(patch.object(frappe, "get_roles", return_value=["Credit Manager"]))
		self.enterContext(patch.object(frappe, "has_permission", return_value=True))
		self.enterContext(patch.object(frappe, "throw", side_effect=frappe.ValidationError))
		self.enterContext(patch.object(workflow, "_log"))
		for module in (accounting, workflow, api, commission, DSARiskAssessment, DSACommissionRule, DSAFranchiseSettlement):
			self.enterContext(patch(f"{module.__module__ if isinstance(module, type) else module.__name__}._", str))

	def test_resume_uses_held_stage(self):
		self.db.get_value.side_effect = ["On Hold", "Lender Submission"]
		workflow.transition("A", "Resume", system=False)
		self.assertEqual(self.db.set_value.call_args.args[2]["status"], "Lender Submission")

	def test_no_fallback_when_hold_log_invalid(self):
		self.db.get_value.side_effect = ["On Hold", "Closed"]
		with self.assertRaises(frappe.ValidationError):
			workflow.transition("A", "Resume", system=False)
		self.db.set_value.assert_not_called()

	def test_partial_funding_cannot_be_cancelled_via_hold(self):
		doc = Row(status="On Hold", disbursed_amount=1, has_permission=lambda _: True)
		self.assertEqual(workflow.control_actions(doc), ["Resume"])
		self.db.get_value.return_value = "On Hold"
		self.db.exists.return_value = True
		with self.assertRaises(frappe.ValidationError):
			workflow.transition("A", "Cancelled", "reason", system=False)
		self.roles.return_value = ["Telecaller"]
		self.assertFalse(workflow.control_actions(doc))

	def test_invalid_start_has_no_checklist_side_effect(self):
		self.db.get_value.return_value = "Risk Assessment"
		with patch.object(checklist, "generate_checklist") as generate:
			with self.assertRaises(frappe.ValidationError):
				api.start_processing("A")
			generate.assert_not_called()

	def test_optional_only_advances_both_edges(self):
		self.db.get_value.return_value = "Document Collection"
		with patch.object(frappe, "get_all", return_value=[Row(is_mandatory=0)]), patch.object(workflow, "transition") as move:
			checklist.update_progress("A")
			self.assertEqual([c.args[1] for c in move.call_args_list], ["Document Verification", "Credit Verification"])

	def test_reopening_resets_rejection(self):
		self.db.get_value.return_value = "Internally Rejected"
		workflow.transition("A", "Risk Assessment", system=False)
		self.assertEqual(self.db.set_value.call_args.args[2]["internal_approval_status"], "Pending")

	def test_new_decision_requires_reopen_and_no_live_approval(self):
		doc = Row(doctype="DSA Risk Assessment", application="A", name="R", internal_decision="Rejected")
		self.db.get_value.side_effect = ["Internally Rejected", "Risk Assessment", "prior", "Risk Assessment", None]
		for _ in range(2):
			with self.assertRaises(frappe.ValidationError):
				DSARiskAssessment.before_submit(doc)
		DSARiskAssessment.before_submit(doc)
		self.assertEqual(self.db.get_value.call_args.args[1]["internal_decision"], "Approved")

	def test_equal_priority_is_ambiguous_only_at_winning_rank(self):
		rules = [{"name": "A"}, {"name": "B"}]
		with self.assertRaises(ValueError):
			finance.select_rule(rules, {}, date.today())
		rules.append({"name": "C", "lender": "L"})
		self.assertEqual(finance.select_rule(rules, {"lender": "L"}, date.today())["name"], "C")

	def test_inclusive_slab_boundary(self):
		doc = frappe._dict(rule_type="Lender Commission", calculation_base="Disbursed Amount", value=0)
		doc.slabs = [frappe._dict(min_amount=0, max_amount=10, value=1), frappe._dict(min_amount=10, value=2)]
		with self.assertRaises(frappe.ValidationError):
			DSACommissionRule.validate(doc)

	def test_stale_recalculation_cannot_replace_successor(self):
		def raise_requested_error(message, exc=frappe.ValidationError):
			raise exc(message)

		frappe.throw.side_effect = raise_requested_error
		with patch.object(commission, "active_commission", return_value="C2"):
			with self.assertRaises(frappe.TimestampMismatchError):
				commission.supersede_and_recreate("D", "retry", expected_commission="C1")
		self.db.set_value.assert_not_called()

	def test_adjusted_version_is_preserved(self):
		self.db.get_value.return_value = "adjustment"
		with patch.object(commission, "active_commission", return_value="C"):
			with self.assertRaises(frappe.ValidationError):
				commission.supersede_and_recreate("D", "recalculate")
		self.db.set_value.assert_not_called()

	def test_duplicate_franchise_share(self):
		self.db.get_value.return_value = "Franchise"
		doc = Row(period_from=date.today(), period_to=date.today(), franchise_entity="F", items=[Row(share_row="X")]*2)
		with self.assertRaises(frappe.ValidationError):
			DSAFranchiseSettlement.validate(doc)

	def test_empty_scope_never_queries_unlinked_payments(self):
		with patch.object(frappe, "get_all") as query:
			self.assertEqual(accounting_audit._linked_vouchers("Payment Entry", {"dsa_statement": []}, []), [])
			query.assert_not_called()

	def test_approval_cannot_be_set_or_undone_by_normal_save(self):
		for old, new in [("Draft", "Approved"), ("Approved", "Draft"), ("Approved", "Approved")]:
			doc = Row(status=new, get_doc_before_save=lambda: Row(status=old))
			with self.assertRaises(frappe.ValidationError):
				accounting.guard_approval_save(doc)

	def test_gst_template_rejects_compounding(self):
		cfg = Row(sales_taxes_template="T")
		tax = Row(charge_type="On Previous Row Total", included_in_print_rate=0, rate=1)
		with patch.object(accounting, "company_config", return_value=cfg), patch.object(
			frappe, "get_doc", return_value=Row(company="C", taxes=[tax])
		):
			with self.assertRaises(frappe.ValidationError):
				accounting.gst_rate_for("C")
