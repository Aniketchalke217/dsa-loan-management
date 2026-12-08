"""Pure-logic tests. Run anywhere: python -m unittest dsa_loan_management.tests.test_finance"""
import unittest
from datetime import date

from dsa_loan_management.utils import finance as f


class TestFinance(unittest.TestCase):
	def test_emi(self):
		self.assertEqual(f.calc_emi(1000000, 8.5, 240), 8678.23)
		self.assertEqual(f.calc_emi(120000, 0, 12), 10000.0)
		self.assertEqual(f.calc_emi(0, 8, 12), 0.0)

	def test_ratio(self):
		self.assertEqual(f.calc_ratio_pct(25000, 100000), 25.0)
		self.assertEqual(f.calc_ratio_pct(1, 0), 0.0)

	def test_commission_percentage_fixed_caps(self):
		self.assertEqual(f.calc_commission(5000000, "Percentage", 0.75), 37500.0)
		self.assertEqual(f.calc_commission(5000000, "Fixed", 10000), 10000.0)
		self.assertEqual(f.calc_commission(100000, "Percentage", 1, min_amount=5000), 5000.0)
		self.assertEqual(f.calc_commission(5000000, "Percentage", 1, max_amount=30000), 30000.0)
		with self.assertRaises(ValueError):
			f.calc_commission(1, "Other", 1)

	def test_rule_selection_specificity_priority_validity(self):
		rules = [
			{"name": "all", "is_active": 1, "priority": 10},
			{"name": "lender", "is_active": 1, "lender": "HDFC"},
			{"name": "lender+prod", "is_active": 1, "lender": "HDFC", "loan_product": "Home"},
			{"name": "other", "is_active": 1, "lender": "SBI"},
			{"name": "expired", "is_active": 1, "lender": "HDFC", "loan_product": "Home", "valid_to": "2020-01-01"},
			{"name": "off", "is_active": 0, "lender": "HDFC", "loan_product": "Home"},
		]
		ctx = {"lender": "HDFC", "loan_product": "Home"}
		self.assertEqual(f.select_rule(rules, ctx, date(2026, 12, 5))["name"], "lender+prod")
		self.assertEqual(f.select_rule(rules, {"lender": "ICICI"}, date(2026, 12, 5))["name"], "all")
		self.assertIsNone(f.select_rule([rules[3]], ctx, date(2026, 12, 5)))

	def test_rule_priority_tiebreak(self):
		rules = [{"name": "b", "lender": "X", "priority": 20}, {"name": "a", "lender": "X", "priority": 5}]
		self.assertEqual(f.select_rule(rules, {"lender": "X"}, date(2026, 1, 1))["name"], "a")

	def test_releasable(self):
		self.assertEqual(f.releasable_amount(1000, 0, 0.5), 500.0)
		self.assertEqual(f.releasable_amount(1000, 600, 0.5), 0.0)
		self.assertEqual(f.releasable_amount(1000, 100, 2), 900.0)

	def test_risk_scoring(self):
		s, c, e, _ = f.score_risk(780, 30, 60, income_verified=True, employment_verified=True)
		self.assertEqual((s, c, e), (0, "Low", "Eligible"))
		s, c, e, r = f.score_risk(600, 60, 90)
		self.assertEqual(e, "Not Eligible")
		self.assertIn("FOIR above limit", r)

	def test_eligibility(self):
		prod = {"min_loan_amount": 100000, "max_loan_amount": 5000000, "min_tenure_months": 12, "max_tenure_months": 300,
				"geography": [{"state": "Maharashtra", "is_serviceable": 1}],
				"eligibility": [{"employment_type": "Salaried", "min_monthly_income": 30000, "min_credit_score": 700}]}
		ok_ctx = {"amount": 2000000, "tenure_months": 240, "state": "Maharashtra", "employment_type": "Salaried",
				  "monthly_income": 50000, "credit_score": 750}
		self.assertEqual(f.check_eligibility(ok_ctx, prod), (True, []))
		ok, why = f.check_eligibility({**ok_ctx, "state": "Goa", "monthly_income": 10000}, prod)
		self.assertFalse(ok)
		self.assertIn("Location not serviceable by lender", why)
		ok, why = f.check_eligibility({**ok_ctx, "employment_type": "Retired"}, prod)
		self.assertIn("Employment type not accepted by lender", why)
		prod["geography"].append({"state": "Maharashtra", "city": "Pune", "is_serviceable": 0})
		ok, why = f.check_eligibility({**ok_ctx, "city": "Pune"}, prod)
		self.assertIn("Location explicitly excluded by lender", why)

	def test_age(self):
		self.assertEqual(f.age_on(date(1990, 6, 15), date(2026, 6, 14)), 35)
		self.assertEqual(f.age_on(date(1990, 6, 15), date(2026, 6, 15)), 36)


if __name__ == "__main__":
	unittest.main()
