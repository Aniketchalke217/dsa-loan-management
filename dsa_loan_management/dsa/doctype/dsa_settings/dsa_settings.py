import frappe
from frappe import _
from frappe.model.document import Document

from dsa_loan_management import accounting


class DSASettings(Document):
	def validate(self):
		seen = set()
		for row in self.accounting:
			if row.company in seen:
				frappe.throw(_("Company {0} is configured twice.").format(row.company), frappe.ValidationError)
			seen.add(row.company)
			accounting.validate_company_config(row)  # every account/template/cost centre must belong to the row's company
		if self.default_company and self.accounting and self.default_company not in seen:
			frappe.msgprint(_("Default company has no accounting configuration row."), indicator="orange")
		from dsa_loan_management.utils.gst import components

		from dsa_loan_management.dsa.doctype.dsa_gst_registration.dsa_gst_registration import sales_pair

		profiles = set()
		for row in self.get("gst_profiles") or []:
			key = (row.company, row.lender, str(row.effective_from), row.assigned_unit or "", (row.lender_branch or "").strip().casefold())
			if row.lender_branch and not frappe.db.exists("DSA Lender Branch", {"parent": row.lender, "branch_name": row.lender_branch.strip()}):
				frappe.throw(_("GST profile row {0} has an unknown lender branch.").format(row.idx))
			if row.company not in seen or key in profiles:
				frappe.throw(_("GST profile row {0} needs a configured company and unique lender start date.").format(row.idx))
			profiles.add(key)
			if self.gst_enabled or row.company_registration or row.party_registration:
				sales_pair(row, row.effective_from)
			try:
				profile = accounting.resolve_sales_profile(row, next(c for c in self.accounting if c.company == row.company))
				components(profile, accounting.profile_taxes(profile), 0)
			except ValueError as exc:
				frappe.throw(str(exc))
		if self.gst_enabled:
			for row in self.accounting:
				if not row.sales_taxes_template and not any(p[0] == row.company for p in profiles):
					frappe.msgprint(_("GST is enabled but {0} has no Sales Taxes template; commissions needing GST will fail until set.").format(row.company), indicator="orange")
		if self.tds_enabled:
			for row in self.accounting:
				if not row.tds_receivable_account:
					frappe.msgprint(_("TDS tracking enabled but {0} has no TDS receivable account.").format(row.company), indicator="orange")
		if (self.risk_low_max_score or 0) >= (self.risk_medium_max_score or 0) or (self.risk_medium_max_score or 0) >= (self.risk_high_max_score or 0):
			frappe.throw(_("Risk score bands must be strictly increasing."), frappe.ValidationError)
