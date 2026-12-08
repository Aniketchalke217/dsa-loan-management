"""Test base class compatible across Frappe v15/v16 test APIs."""
try:  # Frappe v16
	from frappe.tests import IntegrationTestCase as DSATestCase
except ImportError:  # pragma: no cover - older Frappe
	from frappe.tests.utils import FrappeTestCase as DSATestCase

__all__ = ["DSATestCase"]
