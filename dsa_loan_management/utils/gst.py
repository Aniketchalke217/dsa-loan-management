"""Domestic lender commission GST. Rates come from the selected ERPNext template."""
import re

from .finance import apply_tax


def select_profile(rows, company, lender, on, unit=None, branch=None):
	company_rows = [r for r in rows if r.company == company]
	if not company_rows:
		return None  # Existing single-template installations
	eligible = [r for r in company_rows if r.lender == lender and str(r.effective_from) <= str(on)]
	def matches(row):
		return (not getattr(row, "assigned_unit", None) or row.assigned_unit == unit) and (
			not getattr(row, "lender_branch", None) or row.lender_branch.strip().casefold() == (branch or "").strip().casefold())
	eligible = [r for r in eligible if matches(r)]
	if not eligible:
		raise ValueError(f"No effective GST profile for {company} / {lender} on {on}.")
	def specificity(r):
		return int(bool(getattr(r, "assigned_unit", None))) + int(bool(getattr(r, "lender_branch", None)))
	best = max(map(specificity, eligible))
	candidates = [r for r in eligible if specificity(r) == best]
	if len({(getattr(r, "assigned_unit", None) or "", (getattr(r, "lender_branch", None) or "").strip().casefold()) for r in candidates}) > 1:
		raise ValueError("Overlapping GST profiles. Add a profile for this unit and lender branch together.")
	return max(candidates, key=lambda r: str(r.effective_from))


def components(profile, taxes, gross):
	for code in (profile.supplier_state, profile.place_of_supply):
		if not re.fullmatch(r"[0-9]{2}", code or "") or code == "00":
			raise ValueError("Enter two-digit GST state codes for supplier and place of supply.")
	if profile.treatment == "Reverse Charge":
		if profile.sales_template or taxes:
			raise ValueError("Reverse charge must not add sales GST.")
		return {}
	if profile.treatment != "Forward Charge" or not profile.sales_template:
		raise ValueError("Select a GST treatment and a sales template for forward charge.")
	local = profile.supplier_state == profile.place_of_supply
	keys = ("cgst", "sgst") if local else ("igst",)
	if len(taxes) != len(keys) or (local and taxes[0].rate != taxes[1].rate):
		raise ValueError("Use equal CGST and SGST rows for intrastate supplies or one IGST row for interstate.")
	result = {}
	for key, row in zip(keys, taxes):
		if not re.search(rf"(?<![a-z]){key}(?![a-z])", (row.account_head or "").lower()):
			raise ValueError(f"Expected a {key.upper()} ledger in the GST template.")
		result[key + "_amount"] = apply_tax(gross, row.rate)
	return result
