import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from dsa_loan_management import attribution, checklist
from dsa_loan_management.files import assert_private

WAIVER_ROLES = {"Credit Manager", "DSA Admin", "DSA Owner"}
VERIFY_ROLES = {"Verification Executive", "Credit Manager", "Credit Analyst", "DSA Admin", "DSA Owner", "Document Executive"}


class DSALenderSubmissionDocument(Document):
	"""One lender requirement for one lender submission. Verification never propagates to other lenders."""

	def validate(self):
		link = frappe.db.get_value("DSA Application Bank Link", self.bank_link, ["application", "status"], as_dict=True)
		self.application = link.application
		attribution.sync_scope_from_application(self)
		if link.status in ("Rejected", "Withdrawn") and self.is_new():
			frappe.throw(_("The lender submission is closed."), frappe.ValidationError)
		dup = frappe.db.get_value("DSA Lender Submission Document", {
			"bank_link": self.bank_link, "document_type": self.document_type, "party_role": self.party_role,
			"party_name": self.party_name or "", "name": ("!=", self.name or "")}, "name")
		if dup:
			frappe.throw(_("Requirement {0} already exists for this lender submission.").format(dup), frappe.ValidationError)
		if self.source_document and frappe.db.get_value("DSA Loan Document", self.source_document, "application") != self.application:
			frappe.throw(_("Reused document belongs to a different application."), frappe.ValidationError)
		assert_private(self.file, _("Document file"))
		self.handle_file_and_status()

	def handle_file_and_status(self):
		before = None if self.is_new() else self.get_doc_before_save()
		file_changed = bool(self.file) and (not before or before.file != self.file)
		if file_changed:
			if not self.uploaded_by or (before and before.file):
				self.uploaded_by, self.uploaded_on = frappe.session.user, now_datetime()
			if before and before.status == "Rejected":
				self.attempt_no = (before.attempt_no or 1) + 1  # resubmission after rejection
			if self.status in ("Pending", "Rejected", "Verified", "Under Verification"):
				self.status = "Uploaded"
				self.verified_by = self.verified_on = self.rejection_reason = None
		if self.status in ("Uploaded", "Under Verification", "Verified") and not self.file:
			frappe.throw(_("A file is required for status {0}.").format(self.status), frappe.ValidationError)
		if before and before.status != self.status and not self.flags.get("dsa_verification_write"):
			if self.status in ("Verified", "Rejected"):
				frappe.throw(_("Use a Document Verification record to verify or reject."), frappe.ValidationError)
			if self.status == "Waived" and not (set(frappe.get_roles()) & WAIVER_ROLES):
				frappe.throw(_("Only a Credit Manager or DSA Admin can waive a lender requirement."), frappe.PermissionError)
			if self.status == "Under Verification" and not (set(frappe.get_roles()) & VERIFY_ROLES):
				frappe.throw(_("Not permitted."), frappe.PermissionError)

	def on_update(self):
		checklist.update_submission_progress(self.bank_link)

	def after_insert(self):
		checklist.update_submission_progress(self.bank_link)

	@frappe.whitelist()
	def mark_under_verification(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if not (set(frappe.get_roles()) & VERIFY_ROLES):
			frappe.throw(_("Not permitted."), frappe.PermissionError)
		if self.status != "Uploaded":
			frappe.throw(_("Only uploaded documents can be put under verification."), frappe.ValidationError)
		self.status = "Under Verification"
		self.save()
