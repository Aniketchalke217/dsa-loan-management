"""Lender API integration interface (no concrete lender integrations ship with this app).

Register providers in hooks.py:  dsa_lender_providers = {"hdfc_api": "my_app.hdfc.HdfcProvider"}
and set DSA Lender > Integration Mode = API, Integration Provider Key = hdfc_api.
"""
from __future__ import annotations

import frappe
from frappe import _


class LenderIntegrationError(frappe.ValidationError):
	pass


class LenderProvider:
	def __init__(self, lender):
		self.lender = lender

	def submit_application(self, bank_link, application) -> dict:
		"""Return {'lender_reference': str}"""
		raise NotImplementedError

	def fetch_status(self, bank_link) -> dict:
		"""Return {'status': one of DSA Application Bank Link statuses or None, 'queries': [...]}"""
		raise NotImplementedError


def get_provider(lender_name):
	lender = frappe.get_cached_doc("DSA Lender", lender_name)
	if lender.integration_mode != "API":
		return None
	registry = {}
	for hook in frappe.get_hooks("dsa_lender_providers") or []:
		registry.update(hook if isinstance(hook, dict) else {})
	path = registry.get(lender.integration_provider or "")
	if not path:
		raise LenderIntegrationError(_("Lender provider '{0}' is not registered.").format(lender.integration_provider))
	return frappe.get_attr(path)(lender)
