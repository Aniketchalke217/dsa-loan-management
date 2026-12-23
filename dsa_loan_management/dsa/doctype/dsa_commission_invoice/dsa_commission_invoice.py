import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime

from dsa_loan_management import accounting, commission
from dsa_loan_management.permissions import assert_role

PREPARE_ROLES = ("Accounts Executive", "DSA Admin", "DSA Owner")
APPROVE_ROLES = ("Accounts Manager", "DSA Admin", "DSA Owner")
OPEN = ("Draft", "Pending Approval", "Approved", "Invoice Drafted")


class DSACommissionInvoice(Document):
	"""Batch of commission calculations for ONE lender and ONE company -> ONE ERPNext Sales Invoice (the accounting document).
	Accounts reviews the batch; a different authorised person approves; the invoice is generated only after approval."""

	def before_save(self):
		accounting.guard_approval_save(self)

	def validate(self):
		if getdate(self.period_to) < getdate(self.period_from):
			frappe.throw(_("Period To precedes Period From."), frappe.ValidationError)
		if not self.items:
			frappe.throw(_("Add at least one commission calculation."), frappe.ValidationError)
		seen, gross, gst = set(), 0.0, 0.0
		for it in self.items:
			if it.commission in seen:
				frappe.throw(_("{0} appears twice in the batch.").format(it.commission), frappe.ValidationError)
			seen.add(it.commission)
			c = frappe.db.get_value("DSA Commission", it.commission, ["lender", "company", "status", "commission_invoice", "sales_invoice",
				"gross_commission", "gst_amount", "application", "disbursement", "commission_receiver_entity"], as_dict=True)
			if c.status in commission.INACTIVE or c.lender != self.lender or c.company != self.company:
				frappe.throw(_("{0} belongs to a different lender or company than this batch.").format(it.commission), frappe.ValidationError)
			if self.status in ("Draft", "Pending Approval") and (c.status != "Accrued" or c.sales_invoice
					or (c.commission_invoice and c.commission_invoice != self.name)):
				frappe.throw(_("{0} is not eligible (already invoiced or in another batch).").format(it.commission), frappe.ValidationError)
			it.application, it.disbursement = c.application, c.disbursement
			it.gross_commission, it.gst_amount, it.line_total = c.gross_commission, c.gst_amount, flt(c.gross_commission) + flt(c.gst_amount)
			gross += flt(c.gross_commission); gst += flt(c.gst_amount)
			self.receiver_entity = self.receiver_entity or c.commission_receiver_entity
			if c.commission_receiver_entity != self.receiver_entity:
				frappe.throw(_("All commissions in a batch must share the same receiver entity."), frappe.ValidationError)
		self.total_commission, self.total_gst = gross, gst
		if self.status != "Invoiced":
			self.invoice_total = accounting.currency(gross + gst)

	@frappe.whitelist()
	def fetch_eligible(self):
		"""Fill items with accrued, un-batched, un-invoiced calculations of this lender/company within the period."""
		assert_role(*PREPARE_ROLES)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		rows = frappe.get_list("DSA Commission", filters={"lender": self.lender, "company": self.company, "status": "Accrued",
				"sales_invoice": ("is", "not set"), "commission_invoice": ("is", "not set"),
				"calculation_date": ("between", [self.period_from, self.period_to])}, pluck="name", limit_page_length=0)
		self.set("items", [{"commission": n} for n in rows])
		self.save()
		return len(rows)

	def _set_status(self, to, frm):
		if self.status not in frm:
			frappe.throw(_("Action not allowed in status {0}.").format(self.status), frappe.ValidationError)
		self.db_set("status", to)

	@frappe.whitelist()
	def submit_for_approval(self):
		assert_role(*PREPARE_ROLES)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		self.validate()
		accounting.batch_gst(self, accounting.company_config(self.company))
		for it in self.items:  # reserve under lock: a calculation can be in only one batch
			cur = frappe.db.get_value("DSA Commission", it.commission, ["commission_invoice", "status"], as_dict=True, for_update=True)
			if (cur.commission_invoice and cur.commission_invoice != self.name) or cur.status != "Accrued":
				frappe.throw(_("{0} was taken by another batch.").format(it.commission), frappe.ValidationError)
			frappe.db.set_value("DSA Commission", it.commission, "commission_invoice", self.name)
		self._set_status("Pending Approval", ("Draft",))

	@frappe.whitelist()
	def approve(self):
		assert_role(*APPROVE_ROLES)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		if self.owner == frappe.session.user and frappe.session.user != "Administrator":
			frappe.throw(_("Maker-checker: the preparer cannot approve their own batch."), frappe.PermissionError)
		self._set_status("Approved", ("Pending Approval",))
		self.db_set({"approved_by": frappe.session.user, "approved_on": now_datetime()})

	@frappe.whitelist()
	def generate_invoice(self):
		assert_role(*PREPARE_ROLES, *APPROVE_ROLES)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		frappe.db.get_value(self.doctype, self.name, "name", for_update=True)
		self.reload()
		if self.status != "Approved":
			frappe.throw(_("The batch must be approved before an invoice is generated."), frappe.ValidationError)
		name = accounting.create_sales_invoice_for_batch(self)
		if frappe.db.get_value("Sales Invoice", name, "docstatus") == 1:
			# The submit hook already linked and allocated this batch.
			self.reload()
			return name
		self.db_set({"sales_invoice": name, "status": "Invoice Drafted"})
		for it in self.items:
			frappe.db.set_value("DSA Commission", it.commission, "sales_invoice", name)
		return name

	@frappe.whitelist()
	def cancel_batch(self, reason):
		assert_role(*PREPARE_ROLES, *APPROVE_ROLES)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if not reason:
			frappe.throw(_("A reason is required."), frappe.ValidationError)
		if self.status not in OPEN + ("Invoiced",):
			frappe.throw(_("Batch is already cancelled."), frappe.ValidationError)
		for it in self.items:
			c = frappe.db.get_value("DSA Commission", it.commission, ["received_amount", "tds_deducted"], as_dict=True)
			if flt(c.received_amount) or flt(c.tds_deducted):
				frappe.throw(_("{0} already has receipts; cancel the payout statement first.").format(it.commission), frappe.ValidationError)
		if self.sales_invoice:
			accounting.cancel_voucher("Sales Invoice", self.sales_invoice)  # ERPNext refuses if payments are still linked
		for it in self.items:
			if self.status == "Invoiced":
				_sync_receivable(self, it, it.line_total, now_datetime().date(), reverse=True)
			frappe.db.set_value("DSA Commission", it.commission, {"commission_invoice": None, "sales_invoice": None, "invoice_date": None, "status": "Accrued"})
		self.db_set({"status": "Cancelled", "remarks": reason, "sales_invoice": None})


def _sync_receivable(batch, item, amount, date, reverse=False):
	c = frappe.db.get_value("DSA Commission", item.commission,
		["invoice_total", "status", "commission_invoice", "disbursement", "received_amount", "tds_deducted"],
		as_dict=True, for_update=True)
	if c.commission_invoice != batch.name or c.status != ("Invoiced" if reverse else "Accrued"):
		frappe.throw(_("Commission no longer eligible for this invoice."))
	delta = accounting.currency(amount - flt(c.invoice_total))
	if delta:
		commission._ledger(item.commission, date, "Receivable", "Reversal" if reverse else "Adjustment",
			"DSA Lender", batch.lender, debit=max(delta, 0), credit=max(-delta, 0),
			ref=("Sales Invoice", batch.sales_invoice), disbursement=c.disbursement,
			remarks="ERPNext invoice rounding allocation")
	frappe.db.set_value("DSA Commission", item.commission, {
		"status": "Accrued" if reverse else "Invoiced", "sales_invoice": None if reverse else batch.sales_invoice,
		"invoice_date": None if reverse else date, "invoice_total": amount,
		"outstanding_amount": accounting.currency(amount - flt(c.received_amount) - flt(c.tds_deducted))})


def mark_invoiced(batch_name: str) -> None:
	if frappe.db.get_value("DSA Commission Invoice", batch_name, "status", for_update=True) == "Invoiced":
		return
	b = frappe.get_doc("DSA Commission Invoice", batch_name)
	inv = frappe.db.get_value("Sales Invoice", b.sales_invoice,
		["posting_date", "grand_total", "rounded_total", "docstatus", "company", "dsa_commission_invoice"], as_dict=True)
	if not inv or inv.docstatus != 1:
		return
	if inv.company != b.company or inv.dsa_commission_invoice != b.name:
		frappe.throw(_("Sales Invoice does not match commission batch."))
	total = accounting.invoice_due(inv)
	lines = [flt(it.line_total) for it in b.items]
	if accounting.currency(sum(lines)) != accounting.currency(inv.grand_total):
		frappe.throw(_("Reconcile invoice charges with the approved batch before submission."))
	for item, amount in zip(b.items, accounting.allocate_invoice(total, lines), strict=True):
		_sync_receivable(b, item, amount, inv.posting_date)
	frappe.db.set_value("DSA Commission Invoice", b.name, {"status": "Invoiced", "invoice_total": total})
