import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from dsa_loan_management import accounting, commission
from dsa_loan_management.files import assert_private



class DSALenderPayoutStatement(Document):
	"""Lender statement with line-by-line reconciliation to commission calculations. Posting uses ERPNext Payment Entry."""

	def validate(self):
		s = frappe.get_cached_doc("DSA Settings")
		assert_private(self.statement_file, _("Statement"))
		if not self.items:
			frappe.throw(_("Add statement lines."), frappe.ValidationError)
		seen, tot = set(), dict(exp=0.0, rep=0.0, tds=0.0, app=0.0, diff=0.0)
		for it in self.items:
			if it.commission in seen:
				frappe.throw(_("{0} appears on more than one line.").format(it.commission), frappe.ValidationError)
			seen.add(it.commission)
			c = frappe.db.get_value("DSA Commission", it.commission, ["lender", "company", "status", "sales_invoice", "outstanding_amount",
				"commission_invoice", "commission_receiver_entity"], as_dict=True)
			if c.lender != self.lender or c.company != self.company:
				frappe.throw(_("{0} belongs to a different lender or company.").format(it.commission), frappe.ValidationError)
			if c.status not in ("Invoiced", "Partially Received") or not c.sales_invoice:
				frappe.throw(_("{0} is not an open invoiced commission.").format(it.commission), frappe.ValidationError)
			self.receiver_entity = self.receiver_entity or c.commission_receiver_entity
			if self.receiver_entity != c.commission_receiver_entity:
				frappe.throw(_("All statement lines must have the same commission receiver."))
			if self.docstatus == 0:
				it.posted = 0
				it.expected_amount = c.outstanding_amount
			it.commission_invoice = c.commission_invoice
			it.reported_amount = accounting.currency(it.reported_amount)
			it.tds_amount = accounting.currency(it.tds_amount)
			if flt(it.reported_amount) <= 0 or flt(it.tds_amount) < 0 or flt(it.tds_amount) > flt(it.reported_amount):
				frappe.throw(_("Line {0}: reported amount must be positive and TDS cannot exceed it.").format(it.idx), frappe.ValidationError)
			if flt(it.tds_amount) and not s.tds_enabled:
				frappe.throw(_("Line {0}: TDS tracking is disabled in DSA Settings.").format(it.idx), frappe.ValidationError)
			it.difference = accounting.currency(it.reported_amount - flt(it.expected_amount))
			it.variance_type = "Match" if not it.difference else ("Short Payment" if it.difference < 0 else "Excess Payment")
			if it.dispute_status == "Written Off":
				frappe.throw(_("Line {0}: write-offs are not posted by this app; record them in ERPNext and mark the line Resolved.").format(it.idx), frappe.ValidationError)
			postable = it.dispute_status in (None, "", "None", "Resolved")
			if it.variance_type == "Short Payment" and postable and not s.allow_partial_receipts:
				frappe.throw(_("Line {0}: short payment; mark it Disputed or enable partial receipts.").format(it.idx), frappe.ValidationError)
			if it.variance_type == "Excess Payment":
				frappe.throw(_("Line {0}: reconcile excess cash separately before allocating this receipt.").format(it.idx))
			it.applied_amount = it.reported_amount if postable else 0
			if it.tds_amount > it.applied_amount:
				frappe.throw(_("Line {0}: TDS exceeds the allocation.").format(it.idx))
			tot["exp"] += flt(it.expected_amount); tot["rep"] += flt(it.reported_amount); tot["tds"] += flt(it.tds_amount)
			tot["app"] += flt(it.applied_amount); tot["diff"] += flt(it.difference)
		self.total_expected, self.total_reported, self.total_tds = tot["exp"], tot["rep"], tot["tds"]
		self.total_applied, self.total_difference = tot["app"], tot["diff"]

	def before_submit(self):
		if not (set(frappe.get_roles()) & {"Accounts Executive", "Accounts Manager", "DSA Admin", "DSA Owner"}):
			frappe.throw(_("Only Accounts can post receipts."), frappe.PermissionError)
		for it in self.items:  # re-check against current outstanding under lock (partial receipts may have happened meanwhile)
			c = frappe.db.get_value("DSA Commission", it.commission, "outstanding_amount", for_update=True)
			if accounting.currency(it.applied_amount) > accounting.currency(c):
				frappe.throw(_("Line {0}: outstanding is now {1}; refresh the statement.").format(it.idx, c), frappe.ValidationError)

	def on_submit(self):
		pes = accounting.post_lender_receipts(self)
		for it in self.items:
			if not flt(it.applied_amount):
				continue
			c = frappe.get_doc("DSA Commission", it.commission, for_update=True)
			cash = accounting.currency(flt(it.applied_amount) - flt(it.tds_amount))
			rec, tds = flt(c.received_amount) + cash, flt(c.tds_deducted) + flt(it.tds_amount)
			rec, tds = accounting.currency(rec), accounting.currency(tds)
			out = accounting.currency(flt(c.invoice_total) - rec - tds)
			if out < 0:
				frappe.throw(_("Lender receipt exceeds the open commission."))
			frappe.db.set_value("DSA Commission", c.name, {"received_amount": rec, "tds_deducted": tds, "outstanding_amount": out,
								"status": "Received" if out == 0 else "Partially Received"})
			commission._ledger(c.name, self.receipt_date, "Receivable", "Settlement", "DSA Lender", self.lender, credit=cash,
							   ref=("DSA Lender Payout Statement", self.name), remarks=f"Receipt {self.receipt_reference}", disbursement=c.disbursement)
			if it.tds_amount:
				commission._ledger(c.name, self.receipt_date, "Receivable", "TDS", "DSA Lender", self.lender, credit=flt(it.tds_amount),
								   ref=("DSA Lender Payout Statement", self.name), remarks="TDS deducted by lender", disbursement=c.disbursement)
			it.posted = 1
			frappe.db.set_value("DSA Payout Statement Item", it.name, "posted", 1)
		self.db_set("payment_entries", ", ".join(pes))

	def on_cancel(self):
		for pe in frappe.get_all("Payment Entry", filters={"dsa_statement": self.name, "docstatus": 1}, pluck="name"):
			accounting.cancel_voucher("Payment Entry", pe)
		for it in self.items:
			if not it.posted:
				continue
			c = frappe.get_doc("DSA Commission", it.commission, for_update=True)
			cash = accounting.currency(flt(it.applied_amount) - flt(it.tds_amount))
			rec, tds = max(flt(c.received_amount) - cash, 0), max(flt(c.tds_deducted) - flt(it.tds_amount), 0)
			rec, tds = accounting.currency(rec), accounting.currency(tds)
			out = accounting.currency(flt(c.invoice_total) - rec - tds)
			frappe.db.set_value("DSA Commission", c.name, {"received_amount": rec, "tds_deducted": tds, "outstanding_amount": out,
								"status": "Invoiced" if not accounting.currency(rec + tds) else "Partially Received"})
			commission._ledger(c.name, frappe.utils.nowdate(), "Receivable", "Reversal", "DSA Lender", self.lender, debit=cash,
							   ref=("DSA Lender Payout Statement", self.name), remarks="Statement cancelled", disbursement=c.disbursement)
			if it.tds_amount:
				commission._ledger(c.name, frappe.utils.nowdate(), "Receivable", "Reversal", "DSA Lender", self.lender, debit=flt(it.tds_amount),
								   ref=("DSA Lender Payout Statement", self.name), remarks="TDS reversal", disbursement=c.disbursement)
