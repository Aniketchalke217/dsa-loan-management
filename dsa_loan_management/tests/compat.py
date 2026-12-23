"""Test base class compatible across Frappe v15/v16 test APIs."""
import frappe

try:  # Frappe v16
	from frappe.tests import IntegrationTestCase
except ImportError:  # pragma: no cover - older Frappe
	from frappe.tests.utils import FrappeTestCase as DSATestCase
else:
	class DSATestCase(IntegrationTestCase):
		def run(self, result=None):
			# Frappe rolls back per class. Release unique company mappings per
			# test, including when a subclass fails during fixture setup.
			self.addCleanup(frappe.db.rollback)
			return super().run(result)

__all__ = ["DSATestCase"]
