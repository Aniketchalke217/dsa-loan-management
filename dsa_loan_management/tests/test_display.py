import unittest
from unittest.mock import patch

from dsa_loan_management import display
from dsa_loan_management.setup.crm import merge_layout


class TestDisplay(unittest.TestCase):
	def test_sidebar_only_replaces_dsa_info(self):
		layout = [{"name": "details", "columns": [{"fields": ["source"]}]},
				  {"name": "dsa_info_section", "columns": [{"fields": ["dsa_business_owner"]}]}]
		for _ in range(2):
			merge_layout(layout, "Side Panel")
		self.assertEqual(layout[0]["columns"][0]["fields"], ["source"])
		keys = layout[1]["columns"][0]["fields"]
		self.assertEqual(keys.count("dsa_business_owner_display"), 1)
		self.assertIn("dsa_assigned_unit_display", keys)
		self.assertNotIn("dsa_business_owner", keys)

	def test_name_does_not_replace_saved_key(self):
		rows = [{"lender": "L1"}, {"lender": "L2"}]
		with patch.object(display, "labels", return_value={"L1": "Example Bank"}):
			display.add_names(rows, "lender", "DSA Lender")
		self.assertEqual(rows[0], {"lender": "L1", "lender_title": "Example Bank"})
		self.assertEqual(rows[1]["lender_title"], "L2")
