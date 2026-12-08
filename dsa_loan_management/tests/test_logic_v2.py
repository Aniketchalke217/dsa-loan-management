"""Pure-logic tests (no Frappe needed): python -m unittest dsa_loan_management.tests.test_logic_v2"""
import unittest

from dsa_loan_management import aggregate as a
from dsa_loan_management.utils import finance as f


def L(lender, status, ds="Not Started"):
	return {"lender": lender, "status": status, "disbursement_status": ds}


class TestAggregation(unittest.TestCase):
	def test_mixed_outcomes_x_query_y_sanction_z_reject(self):
		links = [L("X", "Query Raised"), L("Y", "Sanctioned"), L("Z", "Rejected")]
		self.assertEqual(a.derive_status(links), "Sanctioned")
		self.assertEqual(a.summary_text(links), "X: Query Raised; Y: Sanctioned; Z: Rejected")
		# the inputs are untouched: every lender keeps its own status
		self.assertEqual([l["status"] for l in links], ["Query Raised", "Sanctioned", "Rejected"])

	def test_all_rejected_only_when_every_live_link_dead(self):
		self.assertEqual(a.derive_status([L("X", "Rejected"), L("Y", "Withdrawn")]), "Rejected")
		self.assertEqual(a.derive_status([L("X", "Withdrawn")]), "Internally Approved")
		self.assertEqual(a.derive_status([L("X", "Rejected"), L("Y", "Submitted")]), "Lender Submission")

	def test_drafts_ignored(self):
		self.assertIsNone(a.derive_status([L("X", "Draft")]))

	def test_progression(self):
		self.assertEqual(a.derive_status([L("X", "Agreement Pending")]), "Agreement Processing")
		self.assertEqual(a.derive_status([L("X", "Agreement Executed")]), "Ready for Disbursement")
		self.assertEqual(a.derive_status([L("X", "Partially Disbursed", "Partially Disbursed")]), "Partially Disbursed")

	def test_first_disbursement_is_not_full(self):
		self.assertEqual(a.derive_status([L("X", "Partially Disbursed", "Partially Disbursed"), L("Y", "Sanctioned")]), "Partially Disbursed")

	def test_two_lenders_each_disbursed(self):
		both = [L("X", "Disbursed", "Fully Disbursed"), L("Y", "Disbursed", "Fully Disbursed")]
		self.assertEqual(a.derive_status(both), "Disbursed")
		one_partial = [L("X", "Disbursed", "Fully Disbursed"), L("Y", "Partially Disbursed", "Partially Disbursed")]
		self.assertEqual(a.derive_status(one_partial), "Partially Disbursed")
		self.assertEqual(a.derive_status(both + [L("Z", "Sanctioned")]), "Disbursed")  # an un-accepted offer does not block "Disbursed"


class TestCommissionHelpers(unittest.TestCase):
	def test_slabs(self):
		slabs = [{"min_amount": 0, "max_amount": 1000000, "calculation_type": "Percentage", "value": 1.0},
				 {"min_amount": 1000001, "max_amount": 0, "calculation_type": "Percentage", "value": 1.5}]
		self.assertEqual(f.pick_slab(slabs, 500000)["value"], 1.0)
		self.assertEqual(f.pick_slab(slabs, 9000000)["value"], 1.5)
		self.assertIsNone(f.pick_slab([{"min_amount": 10, "max_amount": 20, "value": 1}], 5))
		self.assertEqual(f.calc_commission(2000000, "Percentage", f.pick_slab(slabs, 2000000)["value"]), 30000.0)

	def test_allocation_adds_up_exactly(self):
		parts = f.allocate_proportionally(100, [1, 1, 1])
		self.assertEqual(round(sum(parts), 2), 100.0)
		self.assertEqual(f.allocate_proportionally(0, [1, 2]), [0.0, 0.0])

	def test_variance(self):
		self.assertEqual(f.variance(1000, 1000), (0.0, "Match"))
		self.assertEqual(f.variance(1000, 900), (-100.0, "Short Payment"))
		self.assertEqual(f.variance(1000, 1100), (100.0, "Excess Payment"))

	def test_snapshots_are_independent_of_later_rule_changes(self):
		rule = {"calculation_type": "Percentage", "value": 1.0}
		snap = f.calc_commission(1000000, rule["calculation_type"], rule["value"])
		rule["value"] = 2.0  # rule edited later
		self.assertEqual(snap, 10000.0)

	def test_partial_receipt_ratio_release(self):
		# 40% of the invoice received -> 40% of a 10,000 franchise share is releasable; after paying 4,000 nothing more yet
		self.assertEqual(f.releasable_amount(10000, 0, 0.4), 4000.0)
		self.assertEqual(f.releasable_amount(10000, 4000, 0.4), 0.0)
		self.assertEqual(f.releasable_amount(10000, 4000, 1.0), 6000.0)


class TestPermissionHelpers(unittest.TestCase):
	def test_mask_never_returns_short_values(self):
		import sys, types
		sys.modules.setdefault("frappe", types.SimpleNamespace(local=types.SimpleNamespace(), get_roles=lambda u=None: [], session=types.SimpleNamespace(user="x"),
								PermissionError=Exception, _=lambda s: s, throw=lambda *a, **k: None, db=None, get_meta=None))
		try:
			from dsa_loan_management.permissions import mask
		except Exception:  # pragma: no cover - import needs real frappe
			self.skipTest("permissions needs frappe import")
		self.assertEqual(mask("ABCDE1234F"), "XXXXXX234F")
		self.assertEqual(mask("123"), "XXX")
		self.assertEqual(mask(None), "")


if __name__ == "__main__":
	unittest.main()
