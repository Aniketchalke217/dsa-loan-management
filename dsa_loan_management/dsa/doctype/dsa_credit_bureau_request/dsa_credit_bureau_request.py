import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from dsa_loan_management import attribution
from dsa_loan_management.permissions import assert_role
from dsa_loan_management.credit import providers


class DSACreditBureauRequest(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		if not self.consent_obtained and self.status != "Draft":
			frappe.throw(_("Credit bureau consent is mandatory before a request can proceed."), frappe.ValidationError)
		if self.consent_obtained and not (self.consent_mode and self.consent_date):
			frappe.throw(_("Consent mode and date are required."), frappe.ValidationError)
		if self.consent_document and not self.consent_document.startswith("/private/"):
			frappe.throw(_("Consent documents must be private files."), frappe.ValidationError)
		if self.applicant_pan:
			from dsa_loan_management.customers import normalize_pan, validate_pan
			self.applicant_pan = normalize_pan(self.applicant_pan); validate_pan(self.applicant_pan)

	@frappe.whitelist()
	def submit_request(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		assert_role("Credit Manager", "Credit Analyst", "Verification Executive", "Loan Processing Executive", "DSA Admin", "DSA Owner")
		if self.status not in ("Draft", "Failed"):
			frappe.throw(_("Only Draft or Failed requests can be sent."), frappe.ValidationError)
		if not self.consent_obtained:
			frappe.throw(_("Consent must be recorded first."), frappe.ValidationError)
		provider = providers.get_provider()
		self.requested_by, self.requested_on = frappe.session.user, now_datetime()
		if provider is None:
			self.integration_mode, self.status = "Manual", "Requested"
		else:
			self.integration_mode = "API"
			try:
				res = provider.request_report(self)
				self.provider_reference = res.get("provider_reference")
				self.status = "Requested"
				if res.get("report"):
					self.save(ignore_permissions=True)
					return create_report_from_dict(self, res["report"])
			except Exception as e:
				self.status, self.failure_reason = "Failed", type(e).__name__  # never persist provider text: it may echo PAN / PII
				frappe.log_error(title=f"DSA credit bureau request failed ({self.name}: {type(e).__name__})", message="details withheld to avoid logging PII")
		self.save(ignore_permissions=True)
		return self.status


def create_report_from_dict(request, data):
	rep = frappe.get_doc({"doctype": "DSA Credit Bureau Report", "request": request.name, "source": "API", **data})
	rep.insert(ignore_permissions=True)
	return rep.name
