import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate, now_datetime

from dsa_loan_management import attribution, workflow
from dsa_loan_management.files import assert_private

VERIFIER_ROLES = ("Legal Executive", "Credit Manager", "DSA Admin", "DSA Owner")


class DSALoanAgreement(Document):
	def validate(self):
		attribution.sync_scope_from_application(self)
		s = frappe.db.get_value("DSA Loan Sanction", self.sanction, ["docstatus", "status", "valid_till"], as_dict=True)
		if self.is_new():
			if s.docstatus != 1 or s.status != "Active":
				frappe.throw(_("Agreement needs a submitted, active sanction."), frappe.ValidationError)
			if s.valid_till and getdate(s.valid_till) < getdate(nowdate()):
				frappe.throw(_("The sanction has expired."), frappe.ValidationError)
			dup = frappe.db.get_value("DSA Loan Agreement", {"sanction": self.sanction, "status": ("!=", "Cancelled")}, "name")
			if dup:
				frappe.throw(_("Agreement {0} already exists for this sanction.").format(dup), frappe.ValidationError)
			accepted = frappe.db.sql("""select coalesce(sum(sanctioned_amount),0) from `tabDSA Loan Sanction` where application=%s
				and docstatus=1 and status='Accepted'""", self.application)[0][0]
			req = frappe.db.get_value("DSA Loan Application", self.application, "requested_amount")
			if accepted + (frappe.db.get_value("DSA Loan Sanction", self.sanction, "sanctioned_amount") or 0) > req + 0.005:
				frappe.msgprint(_("Accepted sanctions across lenders exceed the requested amount; confirm this is intended."), indicator="orange")
		else:
			before = self.get_doc_before_save()
			if before and before.status != self.status and not self.flags.get("dsa_status_ok"):
				frappe.throw(_("Use the agreement actions to change status."), frappe.ValidationError)
		for f in [self.agreement_file] + [d.file for d in self.documents]:
			assert_private(f, _("Agreement document"))

	def after_insert(self):
		frappe.db.set_value("DSA Application Bank Link", self.bank_link, {"agreement": self.name, "agreement_status": "Draft"})
		workflow.transition_link(self.bank_link, "Agreement Pending")

	@frappe.whitelist()
	def mark_executed(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if self.status != "Draft":
			frappe.throw(_("Only draft agreements can be marked executed."), frappe.ValidationError)
		if not (self.agreement_file or self.documents):
			frappe.throw(_("Attach the executed agreement document first."), frappe.ValidationError)
		self.flags.dsa_status_ok = True
		self.status, self.executed_on = "Executed", nowdate()
		self.save()
		frappe.db.set_value("DSA Application Bank Link", self.bank_link, "agreement_status", "Executed")

	@frappe.whitelist()
	def verify(self):
		if not set(frappe.get_roles()) & set(VERIFIER_ROLES) and frappe.session.user != "Administrator":
			frappe.throw(_("Only Legal Executive / Credit Manager / DSA Admin can verify agreements."), frappe.PermissionError)
		if self.status != "Executed":
			frappe.throw(_("Only executed agreements can be verified."), frappe.ValidationError)
		self.flags.dsa_status_ok = True
		self.status, self.verified_by, self.verified_on = "Verified", frappe.session.user, now_datetime()
		self.save(ignore_permissions=True)
		frappe.db.set_value("DSA Application Bank Link", self.bank_link, "agreement_status", "Verified")
		frappe.db.set_value("DSA Loan Sanction", self.sanction, "status", "Accepted")
		workflow.transition_link(self.bank_link, "Agreement Executed")

	@frappe.whitelist()
	def cancel_agreement(self, reason):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if frappe.db.exists("DSA Loan Disbursement", {"sanction": self.sanction, "docstatus": 1}):
			frappe.throw(_("Disbursements exist; cannot cancel the agreement."), frappe.ValidationError)
		self.flags.dsa_status_ok = True
		self.status, self.remarks = "Cancelled", reason
		self.save()
		frappe.db.set_value("DSA Application Bank Link", self.bank_link, {"agreement": None, "agreement_status": "Not Started"})
		frappe.db.set_value("DSA Loan Sanction", self.sanction, "status", "Active")
		cur = frappe.db.get_value("DSA Application Bank Link", self.bank_link, "status")
		if cur in ("Agreement Pending", "Agreement Executed"):
			frappe.db.set_value("DSA Application Bank Link", self.bank_link, "status", "Sanctioned")
		workflow.refresh_application(self.application)
