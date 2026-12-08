"""Credit bureau integration interface.

Nothing here talks to a real bureau. 'Manual' means analysts enter the report. To add a real provider
(CIBIL, Experian, Equifax, CRIF) implement CreditBureauProvider and register it in hooks.py:

    dsa_credit_bureau_providers = {"my_cibil": "my_app.cibil.MyCibilProvider"}

and set DSA Settings > Credit Bureau Integration > Mode = API, Provider Key = my_cibil.
"""
from __future__ import annotations

import frappe
from frappe import _


class ProviderNotConfigured(frappe.ValidationError):
	pass


class CreditBureauProvider:
	key = "base"

	def __init__(self, settings):
		self.settings = settings

	def is_configured(self) -> bool:
		raise NotImplementedError

	def request_report(self, request) -> dict:
		"""Return {'provider_reference': str, 'report': dict|None}. Report dict keys follow DSA Credit Bureau Report."""
		raise NotImplementedError


def get_provider():
	s = frappe.get_cached_doc("DSA Settings")
	if s.credit_bureau_mode != "API":
		return None
	registry = {}
	for hook in frappe.get_hooks("dsa_credit_bureau_providers") or []:
		registry.update(hook if isinstance(hook, dict) else {})
	path = registry.get(s.credit_bureau_provider or "")
	if not path:
		raise ProviderNotConfigured(_("Credit bureau provider '{0}' is not registered. See docs/INTEGRATIONS.md.")
									.format(s.credit_bureau_provider))
	provider = frappe.get_attr(path)(s)
	if not provider.is_configured():
		raise ProviderNotConfigured(_("Credit bureau provider credentials are incomplete in DSA Settings."))
	return provider
