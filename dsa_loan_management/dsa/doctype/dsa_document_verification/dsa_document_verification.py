import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from dsa_loan_management import attribution, checklist
from dsa_loan_management.permissions import assert_role

VERIFY_ROLES = ("Verification Executive", "Credit Manager", "Credit Analyst", "Document Executive", "DSA Admin", "DSA Owner")


class DSADocumentVerification(Document):
	"""Verification of either an application-level document OR one lender-specific requirement (never both)."""

	def validate(self):
		assert_role(*VERIFY_ROLES)
		if bool(self.loan_document) == bool(self.submission_document):
			frappe.throw(_("Select exactly one of Application-level Document or Lender-specific Requirement."), frappe.ValidationError)
		if self.submission_document:
			t = frappe.db.get_value("DSA Lender Submission Document", self.submission_document,
									["application", "bank_link", "file", "uploaded_by", "document_type"], as_dict=True)
			self.bank_link = t.bank_link
		else:
			t = frappe.db.get_value("DSA Loan Document", self.loan_document, ["application", "file", "uploaded_by", "document_type"], as_dict=True)
			self.bank_link = None
		if not t or t.application != self.application:
			frappe.throw(_("The document does not belong to this application."), frappe.ValidationError)
		self.document_type = t.document_type
		attribution.sync_scope_from_application(self)
		if not t.file:
			frappe.throw(_("No file has been uploaded for this document."), frappe.ValidationError)
		if t.uploaded_by == frappe.session.user and not frappe.db.get_single_value("DSA Settings", "allow_self_verification") \
				and frappe.session.user != "Administrator":
			frappe.throw(_("The uploader cannot verify their own document (maker-checker)."), frappe.PermissionError)
		if self.is_new():
			self.verified_by, self.verified_on = frappe.session.user, now_datetime()
		elif self.has_value_changed("result"):
			frappe.throw(_("A verification record cannot be edited. Create a new record."), frappe.ValidationError)

	def after_insert(self):
		self.apply_result()

	def apply_result(self):
		status = {"Verified": "Verified", "Rejected": "Rejected", "Discrepancy Found": "Rejected"}[self.result]
		target_dt = "DSA Lender Submission Document" if self.submission_document else "DSA Loan Document"
		target = frappe.get_doc(target_dt, self.submission_document or self.loan_document)
		target.flags.dsa_verification_write = True
		target.status = status
		if status == "Verified":
			target.verified_by, target.verified_on = self.verified_by, self.verified_on
			target.rejection_reason = None
		else:
			target.verified_by = target.verified_on = None
			target.rejection_reason = self.remarks
		target.save(ignore_permissions=True)
		if self.submission_document:
			checklist.update_submission_progress(self.bank_link)
		else:
			checklist.update_progress(self.application)

	def on_trash(self):
		frappe.throw(_("Verification records are part of the audit trail and cannot be deleted."), frappe.ValidationError)
