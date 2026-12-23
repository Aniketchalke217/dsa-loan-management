"""Pure tests: python -m unittest dsa_loan_management.tests.test_dashboard_calc"""
import unittest
from datetime import date, datetime

from dsa_loan_management.dashboards import calc


class TestCalc(unittest.TestCase):
	def test_periods(self):
		t = date(2026, 12, 9)
		self.assertEqual(calc.period_bounds("This Financial Year", t), (date(2026, 4, 1), t))
		self.assertEqual(calc.period_bounds("This Financial Year", date(2027, 2, 3)), (date(2026, 4, 1), date(2027, 2, 3)))
		self.assertEqual(calc.period_bounds("Last Month", t), (date(2026, 11, 1), date(2026, 11, 30)))
		self.assertEqual(calc.period_bounds("This Quarter", t), (date(2026, 10, 1), t))
		self.assertEqual(calc.period_bounds("Last 30 Days", t), (date(2026, 11, 10), t))
		self.assertEqual(calc.period_bounds("Last 12 Months", t), (date(2026, 1, 1), t))
		self.assertEqual(calc.period_bounds("All Time", t), (None, None))
		self.assertEqual(calc.period_bounds("Last Month", date(2026, 1, 5)), (date(2025, 12, 1), date(2025, 12, 31)))
		self.assertEqual(calc.period_bounds("This Month", t, date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 1, 1), date(2026, 1, 31)))
		with self.assertRaises(ValueError):
			calc.period_bounds(None, t, date(2026, 2, 1), date(2026, 1, 1))
		with self.assertRaises(ValueError):
			calc.period_bounds("Bogus", t)

	def test_pct_and_avg(self):
		self.assertEqual(calc.pct(1, 3), 33.3)
		self.assertEqual(calc.pct(5, 0), 0.0)
		self.assertEqual(calc.avg_days([(datetime(2026, 1, 1, 0), datetime(2026, 1, 3, 12)), (None, datetime(2026, 1, 2)), (datetime(2026, 1, 5), datetime(2026, 1, 1))]), 2.5)
		self.assertIsNone(calc.avg_days([]))
		self.assertEqual(calc.avg_days([(date(2026, 1, 1), date(2026, 1, 11))]), 10.0)

	def test_monthly_buckets(self):
		labels, series = calc.bucket_monthly([date(2026, 10, 3), datetime(2026, 10, 20, 9), date(2026, 12, 1), None, date(2025, 1, 1)], date(2026, 10, 1), date(2026, 12, 9))
		self.assertEqual(labels, ["Oct 2026", "Nov 2026", "Dec 2026"])
		self.assertEqual(series, [2, 0, 1])
		_, s2 = calc.bucket_monthly([date(2026, 11, 3)], date(2026, 10, 1), date(2026, 12, 9), values=[2500000])
		self.assertEqual(s2, [0, 2500000.0, 0])

	def test_definitions_are_consistent(self):
		self.assertTrue(set(calc.TERMINAL_APP) <= set(calc.APP_STATUS_ORDER))
		self.assertNotIn("Disbursed", calc.TERMINAL_APP)           # disbursed loans remain active until closure
		self.assertIn("Disbursed", calc.IN_PROGRESS_EXCLUDE)
		self.assertTrue(set(calc.SANCTIONED_PLUS) >= set(calc.DISBURSED_PLUS))
		self.assertFalse(set(calc.DOC_PHASE) & set(calc.CREDIT_PHASE))
		self.assertTrue(set(calc.OPEN_RECEIVABLE) < set(calc.INVOICED_COMMISSION))

	def test_top_n_collapses_tail(self):
		rows = [{"label": f"u{i}", "apps": i, "amount": i * 10} for i in range(1, 15)]
		out = calc.top_n(rows, "apps", 10)
		self.assertEqual(len(out), 11)
		self.assertEqual(out[-1]["label"], "Others")
		self.assertEqual(sum(r["apps"] for r in out), sum(r["apps"] for r in rows))


if __name__ == "__main__":
	unittest.main()
