import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from dsa_loan_management import attribution, checklist
from dsa_loan_management.files import assert_private


class DSALoanDocument(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		self.validate_unique()
		self.validate_private_file()
		self.validate_status_transitions()

	def validate_unique(self):
		dup = frappe.db.get_value("DSA Loan Document", {
			"application": self.application, "document_type": self.document_type, "party_role": self.party_role,
			"party_name": self.party_name or "", "name": ("!=", self.name or "")}, "name")
		if dup:
			frappe.throw(_("Document {0} already exists for this party on the application.").format(dup), frappe.ValidationError)

	def validate_private_file(self):
		assert_private(self.file, _("Loan document"))

	def validate_status_transitions(self):
		before = None if self.is_new() else self.get_doc_before_save()
		if self.file and (not before or before.file != self.file):
			self.uploaded_by, self.uploaded_on = frappe.session.user, now_datetime()
			if self.status in ("Pending", "Rejected", "Verified"):
				self.status = "Uploaded"
				self.verified_by = self.verified_on = None
		if self.status in ("Uploaded", "Verified") and not self.file:
			frappe.throw(_("A file is required for status {0}.").format(self.status), frappe.ValidationError)
		if before and before.status != self.status and not self.flags.get("dsa_verification_write"):
			if self.status in ("Verified", "Rejected"):
				frappe.throw(_("Use a Document Verification record to verify or reject a document."), frappe.ValidationError)
			if self.status == "Waived" and not set(frappe.get_roles()) & {"Credit Manager", "DSA Admin", "DSA Owner"}:
				frappe.throw(_("Only a Credit Manager or DSA Admin can waive a document."), frappe.PermissionError)

	def after_insert(self):
		checklist.update_progress(self.application)

	def on_update(self):
		checklist.update_progress(self.application)
		if self.has_value_changed("file") and self.file:
			checklist.refresh_from_source(self.name)
