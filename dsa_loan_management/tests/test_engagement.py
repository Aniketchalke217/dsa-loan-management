import unittest
from types import SimpleNamespace
from unittest.mock import patch

from dsa_loan_management import engagement
from dsa_loan_management.dashboards import metrics


class TestLeadEngagement(unittest.TestCase):
	def test_standard_view_preserves_columns(self):
		data = {"columns": [{"key": "status"}, {"key": "source"}], "rows": ["status", "source"]}
		for _ in range(2):
			engagement.add_column(data)
		self.assertEqual([c["key"] for c in data["columns"]], ["status", "lead_temperature", "source"])
		self.assertEqual(data["rows"].count("lead_temperature"), 1)

	def test_detail_fields_are_idempotent(self):
		fields = ["lead_owner", "source"]
		layout = [{"columns": [{"fields": fields}]}]
		for _ in range(2):
			engagement.add_details(layout, "Side Panel")
		self.assertEqual(fields[1], "lead_temperature")
		self.assertEqual(len(set(fields)), len(fields))
		self.assertIn("dsa_last_contacted", fields)

	def test_blank_counts_are_unassessed(self):
		rows = [SimpleNamespace(k=k, c=c) for k, c in [("Cold", 2), ("", 3), (None, 1), ("Hot", 5)]]
		with patch.object(metrics, "group", return_value=rows):
			result = metrics.c_lead_temperature(None)
		self.assertEqual(result["labels"], ["Hot", "Warm", "Cold", "Unassessed"])
		self.assertEqual(result["datasets"][0]["values"], [5, 0, 2, 4])
