import frappe
from frappe import _
from frappe.model.document import Document

from dsa_loan_management import assignment, attribution, checklist, customers, workflow
from dsa_loan_management.notifications import employee_user, notify

PARTY_TABLES = (("applicants", "Applicant"), ("co_applicants", "Co-Applicant"), ("guarantors", "Guarantor"))
RECEIVER_TYPES = ("DSA Entity", "DSA Agent")


class DSALoanApplication(Document):
	def before_validate(self):
		if self.is_new() and self.crm_deal and not self.dsa_origin_unit:
			self.copy_from_deal()
		if self.is_new():
			attribution.stamp_origin(self)
			self.set_default_receiver()

	def validate(self):
		workflow.guard_direct_status_edit(self)
		attribution.assert_origin_unchanged(self)
		attribution.complete_scope(self)
		self.validate_parties()
		self.validate_product_limits()
		self.validate_receiver()
		self.validate_ownership_consistency()
		self.validate_duplicate_active_for_deal()
		self.protect_system_fields()

	def validate_parties(self):
		if len(self.applicants or []) != 1:
			frappe.throw(_("Exactly one Applicant is required."), frappe.ValidationError)
		for table, role in PARTY_TABLES:
			for row in self.get(table) or []:
				row.party_role = role
				customers.validate_pan(customers.normalize_pan(row.pan_number))
				if row.pan_number:
					row.pan_number = customers.normalize_pan(row.pan_number)
				if row.aadhaar_last4 and not (row.aadhaar_last4.isdigit() and len(row.aadhaar_last4) == 4):
					frappe.throw(_("Aadhaar must be stored as the last 4 digits only."), frappe.ValidationError)

	def validate_product_limits(self):
		p = frappe.db.get_value("DSA Loan Product", self.loan_product,
								["status", "min_loan_amount", "max_loan_amount", "min_tenure_months", "max_tenure_months"], as_dict=True)
		if not p or p.status != "Active":
			frappe.throw(_("Loan Product {0} is not active.").format(self.loan_product), frappe.ValidationError)
		if (self.requested_amount or 0) <= 0:
			frappe.throw(_("Requested Amount must be greater than zero."), frappe.ValidationError)
		if p.min_loan_amount and self.requested_amount < p.min_loan_amount or p.max_loan_amount and self.requested_amount > p.max_loan_amount:
			frappe.throw(_("Requested Amount is outside the product limits."), frappe.ValidationError)
		if (self.tenure_months or 0) <= 0 or p.min_tenure_months and self.tenure_months < p.min_tenure_months \
				or p.max_tenure_months and self.tenure_months > p.max_tenure_months:
			frappe.throw(_("Tenure is outside the product limits."), frappe.ValidationError)

	def validate_receiver(self):
		if self.commission_receiver_type and self.commission_receiver_type not in RECEIVER_TYPES:
			frappe.throw(_("Commission Receiver must be a DSA Entity or DSA Agent."), frappe.ValidationError)
		if bool(self.commission_receiver_type) != bool(self.commission_receiver):
			frappe.throw(_("Commission Receiver Type and Receiver go together."), frappe.ValidationError)

	def validate_ownership_consistency(self):
		if self.assigned_unit and self.operating_entity:
			ent = frappe.db.get_value("DSA Organizational Unit", self.assigned_unit, "entity")
			own = attribution.unit_ownership(self.assigned_unit)
			if own and self.operating_entity not in (own["operating_entity"], ent):
				frappe.throw(_("Assigned Unit does not belong to the operating entity."), frappe.ValidationError)

	def validate_duplicate_active_for_deal(self):
		if self.crm_deal:
			dup = frappe.db.get_value("DSA Loan Application", {
				"crm_deal": self.crm_deal, "loan_product": self.loan_product, "name": ("!=", self.name or ""),
				"status": ("not in", ("Cancelled", "Closed", "Rejected", "Internally Rejected"))}, "name")
			if dup:
				frappe.throw(_("An active application {0} already exists for this deal and product.").format(dup),
							 frappe.ValidationError)

	def protect_system_fields(self):
		if self.is_new():
			self.status = "Draft"
			self.internal_approval_status = "Not Started"
			return
		before = self.get_doc_before_save()
		for fn in ("internal_approval_status", "internal_approver", "internal_approval_date", "lender_submission_count",
				   "lender_summary", "sanctioned_amount", "disbursed_amount"):
			if before and before.get(fn) != self.get(fn) and not self.flags.get("dsa_system_write"):
				self.set(fn, before.get(fn))

	def copy_from_deal(self):
		deal = frappe.get_doc("CRM Deal", self.crm_deal)
		attribution.copy_origin(deal, self)
		self.crm_lead = self.crm_lead or deal.get("lead")
		for src, dst in (("dsa_business_owner", "business_owner"), ("dsa_operating_entity", "operating_entity"),
						 ("dsa_assigned_unit", "assigned_unit"), ("dsa_assigned_employee", "assigned_employee")):
			if deal.get(src) and not self.get(dst):
				self.set(dst, deal.get(src))
		self.customer_relationship_owner = self.customer_relationship_owner or self.operating_entity
		if not self.lead_source and deal.get("source"):
			self.lead_source = deal.source

	def set_default_receiver(self):
		if self.commission_receiver:
			return
		unit = self.assigned_unit or self.dsa_origin_unit
		own = attribution.unit_ownership(unit) if unit else {}
		arrangement = own.get("commission_arrangement") or frappe.db.get_single_value("DSA Settings", "default_commission_arrangement") or "Centralized"
		self.commission_arrangement = arrangement
		if self.business_owner or own:
			bo = self.business_owner or own.get("business_owner")
			op = self.operating_entity or own.get("operating_entity")
			self.commission_receiver_type = "DSA Entity"
			self.commission_receiver = op if arrangement == "Direct" and op else bo

	def before_insert(self):
		assignment.auto_assign_application(self)

	def after_insert(self):
		frappe.db.set_value("DSA Loan Application", self.name, "customer_relationship_owner",
							self.customer_relationship_owner or self.operating_entity, update_modified=False)
		workflow._log(self.name, "", "Draft", "Application created")
		assignment.add_todo(self, self.assigned_employee, _("Process new loan application {0}").format(self.name))
		if self.assigned_employee:
			notify([employee_user(self.assigned_employee)], _("Loan application {0} assigned to you").format(self.name),
				   self.doctype, self.name)

	def on_update(self):
		before = self.get_doc_before_save()
		if before and any(before.get(f) != self.get(f) for f in attribution.SCOPE_FIELDS_APP):
			attribution.propagate_scope(self.name)
