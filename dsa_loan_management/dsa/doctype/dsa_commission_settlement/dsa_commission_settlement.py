import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate

from dsa_loan_management import accounting, commission
from dsa_loan_management.utils import finance



class DSACommissionSettlement(Document):
	"""Payout of Agent / Employee commission shares. (Lender receipts -> DSA Lender Payout Statement; franchise shares ->
	DSA Franchise Settlement.) ERPNext Purchase Invoice + Payment Entry (agents) or Journal Entry (employees) do the accounting."""

	def validate(self):
		from dsa_loan_management.purchase_gst import preview

		self.settlement_type = "Payout To Beneficiary"
		if self.party_doctype not in ("DSA Agent", "Employee"):
			frappe.throw(_("Use DSA Franchise Settlement for franchise entities and Lender Payout Statements for receipts."), frappe.ValidationError)
		if not self.items:
			frappe.throw(_("Add at least one item."), frappe.ValidationError)
		s = frappe.get_cached_doc("DSA Settings")
		seen, total = set(), 0.0
		for it in self.items:
			if it.share_row in seen:
				frappe.throw(_("Duplicate share row {0}.").format(it.share_row), frappe.ValidationError)
			seen.add(it.share_row)
			com = frappe.db.get_value("DSA Commission", it.commission, ["status", "company", "received_amount", "tds_deducted", "invoice_total",
				"business_owner", "operating_entity", "assigned_unit", "assigned_employee"], as_dict=True)
			if not com or com.status in commission.INACTIVE or com.company != self.company:
				frappe.throw(_("Commission {0} is cancelled or belongs to another company.").format(it.commission), frappe.ValidationError)
			row = frappe.db.get_value("DSA Commission Share", {"parent": it.commission, "name": it.share_row},
									  ["beneficiary_doctype", "beneficiary", "amount", "paid_amount", "outstanding_amount"], as_dict=True)
			if not row or (row.beneficiary_doctype, row.beneficiary) != (self.party_doctype, self.party):
				frappe.throw(_("Share row does not belong to the selected beneficiary."), frappe.ValidationError)
			it.amount = accounting.currency(it.amount)
			if it.amount <= 0 or it.amount > accounting.currency(row.outstanding_amount):
				frappe.throw(_("Payout for {0} must be positive and within the outstanding {1}.").format(it.commission, row.outstanding_amount), frappe.ValidationError)
			if s.payout_requires_receipt and self.docstatus != 2:
				ratio = (flt(com.received_amount) + flt(com.tds_deducted)) / flt(com.invoice_total) if flt(com.invoice_total) else 0
				if it.amount > accounting.currency(finance.releasable_amount(row.amount, row.paid_amount, ratio)):
					frappe.throw(_("Only the proportion already received from the lender can be paid for {0}.").format(it.commission), frappe.ValidationError)
			it.outstanding_before = row.outstanding_amount
			total += flt(it.amount)
			self.business_owner, self.operating_entity = com.business_owner, com.operating_entity
			self.assigned_unit, self.assigned_employee = com.assigned_unit, com.assigned_employee
		self.total_amount = total
		preview(self)

	def before_submit(self):
		for it in self.items:
			if frappe.db.get_value("DSA Commission", it.commission, "status", for_update=True) in commission.INACTIVE:
				frappe.throw(_("Commission is no longer active."))
			out = frappe.db.get_value("DSA Commission Share", it.share_row, "outstanding_amount", for_update=True)
			if accounting.currency(it.amount) > accounting.currency(out):
				frappe.throw(_("Outstanding on {0} changed to {1}.").format(it.share_row, out), frappe.ValidationError)

	def on_submit(self):
		if self.party_doctype == "Employee":
			jes = [accounting.post_employee_payout(self, it) for it in self.items]
			self.db_set("journal_entry", ", ".join(jes)[:140])
		else:
			lines = [(f"{it.commission} agent commission", flt(it.amount), it.share_row) for it in self.items]
			pi = accounting.create_payout_purchase_invoice(self.company, "DSA Agent", self.party, lines, {"dsa_settlement": self.name}, settlement=self)
			invoice = frappe.get_doc("Purchase Invoice", pi)
			out = invoice.outstanding_amount
			self.db_set({"purchase_invoice": pi, "net_paid": out, "total_tds": accounting.currency(sum(
				abs(flt(t.tax_amount_after_discount_amount)) for t in invoice.taxes
				if t.is_tax_withholding_account and t.add_deduct_tax == "Deduct"))})
			pe = accounting.pay_purchase_invoice(pi, out, self.company, self.mode_of_payment, self.reference_no or self.name,
												 self.reference_date or self.posting_date, self.posting_date, {"dsa_settlement": self.name})
			self.db_set("payment_entry", pe)
		for it in self.items:
			self._apply(it, +1)

	def _apply(self, it, sign):
		row = frappe.get_doc("DSA Commission Share", it.share_row, for_update=True)
		paid = max(accounting.currency(flt(row.paid_amount) + sign * flt(it.amount)), 0)
		out = accounting.currency(flt(row.amount) - paid)
		frappe.db.set_value("DSA Commission Share", row.name, {"paid_amount": paid, "outstanding_amount": max(out, 0),
							"status": "Paid" if out <= 0 else "Partially Paid" if paid > 0 else "Accrued"})
		com = frappe.db.get_value("DSA Commission", it.commission, "disbursement")
		commission._ledger(it.commission, self.posting_date if sign > 0 else nowdate(), "Payable", "Settlement" if sign > 0 else "Reversal",
						   row.beneficiary_doctype, row.beneficiary, debit=flt(it.amount) if sign > 0 else 0,
						   credit=flt(it.amount) if sign < 0 else 0, share_row=row.name, ref=("DSA Commission Settlement", self.name),
						   remarks="Payout" if sign > 0 else "Payout reversed", disbursement=com)

	def on_cancel(self):
		for dt in ("Payment Entry", "Journal Entry"):
			for n in frappe.get_all(dt, filters={"dsa_settlement": self.name, "docstatus": 1}, pluck="name"):
				accounting.cancel_voucher(dt, n)
		for n in frappe.get_all("Purchase Invoice", filters={"dsa_settlement": self.name, "docstatus": 1}, pluck="name"):
			accounting.cancel_voucher("Purchase Invoice", n)
		for it in self.items:
			self._apply(it, -1)
