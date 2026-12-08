"""ERPNext accounting integration.

ERPNext (Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry, GL) is the SOURCE OF TRUTH. DSA documents hold
operational tracking and references only; they never post GL themselves. Every creator is idempotent (row locks +
reference fields on the ERPNext document) and checks company consistency. Cancellation of a DSA-linked ERPNext voucher
is only allowed through the owning DSA document (see events.guard_dsa_voucher_cancel / frappe.flags.dsa_cancelling).

NOTE: written against ERPNext v16 APIs; NOT yet executed on a live site (see docs/KNOWN_ISSUES.md).
"""
from __future__ import annotations

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import flt


@contextmanager
def allow_dsa_cancel():
	prev = frappe.flags.get("dsa_cancelling")
	frappe.flags.dsa_cancelling = True
	try:
		yield
	finally:
		frappe.flags.dsa_cancelling = prev


def cancel_voucher(doctype: str, name: str) -> None:
	if frappe.db.get_value(doctype, name, "docstatus") == 1:
		with allow_dsa_cancel():
			frappe.get_doc(doctype, name).cancel()
	elif frappe.db.get_value(doctype, name, "docstatus") == 0:
		frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)


# ------------------------------------------------------------------ configuration
def company_config(company: str):
	s = frappe.get_cached_doc("DSA Settings")
	row = next((r for r in s.accounting if r.company == company), None)
	if not row:
		frappe.throw(_("DSA Settings has no Company Accounting Configuration for {0}.").format(company), frappe.ValidationError)
	return row


def validate_company_config(row) -> None:
	"""Every account / template / cost centre in a configuration row must belong to that row's company."""
	for fn, dt in (("cost_center", "Cost Center"), ("income_account", "Account"), ("commission_expense_account", "Account"),
				   ("tds_receivable_account", "Account"), ("bank_charges_account", "Account"), ("sales_taxes_template", "Sales Taxes and Charges Template")):
		val = row.get(fn)
		if val and frappe.db.get_value(dt, val, "company") != row.company:
			frappe.throw(_("{0} {1} does not belong to company {2}.").format(dt, val, row.company), frappe.ValidationError)


def gst_rate_for(company: str) -> float:
	"""GST rate = sum of the percentage rows of the company's configured Sales Taxes template (never a typed-in rate)."""
	row = company_config(company)
	if not row.sales_taxes_template:
		frappe.throw(_("GST is enabled but company {0} has no Sales Taxes template configured.").format(company), frappe.ValidationError)
	t = frappe.get_doc("Sales Taxes and Charges Template", row.sales_taxes_template)
	return sum(flt(x.rate) for x in t.taxes if x.charge_type in ("On Net Total", "On Previous Row Total") and not x.get("included_in_print_rate"))


def _require_roles(*roles):
	if frappe.session.user != "Administrator" and not set(frappe.get_roles()) & set(roles):
		frappe.throw(_("You are not permitted to perform this accounting action."), frappe.PermissionError)


# ------------------------------------------------------------------ commission invoice batch -> Sales Invoice
def create_sales_invoice_for_batch(batch) -> str:
	"""One Sales Invoice per approved batch (draft unless DSA Settings says otherwise). Idempotent."""
	frappe.db.get_value("DSA Commission Invoice", batch.name, "name", for_update=True)
	existing = batch.sales_invoice or frappe.db.get_value("Sales Invoice", {"dsa_commission_invoice": batch.name, "docstatus": ("<", 2)}, "name")
	if existing:
		return existing
	s = frappe.get_cached_doc("DSA Settings")
	cfg = company_config(batch.company)
	validate_company_config(cfg)
	customer = frappe.db.get_value("DSA Lender", batch.lender, "customer")
	if not customer:
		frappe.throw(_("Set an ERPNext Customer on lender {0} before invoicing.").format(batch.lender), frappe.ValidationError)
	if not s.commission_item:
		frappe.throw(_("Set the Commission Service Item in DSA Settings."), frappe.ValidationError)
	items = [{"item_code": s.commission_item, "qty": 1, "rate": it.gross_commission, "cost_center": cfg.cost_center,
			  "income_account": cfg.income_account or None,
			  "description": f"Loan disbursement commission {it.commission} / {it.application}"} for it in batch.items]
	inv = frappe.get_doc({"doctype": "Sales Invoice", "customer": customer, "company": batch.company, "posting_date": batch.invoice_date,
						  "set_posting_time": 1, "due_date": batch.invoice_date, "cost_center": cfg.cost_center,
						  "dsa_commission_invoice": batch.name, "remarks": f"Commission {batch.period_from} to {batch.period_to}", "items": items})
	if flt(batch.total_gst) and cfg.sales_taxes_template:
		inv.taxes_and_charges = cfg.sales_taxes_template
		inv.set_taxes()
	elif flt(batch.total_gst):
		frappe.throw(_("Batch has GST but company {0} has no Sales Taxes template.").format(batch.company), frappe.ValidationError)
	inv.insert(ignore_permissions=True)
	if s.submit_invoice_on_generation:
		inv.submit()
	return inv.name


# ------------------------------------------------------------------ lender receipts -> Payment Entry
def post_lender_receipts(statement) -> list[str]:
	"""One Payment Entry per Sales Invoice for the lines of a submitted payout statement. Idempotent per statement+invoice."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	s = frappe.get_cached_doc("DSA Settings")
	cfg = company_config(statement.company)
	validate_company_config(cfg)
	by_invoice: dict[str, dict] = {}
	for it in statement.items:
		if not flt(it.applied_amount) or it.posted:
			continue
		si = frappe.db.get_value("DSA Commission", it.commission, "sales_invoice")
		if not si:
			frappe.throw(_("Commission {0} has no Sales Invoice.").format(it.commission), frappe.ValidationError)
		g = by_invoice.setdefault(si, {"applied": 0.0, "tds": 0.0})
		g["applied"] += flt(it.applied_amount); g["tds"] += flt(it.tds_amount)
	out = []
	for si, g in by_invoice.items():
		dup = frappe.db.get_value("Payment Entry", {"dsa_statement": statement.name, "docstatus": ("<", 2),
								  "name": ("in", frappe.get_all("Payment Entry Reference", filters={"reference_name": si, "parenttype": "Payment Entry"}, pluck="parent") or [""])}, "name")
		if dup:
			out.append(dup); continue
		cash = round(g["applied"] - g["tds"], 2)
		pe = get_payment_entry("Sales Invoice", si, party_amount=g["applied"])
		pe.company = statement.company
		pe.mode_of_payment = statement.mode_of_payment
		pe.posting_date = statement.receipt_date
		pe.reference_no, pe.reference_date = statement.receipt_reference, statement.receipt_date
		pe.dsa_statement = statement.name
		if g["tds"]:
			if not (s.tds_enabled and cfg.tds_receivable_account):
				frappe.throw(_("TDS is reported but TDS tracking / receivable account is not configured for {0}.").format(statement.company), frappe.ValidationError)
			pe.paid_amount = pe.received_amount = cash
			pe.append("deductions", {"account": cfg.tds_receivable_account, "cost_center": cfg.cost_center, "amount": g["tds"]})
		pe.insert(ignore_permissions=True)
		pe.submit()
		out.append(pe.name)
	return out


# ------------------------------------------------------------------ payouts (franchise / agent) -> Purchase Invoice + Payment Entry
def create_payout_purchase_invoice(company, beneficiary_doctype, beneficiary, lines, link_fields: dict, submit=True):
	"""lines: [(description, amount, share_row)]. TDS is computed by ERPNext from the beneficiary's Tax Withholding Category."""
	s = frappe.get_cached_doc("DSA Settings")
	cfg = company_config(company)
	validate_company_config(cfg)
	b = frappe.db.get_value(beneficiary_doctype, beneficiary, ["supplier", "tax_withholding_category"], as_dict=True)
	if not b or not b.supplier:
		frappe.throw(_("{0} {1} has no ERPNext Supplier for payout.").format(beneficiary_doctype, beneficiary), frappe.ValidationError)
	if not s.payout_item or not cfg.commission_expense_account:
		frappe.throw(_("Set the Payout Service Item and the company's Commission Expense Account in DSA Settings."), frappe.ValidationError)
	dup = frappe.db.get_value("Purchase Invoice", {**link_fields, "docstatus": ("<", 2)}, "name")
	if dup:
		return dup
	pi = frappe.get_doc({"doctype": "Purchase Invoice", "supplier": b.supplier, "company": company, "posting_date": frappe.utils.nowdate(),
						 "set_posting_time": 1, "bill_no": "-".join(str(v) for v in link_fields.values())[:140], "bill_date": frappe.utils.nowdate(),
						 "cost_center": cfg.cost_center, **link_fields,
						 "items": [{"item_code": s.payout_item, "qty": 1, "rate": amt, "cost_center": cfg.cost_center,
									"expense_account": cfg.commission_expense_account, "description": desc} for desc, amt, _row in lines]})
	if s.payout_tds_enabled and b.tax_withholding_category:
		pi.apply_tds = 1
		pi.tax_withholding_category = b.tax_withholding_category
	pi.insert(ignore_permissions=True)
	if submit:
		pi.submit()
	return pi.name


def pay_purchase_invoice(pi_name, amount, company, mode_of_payment, reference_no, reference_date, posting_date, link_fields: dict):
	"""Payment Entry against a Purchase Invoice for `amount` (capped to ERPNext's own outstanding)."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	pi = frappe.db.get_value("Purchase Invoice", pi_name, ["docstatus", "outstanding_amount", "company"], as_dict=True)
	if pi.docstatus != 1 or pi.company != company:
		frappe.throw(_("Purchase Invoice {0} is not a submitted invoice of {1}.").format(pi_name, company), frappe.ValidationError)
	if flt(amount) <= 0 or flt(amount) > flt(pi.outstanding_amount) + 0.005:
		frappe.throw(_("Payment {0} exceeds the invoice outstanding {1}.").format(amount, pi.outstanding_amount), frappe.ValidationError)
	pe = get_payment_entry("Purchase Invoice", pi_name, party_amount=amount)
	pe.mode_of_payment, pe.posting_date = mode_of_payment, posting_date
	pe.reference_no, pe.reference_date = reference_no, reference_date
	for k, v in link_fields.items():
		pe.set(k, v)
	pe.insert(ignore_permissions=True)
	pe.submit()
	return pe.name


def post_employee_payout(settlement, item) -> str:
	"""Employee commission payout as a Journal Entry (no supplier). Idempotent per settlement item."""
	cfg = company_config(settlement.company)
	validate_company_config(cfg)
	dup = frappe.db.get_value("Journal Entry", {"dsa_settlement": settlement.name, "user_remark": ("like", f"%{item.name}%"), "docstatus": ("<", 2)}, "name")
	if dup:
		return dup
	if not cfg.commission_expense_account:
		frappe.throw(_("Set the Commission Expense Account for {0}.").format(settlement.company), frappe.ValidationError)
	bank = frappe.db.get_value("Mode of Payment Account", {"parent": settlement.mode_of_payment, "company": settlement.company}, "default_account")
	if not bank:
		frappe.throw(_("Mode of Payment {0} has no account for {1}.").format(settlement.mode_of_payment, settlement.company), frappe.ValidationError)
	je = frappe.get_doc({"doctype": "Journal Entry", "voucher_type": "Journal Entry", "company": settlement.company,
						 "posting_date": settlement.posting_date, "cheque_no": settlement.reference_no,
						 "cheque_date": settlement.reference_date or settlement.posting_date, "dsa_settlement": settlement.name,
						 "user_remark": f"Employee commission {settlement.party} [{item.name}]",
						 "accounts": [{"account": cfg.commission_expense_account, "debit_in_account_currency": item.amount, "cost_center": cfg.cost_center},
									  {"account": bank, "credit_in_account_currency": item.amount, "cost_center": cfg.cost_center}]})
	je.insert(ignore_permissions=True); je.submit()
	return je.name


def create_credit_note(commission: str, amount: float, reason: str, link_batch: str | None = None) -> str:
	"""Draft Sales Invoice return (credit note) for a lender clawback. ERPNext posts the GL when Accounts submits it."""
	from erpnext.controllers.sales_and_purchase_return import make_return_doc
	si = frappe.db.get_value("DSA Commission", commission, "sales_invoice")
	if not si:
		frappe.throw(_("Commission has no Sales Invoice to credit."), frappe.ValidationError)
	ret = make_return_doc("Sales Invoice", si)
	line = next((i for i in ret.items if commission in (i.description or "")), ret.items[0])
	line.qty, line.rate = -1, amount
	ret.items = [line]
	ret.dsa_commission_invoice = link_batch or frappe.db.get_value("DSA Commission", commission, "commission_invoice")
	ret.remarks = reason
	ret.insert(ignore_permissions=True)
	return ret.name
