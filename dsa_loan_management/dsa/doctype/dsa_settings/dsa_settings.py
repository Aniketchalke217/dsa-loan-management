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
		if self.gst_enabled:
			for row in self.accounting:
				if not row.sales_taxes_template:
					frappe.msgprint(_("GST is enabled but {0} has no Sales Taxes template; commissions needing GST will fail until set.").format(row.company), indicator="orange")
		if self.tds_enabled:
			for row in self.accounting:
				if not row.tds_receivable_account:
					frappe.msgprint(_("TDS tracking enabled but {0} has no TDS receivable account.").format(row.company), indicator="orange")
		if (self.risk_low_max_score or 0) >= (self.risk_medium_max_score or 0) or (self.risk_medium_max_score or 0) >= (self.risk_high_max_score or 0):
			frappe.throw(_("Risk score bands must be strictly increasing."), frappe.ValidationError)
