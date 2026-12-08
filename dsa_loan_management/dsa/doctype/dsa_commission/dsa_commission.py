import frappe
from frappe import _
from frappe.model.document import Document


class DSACommission(Document):
	def validate(self):
		if self.is_new():
			return
		# the calculation is an immutable snapshot; financial fields are system-managed; only the engine / settlement code (db writes) change them
		before = self.get_doc_before_save()
		for fn in ("gross_commission", "gst_amount", "invoice_total", "received_amount", "tds_deducted", "outstanding_amount",
				   "sales_invoice", "status", "business_owner", "operating_entity", "commission_receiver_entity", "disbursement", "rule",
				   "calculation_type", "rule_value", "commission_basis", "slab_snapshot", "rule_snapshot", "calculation_date", "disbursed_amount",
				   "gst_applicable", "gst_rate", "tds_amount", "company", "franchise_share_total", "employee_share_total", "agent_share_total",
				   "dsa_override_total", "dsa_retained_amount", "commission_invoice"):
			if before and before.get(fn) != self.get(fn):
				frappe.throw(_("{0} is system-managed and cannot be edited.").format(self.meta.get_label(fn)), frappe.ValidationError)

	def on_trash(self):
		frappe.throw(_("Commissions cannot be deleted; cancel via the disbursement or adjust."), frappe.ValidationError)
