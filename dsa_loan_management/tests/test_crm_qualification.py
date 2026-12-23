import unittest
from unittest.mock import MagicMock, patch

import frappe

from dsa_loan_management import qualification
from dsa_loan_management.setup.crm import merge_layout


class TestCRMQualification(unittest.TestCase):
	def test_quick_entry_preserves_existing_fields(self):
		layout = [{"columns": [{"fields": ["status", "lead_owner"]}]}]
		for _ in range(2):
			merge_layout(layout, "Quick Entry")
		self.assertEqual(layout[0]["columns"][0]["fields"], ["status", "lead_owner", "source"])

	def test_sections_are_idempotent(self):
		layout = [{"sections": [{"columns": [{"fields": ["dsa_origin_unit"]}]}]}]
		for _ in range(2):
			merge_layout(layout, "Data Fields")
		keys = [key for s in layout[0]["sections"] for c in s["columns"] for key in c["fields"]]
		self.assertEqual(len(set(keys)), len(keys))
		self.assertIn("dsa_consent", keys)
		self.assertIn("dsa_business_model", keys)

	def test_qualification_requires_consent(self):
		doc = MagicMock(status="Qualified")
		doc.get_doc_before_save.return_value = None
		doc.get.side_effect = dict(dsa_assigned_unit="Branch", source="Walk In", dsa_loan_product="Home",
			dsa_requested_amount=100, dsa_interest="Interested", dsa_duplicate_check="Clear",
			dsa_qualification_remarks="Reviewed").get
		with patch.object(frappe, "throw", side_effect=frappe.ValidationError) as fail, self.assertRaises(frappe.ValidationError):
			qualification.validate(doc)
		self.assertIn("consent", fail.call_args.args[0])
