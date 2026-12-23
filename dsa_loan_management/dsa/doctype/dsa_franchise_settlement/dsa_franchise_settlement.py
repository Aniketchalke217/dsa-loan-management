import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, now_datetime, nowdate

from dsa_loan_management import accounting, commission
from dsa_loan_management.permissions import assert_role
from dsa_loan_management.utils import finance

PREPARE = ("Accounts Executive", "DSA Admin", "DSA Owner")
APPROVE = ("Accounts Manager", "DSA Admin", "DSA Owner")
TOL = 0.005


class DSAFranchiseSettlement(Document):
	"""Controlled settlement of franchise commission shares: eligible shares - approved clawbacks - other approved
	deductions; TDS computed by ERPNext on the Purchase Invoice; partial payments via ERPNext Payment Entries."""

	def before_save(self):
		accounting.guard_approval_save(self)

	def validate(self):
		from dsa_loan_management.purchase_gst import preview

		if getdate(self.period_to) < getdate(self.period_from):
			frappe.throw(_("Period To precedes Period From."), frappe.ValidationError)
		if frappe.db.get_value("DSA Entity", self.franchise_entity, "entity_type") != "Franchise":
			frappe.throw(_("The settlement beneficiary must be a Franchise entity."), frappe.ValidationError)
		if not self.items:
			frappe.throw(_("Fetch or add eligible shares."), frappe.ValidationError)
		if len({it.share_row for it in self.items}) != len(self.items):
			frappe.throw(_("A franchise share may appear only once per settlement."))
		requires_receipt = frappe.get_cached_doc("DSA Settings").payout_requires_receipt
		g = cb = oth = 0.0
		for it in self.items:
			sh = frappe.db.get_value("DSA Commission Share", {"parent": it.commission, "name": it.share_row},
									 ["beneficiary_doctype", "beneficiary", "share_type", "amount", "paid_amount", "status", "settlement_reference"], as_dict=True, for_update=True)
			c = frappe.db.get_value("DSA Commission", it.commission, ["company", "status", "application", "received_amount", "tds_deducted", "invoice_total"], as_dict=True, for_update=True)
			if not sh or (sh.beneficiary_doctype, sh.beneficiary) != ("DSA Entity", self.franchise_entity) or sh.share_type != "Franchise Share":
				frappe.throw(_("Row {0}: not a Franchise Share of {1}.").format(it.idx, self.franchise_entity), frappe.ValidationError)
			if c.company != self.company or c.status in commission.INACTIVE:
				frappe.throw(_("Row {0}: commission belongs to another company or is cancelled.").format(it.idx), frappe.ValidationError)
			if self.status in ("Draft", "Pending Approval") and sh.settlement_reference and sh.settlement_reference != self.name:
				frappe.throw(_("Row {0}: share is already in settlement {1}.").format(it.idx, sh.settlement_reference), frappe.ValidationError)
			if requires_receipt and self.status in ("Draft", "Pending Approval", "Approved"):
				ratio = (flt(c.received_amount) + flt(c.tds_deducted)) / flt(c.invoice_total) if c.invoice_total else 0
				if flt(it.gross_share) > finance.releasable_amount(sh.amount, sh.paid_amount, ratio) + TOL:
					frappe.throw(_("Row {0}: franchise share exceeds lender receipts.").format(it.idx))
			it.application = c.application
			if flt(it.gross_share) <= 0 or flt(it.gross_share) > flt(sh.amount) - flt(sh.paid_amount) + TOL:
				frappe.throw(_("Row {0}: eligible share exceeds what is outstanding on the share.").format(it.idx), frappe.ValidationError)
			if flt(it.other_deduction) < 0 or flt(it.clawback_deduction) < 0:
				frappe.throw(_("Row {0}: deductions cannot be negative.").format(it.idx), frappe.ValidationError)
			it.net_amount = accounting.currency(flt(it.gross_share) - flt(it.clawback_deduction) - flt(it.other_deduction))
			if it.net_amount < -TOL:
				frappe.throw(_("Row {0}: deductions exceed the eligible share.").format(it.idx), frappe.ValidationError)
			if it.clawback:
				cl = frappe.db.get_value("DSA Commission Clawback", it.clawback, ["status", "commission", "franchise_recovery_amount", "franchise_share_row", "franchise_settlement"], as_dict=True)
				if cl.status not in ("Approved", "Applied") or cl.commission != it.commission or cl.franchise_share_row != it.share_row \
						or (cl.franchise_settlement and cl.franchise_settlement != self.name):
					frappe.throw(_("Row {0}: clawback is not an approved, unapplied recovery for this share.").format(it.idx), frappe.ValidationError)
				if flt(it.clawback_deduction) > flt(cl.franchise_recovery_amount) + TOL:
					frappe.throw(_("Row {0}: recovery exceeds the approved franchise recovery amount.").format(it.idx), frappe.ValidationError)
			elif flt(it.clawback_deduction):
				frappe.throw(_("Row {0}: a clawback deduction needs an approved clawback record.").format(it.idx), frappe.ValidationError)
			g += flt(it.gross_share); cb += flt(it.clawback_deduction); oth += flt(it.other_deduction)
		self.receiver_entity = frappe.db.get_value("DSA Commission", self.items[0].commission, "commission_receiver_entity")
		self.gross_share, self.clawback_deductions, self.other_deductions = g, cb, oth
		self.net_before_tds = accounting.currency(g - cb - oth)
		if self.status in ("Draft", "Pending Approval"):
			self.net_payable = self.net_before_tds
			self.outstanding_amount = self.net_before_tds
		preview(self)

	@frappe.whitelist()
	def fetch_eligible(self):
		assert_role(*PREPARE)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		s = frappe.get_cached_doc("DSA Settings")
		shares = frappe.db.sql("""select s.name share_row, s.parent commission, s.amount, s.paid_amount, c.received_amount, c.tds_deducted, c.invoice_total
			from `tabDSA Commission Share` s join `tabDSA Commission` c on c.name = s.parent
			where s.beneficiary_doctype='DSA Entity' and s.beneficiary=%s and s.share_type='Franchise Share'
			and s.status in ('Accrued','Partially Paid') and ifnull(s.settlement_reference,'')='' and c.company=%s and c.status not in ('Cancelled','Superseded')
			and c.calculation_date between %s and %s""", (self.franchise_entity, self.company, self.period_from, self.period_to), as_dict=True)
		rows = []
		for r in shares:
			ratio = (flt(r.received_amount) + flt(r.tds_deducted)) / flt(r.invoice_total) if flt(r.invoice_total) else 0
			elig = finance.releasable_amount(r.amount, r.paid_amount, ratio) if s.payout_requires_receipt else flt(r.amount) - flt(r.paid_amount)
			if elig <= 0:
				continue
			row = {"commission": r.commission, "share_row": r.share_row, "gross_share": elig}
			cl = frappe.db.get_value("DSA Commission Clawback", {"commission": r.commission, "franchise_share_row": r.share_row, "status": "Approved",
									 "franchise_settlement": ("is", "not set"), "franchise_recovery_amount": (">", 0)},
									 ["name", "franchise_recovery_amount"], as_dict=True)
			if cl and flt(cl.franchise_recovery_amount) <= elig + TOL:
				row.update(clawback=cl.name, clawback_deduction=cl.franchise_recovery_amount)
			rows.append(row)
		self.set("items", rows)
		self.save()
		return len(rows)

	def _go(self, to, frm):
		if self.status not in frm:
			frappe.throw(_("Action not allowed in status {0}.").format(self.status), frappe.ValidationError)
		self.db_set("status", to)

	@frappe.whitelist()
	def submit_for_approval(self):
		assert_role(*PREPARE)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		self.validate()
		self._go("Pending Approval", ("Draft",))

	@frappe.whitelist()
	def approve(self):
		assert_role(*APPROVE)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		if self.owner == frappe.session.user and frappe.session.user != "Administrator":
			frappe.throw(_("Maker-checker: the preparer cannot approve."), frappe.PermissionError)
		if any(flt(i.other_deduction) for i in self.items) and not (set(frappe.get_roles()) & {"DSA Admin", "DSA Owner", "Accounts Manager"}):
			frappe.throw(_("Not permitted to approve other deductions."), frappe.PermissionError)
		self._go("Approved", ("Pending Approval",))
		self.db_set({"approved_by": frappe.session.user, "approved_on": now_datetime()})

	@frappe.whitelist()
	def generate_invoice(self):
		"""Reserve shares under lock, create + submit the Purchase Invoice (TDS by ERPNext), update statuses. Idempotent."""
		assert_role(*PREPARE, *APPROVE)
		frappe.has_permission(self.doctype, "read", self, throw=True)
		frappe.db.get_value(self.doctype, self.name, "name", for_update=True)
		self.reload()
		if self.status != "Approved":
			frappe.throw(_("Approve the settlement before generating the invoice."), frappe.ValidationError)
		for it in self.items:
			if frappe.db.get_value("DSA Commission", it.commission, "status", for_update=True) in commission.INACTIVE:
				frappe.throw(_("Commission is no longer active."))
			sh = frappe.db.get_value("DSA Commission Share", it.share_row, ["settlement_reference", "status"], as_dict=True, for_update=True)
			if sh.settlement_reference and sh.settlement_reference != self.name or sh.status in ("Paid", *commission.INACTIVE):
				frappe.throw(_("Share {0} is no longer available.").format(it.share_row), frappe.ValidationError)
		self.validate()
		lines = [(f"Franchise commission share {i.commission} / {i.application}" + (f" less clawback {i.clawback}" if i.clawback else ""), flt(i.net_amount), i.share_row)
				 for i in self.items if flt(i.net_amount) > 0]
		if not lines:
			frappe.throw(_("Nothing payable after deductions."), frappe.ValidationError)
		pi_name = accounting.create_payout_purchase_invoice(self.company, "DSA Entity", self.franchise_entity, lines,
															{"dsa_franchise_settlement": self.name}, settlement=self)
		pi = frappe.get_doc("Purchase Invoice", pi_name)
		tds = accounting.currency(sum(abs(flt(t.tax_amount_after_discount_amount)) for t in pi.taxes
									  if t.is_tax_withholding_account and t.add_deduct_tax == "Deduct"))
		self.db_set({"purchase_invoice": pi_name, "tds_amount": tds, "net_payable": accounting.invoice_due(pi), "outstanding_amount": pi.outstanding_amount,
					 "status": "Invoiced"})
		for it in self.items:
			frappe.db.set_value("DSA Commission Share", it.share_row, {"status": "In Settlement", "settlement_reference": self.name,
								"purchase_invoice": pi_name})
			if it.clawback:
				frappe.db.set_value("DSA Commission Clawback", it.clawback, {"franchise_settlement": self.name, "status": "Applied"})
		return pi_name

	@frappe.whitelist()
	def record_payment(self, amount, mode_of_payment, reference_no, reference_date=None, payment_date=None):
		assert_role("Accounts Executive", "Accounts Manager", "DSA Admin", "DSA Owner")
		frappe.has_permission(self.doctype, "read", self, throw=True)
		if self.status not in ("Invoiced", "Partially Paid"):
			frappe.throw(_("Payments can be recorded only against an invoiced settlement."), frappe.ValidationError)
		frappe.db.get_value("DSA Franchise Settlement", self.name, "name", for_update=True)
		self.reload()
		if self.status not in ("Invoiced", "Partially Paid") or any(p.reference_no == reference_no for p in self.payments):
			frappe.throw(_("Settlement is already paid or payment reference was used."))
		amount = accounting.currency(amount)
		pe = accounting.pay_purchase_invoice(self.purchase_invoice, amount, self.company, mode_of_payment, reference_no,
											 reference_date or nowdate(), payment_date or nowdate(), {"dsa_franchise_settlement": self.name})
		self._sync_after_payment(pe, amount, payment_date or nowdate(), reference_no)
		return pe

	def _sync_after_payment(self, pe, amount, pdate, ref):
		"""Allocate cumulative payments to share rows by ratio of net payable. Using cumulative ratios means partial payments
		always add up exactly to the settled share (the final payment absorbs rounding)."""
		pi = frappe.db.get_value("Purchase Invoice", self.purchase_invoice, ["outstanding_amount", "grand_total", "rounded_total"], as_dict=True)
		net_payable = accounting.invoice_due(pi)
		prev_paid = sum(flt(p.amount) for p in self.payments)
		new_paid = accounting.currency(prev_paid + flt(amount))
		fully_paid = accounting.currency(pi.outstanding_amount) == 0
		old_ratio = min(prev_paid / net_payable, 1.0)
		new_ratio = 1.0 if fully_paid else min(new_paid / net_payable, 1.0)
		self.append("payments", {"payment_entry": pe, "payment_date": pdate, "amount": amount, "reference_no": ref})
		for it in self.items:
			sh = frappe.get_doc("DSA Commission Share", it.share_row)
			d_gross = accounting.currency(accounting.currency(flt(it.gross_share) * new_ratio) - accounting.currency(flt(it.gross_share) * old_ratio))
			d_net = accounting.currency(accounting.currency(flt(it.net_amount) * new_ratio) - accounting.currency(flt(it.net_amount) * old_ratio))
			paid = min(flt(sh.paid_amount) + d_gross, flt(sh.amount))
			out = max(accounting.currency(flt(sh.amount) - paid), 0)
			frappe.db.set_value("DSA Commission Share", sh.name, {
				"paid_amount": paid, "outstanding_amount": out,
				"status": "In Settlement" if not fully_paid else ("Paid" if out <= 0 else "Partially Paid"),
				"settlement_reference": None if fully_paid else self.name})
			if d_net:
				commission._ledger(it.commission, pdate, "Payable", "Settlement", "DSA Entity", self.franchise_entity, debit=d_net,
								   share_row=it.share_row, ref=("DSA Franchise Settlement", self.name), remarks=f"Franchise payout {ref}")
		self.net_payable = net_payable
		self.paid_amount = new_paid
		self.outstanding_amount = pi.outstanding_amount
		self.status = "Paid" if fully_paid else "Partially Paid"
		self.flags.ignore_validate = True
		self.save(ignore_permissions=True)

	@frappe.whitelist()
	def cancel_settlement(self, reason):
		assert_role(*PREPARE, *APPROVE)
		frappe.has_permission(self.doctype, "write", self, throw=True)
		if not reason:
			frappe.throw(_("A reason is required."), frappe.ValidationError)
		if self.payments:
			frappe.throw(_("Payments exist. Reverse them first."), frappe.ValidationError)
		if self.status == "Cancelled":
			frappe.throw(_("Already cancelled."), frappe.ValidationError)
		if self.purchase_invoice:
			accounting.cancel_voucher("Purchase Invoice", self.purchase_invoice)
		for it in self.items:
			sh = frappe.db.get_value("DSA Commission Share", it.share_row, ["paid_amount", "amount", "settlement_reference"], as_dict=True)
			if sh.settlement_reference == self.name:
				frappe.db.set_value("DSA Commission Share", it.share_row, {"status": "Partially Paid" if flt(sh.paid_amount) else "Accrued",
									"settlement_reference": None, "purchase_invoice": None})
			if it.clawback and frappe.db.get_value("DSA Commission Clawback", it.clawback, "franchise_settlement") == self.name:
				frappe.db.set_value("DSA Commission Clawback", it.clawback, {"franchise_settlement": None, "status": "Approved"})
		self.db_set({"status": "Cancelled", "remarks": reason, "purchase_invoice": None})
