"""ERPNext accounting integration.

ERPNext (Sales Invoice, Purchase Invoice, Payment Entry, Journal Entry, GL) is the SOURCE OF TRUTH. DSA documents hold
operational tracking and references only; they never post GL themselves. Every creator is idempotent (row locks +
reference fields on the ERPNext document) and checks company consistency. Cancellation of a DSA-linked ERPNext voucher
is only allowed through the owning DSA document (see events.guard_dsa_voucher_cancel / frappe.flags.dsa_cancelling).

NOTE: written against ERPNext v16 APIs; NOT yet executed on a live site (see docs/KNOWN_ISSUES.md).
"""
from __future__ import annotations

from contextlib import contextmanager

from .utils import finance

import frappe
from frappe import _
from frappe.utils import flt, rounded
from erpnext.accounts.utils import get_currency_precision


def currency(value):
	return rounded(flt(value), get_currency_precision())


def invoice_due(invoice):
	"""ERPNext posts rounded_total when enabled, otherwise grand_total."""
	return currency(invoice.rounded_total or invoice.grand_total)


def allocate_invoice(total, amounts):
	"""Largest remainder allocation in minor units, stable for ties and cancellation."""
	scale = 10 ** get_currency_precision()
	units = round(currency(total) * scale)
	weights = [round(currency(v) * scale) for v in amounts]
	base = sum(weights)
	if units <= 0 or base <= 0 or min(weights) < 0:
		frappe.throw(_("Invalid commission invoice allocation."))
	parts, residuals = zip(*(divmod(units * w, base) for w in weights))
	result = list(parts)
	for i in sorted(range(len(parts)), key=residuals.__getitem__, reverse=True)[:units - sum(parts)]:
		result[i] += 1
	if not all(result):
		frappe.throw(_("Invoice allocation produced a zero commission. Review the batch."))
	return [value / scale for value in result]


def payment_amount(dt, name, company, requested, links):
	"""Check the actual ERP balance under lock before ERPNext builds references."""
	row = frappe.db.get_value(dt, name, ["docstatus", "company", "outstanding_amount", *links],
							  as_dict=True, for_update=True)
	if not row or row.docstatus != 1 or row.company != company or any(row[k] != v for k, v in links.items()):
		frappe.throw(_("Invalid invoice, company or DSA link for {0}.").format(name))
	amount = currency(requested)
	balance = currency(row.outstanding_amount)
	if amount <= 0 or amount > balance:
		frappe.throw(_("Payment {0} must be positive and within invoice outstanding {1}.").format(amount, balance))
	return amount


def verify_allocation(pe, invoice, amount):
	allocated = sum(flt(r.allocated_amount) for r in pe.references if r.reference_name == invoice)
	if currency(allocated) != amount or currency(pe.unallocated_amount):
		frappe.throw(_("ERPNext payment allocation differs from the DSA amount for {0}.").format(invoice))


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
def guard_approval_save(doc):
	"""Approval actions persist transitions separately. Ordinary edits are draft-only."""
	before = doc.get_doc_before_save()
	if doc.status != "Draft" or (before and before.status != "Draft"):
		frappe.throw(_("Only draft documents can be edited. Use the approval or cancellation actions."))


def company_config(company: str):
	s = frappe.get_cached_doc("DSA Settings")
	row = next((r for r in s.accounting if r.company == company), None)
	if not row:
		frappe.throw(_("DSA Settings has no Company Accounting Configuration for {0}.").format(company), frappe.ValidationError)
	return row


ACCOUNT_RULES = {  # field -> (root_type, account_types allowed or None, strict). strict=False => advisory message only
	"income_account": ("Income", None, True),
	"commission_expense_account": ("Expense", None, True),
	"commission_receivable_account": (None, ("Receivable",), True),
	"franchise_payable_account": (None, ("Payable",), True),
	"agent_payable_account": (None, ("Payable",), True),
	"tds_receivable_account": ("Asset", None, True),
	"tds_payable_account": ("Liability", None, True),
	"gst_output_account": ("Liability", ("Tax",), False),
	"gst_input_account": ("Asset", ("Tax",), False),
	"cash_account": (None, ("Cash",), False),
	"bank_charges_account": (None, None, True),
}


def validate_company_config(row) -> None:
	"""Every mapped account / template / cost centre must belong to the row's company, be a ledger (non-group) account, and have the
	right root / account type for its purpose. No account or rate is invented: the mapping is entirely configuration."""
	templates = [(f"{side.lower()}_{scope}_gst", f"{side} Taxes and Charges Template")
		for side in ("Sales", "Purchase") for scope in ("intrastate", "interstate")]
	for fn, dt in [("cost_center", "Cost Center"), ("sales_taxes_template", "Sales Taxes and Charges Template"), *templates]:
		val = row.get(fn)
		if val and frappe.db.get_value(dt, val, "company") != row.company:
			frappe.throw(_("{0} {1} does not belong to company {2}.").format(dt, val, row.company), frappe.ValidationError)
	for fn, (root, types, strict) in ACCOUNT_RULES.items():
		val = row.get(fn)
		if not val:
			continue
		acc = frappe.db.get_value("Account", val, ["company", "is_group", "root_type", "account_type"], as_dict=True)
		if not acc or acc.company != row.company:
			frappe.throw(_("Account {0} ({1}) does not belong to company {2}.").format(val, fn, row.company), frappe.ValidationError)
		if acc.is_group:
			frappe.throw(_("Account {0} is a group account; choose a ledger account.").format(val), frappe.ValidationError)
		problems = []
		if root and acc.root_type != root:
			problems.append(_("must be a {0} account").format(root))
		if types and acc.account_type not in types:
			problems.append(_("must have account type {0}").format("/".join(types)))
		if problems:
			msg = _("Account {0} ({1}) {2}.").format(val, fn, "; ".join(problems))
			if strict:
				frappe.throw(msg, frappe.ValidationError)
			frappe.msgprint(msg, indicator="orange")


def gst_rate_for(company: str) -> float:
	"""GST rate = sum of the percentage rows of the company's configured Sales Taxes template (never a typed-in rate)."""
	row = company_config(company)
	if not row.sales_taxes_template:
		frappe.throw(_("GST is enabled but company {0} has no Sales Taxes template configured.").format(company), frappe.ValidationError)
	return sum(flt(x.rate) for x in template_taxes(company, row.sales_taxes_template))


def template_taxes(company, template):
	t = frappe.get_doc("Sales Taxes and Charges Template", template)
	if getattr(t, "disabled", False) or t.company != company or not t.taxes or any(
		x.charge_type != "On Net Total" or x.included_in_print_rate or flt(x.rate) <= 0 for x in t.taxes
	):
		frappe.throw(_("Commission GST requires a company-specific, exclusive percentage template on net total."))
	return t.taxes


def profile_taxes(profile):
	if not profile.sales_template:
		return []
	taxes = template_taxes(profile.company, profile.sales_template)
	for row in taxes:
		account = frappe.db.get_value("Account", row.account_head, ["company", "is_group", "account_type", "root_type", "disabled"], as_dict=True)
		if not account or account.company != profile.company or account.is_group or account.disabled or account.account_type != "Tax" or account.root_type != "Liability":
			frappe.throw(_("Select a company output tax ledger for {0}.").format(row.account_head))
	return taxes


def resolve_sales_profile(profile, cfg):
	if profile.treatment == "Forward Charge" and not profile.sales_template:
		template = cfg.sales_intrastate_gst if profile.supplier_state == profile.place_of_supply else cfg.sales_interstate_gst
		return frappe._dict(treatment=profile.treatment, company=profile.company, sales_template=template,
			supplier_state=profile.supplier_state, place_of_supply=profile.place_of_supply)
	return profile


def commission_gst(settings, company, lender, on, gross, unit=None, branch=None):
	from .utils.gst import components, select_profile

	try:
		profile = select_profile(settings.get("gst_profiles") or [], company, lender, on, unit, branch)
		if not profile:
			rate = gst_rate_for(company)
			return rate, finance.apply_tax(gross, rate), {}
		registration_links = {"company_registration": getattr(profile, "company_registration", None),
			"party_registration": getattr(profile, "party_registration", None)}
		if profile.treatment == "Forward Charge" and not profile.sales_template:
			profile = resolve_sales_profile(profile, company_config(company))
		taxes = profile_taxes(profile)
		amounts = components(profile, taxes, gross)
	except ValueError as exc:
		frappe.throw(str(exc))
	return sum(flt(t.rate) for t in taxes), finance.money(sum(amounts.values())), {
		**amounts, **registration_links, "gst_treatment": profile.treatment, "gst_template": profile.sales_template,
		"gst_supplier_state": profile.supplier_state, "gst_place_of_supply": profile.place_of_supply,
	}


def check_sales_registration(inv, batch, assign=False):
	from .dsa.doctype.dsa_gst_registration.dsa_gst_registration import sales_pair

	row = frappe.db.get_value("DSA Commission", batch.items[0].commission,
		["company_registration", "party_registration", "gst_treatment", "gst_supplier_state"], as_dict=True)
	if not row.gst_treatment:
		return
	row.update(dict(company=batch.company, lender=batch.lender, treatment=row.gst_treatment, supplier_state=row.gst_supplier_state))
	company, customer = sales_pair(row, inv.posting_date)
	for field, value in (("company_tax_id", company.gstin), ("tax_id", customer.gstin)):
		if assign:
			inv.set(field, value)
		elif (inv.get(field) or "") != (value or ""):
			frappe.throw(_("Invoice tax IDs differ from reviewed GST registrations. Check company and customer tax IDs."))


def batch_gst(batch, cfg):
	rows = frappe.get_all("DSA Commission", filters={"name": ("in", [i.commission for i in batch.items])},
		fields=["gst_treatment", "gst_template", "gst_supplier_state", "gst_place_of_supply", "gst_rate",
				"company_registration", "party_registration", "gst_applicable", "cgst_amount", "sgst_amount", "igst_amount"])
	if len(rows) != len(batch.items):
		frappe.throw(_("Check the commission references in this batch."))
	if not any(r.gst_treatment for r in rows):
		return cfg.sales_taxes_template if flt(batch.total_gst) else None, [], False
	if len({(r.gst_treatment, r.gst_template, r.gst_supplier_state, r.gst_place_of_supply, r.gst_rate, r.company_registration, r.party_registration) for r in rows}) != 1:
		frappe.throw(_("Separate commissions by GST treatment, location, rate and template before invoicing."))
	first = rows[0]
	if first.gst_treatment == "Reverse Charge":
		return None, [], True
	profile = frappe._dict(company=batch.company, supplier_state=first.gst_supplier_state,
		place_of_supply=first.gst_place_of_supply, treatment=first.gst_treatment, sales_template=first.gst_template)
	taxes = profile_taxes(profile)
	from .utils.gst import components
	try:
		keys = components(profile, taxes, 0)
	except ValueError as exc:
		frappe.throw(str(exc))
	if sum(flt(t.rate) for t in taxes) != first.gst_rate:
		frappe.throw(_("GST rates changed after accrual. Review the batch."))
	return first.gst_template, [(t.account_head, currency(sum(flt(r.get(k)) for r in rows))) for t, k in zip(taxes, keys)], False



RCM_NOTE = "GST payable by recipient under reverse charge."


def apply_gst_template(invoice, template):
	"""Before insert, dict-built invoices may not yet satisfy ERPNext's is_new() check."""
	if invoice.get("taxes"):
		frappe.throw(_("Review existing tax rows before applying the GST template."))
	invoice.taxes_and_charges = template
	invoice.append_taxes_from_master()
	if not invoice.get("taxes"):
		frappe.throw(_("The GST template did not populate invoice tax rows."))


def validate_gst_invoice(inv, template, expected, reverse):
	if reverse and (inv.taxes or RCM_NOTE not in (inv.remarks or "")):
		frappe.throw(_("Reverse charge invoices require the reverse charge declaration and no sales tax rows."))
	if expected and (inv.taxes_and_charges != template or
			[(t.account_head, currency(t.tax_amount)) for t in inv.taxes] != expected):
		frappe.throw(_("Invoice GST ledgers or amounts differ from the commission breakdown."))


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
	if cfg.commission_receivable_account:
		inv.debit_to = cfg.commission_receivable_account
	template, expected, reverse = batch_gst(batch, cfg)
	check_sales_registration(inv, batch, assign=True)
	if reverse:
		inv.flags.dont_auto_add_taxes = True
		inv.remarks += " " + RCM_NOTE
	if template:
		apply_gst_template(inv, template)
	elif flt(batch.total_gst):
		frappe.throw(_("Batch has GST but company {0} has no Sales Taxes template.").format(batch.company), frappe.ValidationError)
	inv.insert(ignore_permissions=True)
	check_sales_registration(inv, batch)
	if currency(inv.total_taxes_and_charges) != currency(batch.total_gst):
		frappe.throw(_("ERPNext taxes differ from the approved commission batch. Review the tax template."))
	validate_gst_invoice(inv, template, expected, reverse)
	if s.submit_invoice_on_generation and not reverse:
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
		g = by_invoice.setdefault(si, {"applied": 0.0, "tds": 0.0, "batch": it.commission_invoice})
		g["applied"] += flt(it.applied_amount); g["tds"] += flt(it.tds_amount)
	out = []
	for si, g in by_invoice.items():
		dup = frappe.db.get_value("Payment Entry", {"dsa_statement": statement.name, "docstatus": ("<", 2),
								  "name": ("in", frappe.get_all("Payment Entry Reference", filters={"reference_name": si, "parenttype": "Payment Entry"}, pluck="parent") or [""])}, "name")
		if dup:
			out.append(dup); continue
		g["applied"] = payment_amount("Sales Invoice", si, statement.company, g["applied"],
									  {"dsa_commission_invoice": g["batch"]})
		cash = currency(g["applied"] - g["tds"])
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
		verify_allocation(pe, si, g["applied"])
		out.append(pe.name)
	return out


# ------------------------------------------------------------------ payouts (franchise / agent) -> Purchase Invoice + Payment Entry
def create_payout_purchase_invoice(company, beneficiary_doctype, beneficiary, lines, link_fields: dict, submit=True, settlement=None):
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
	payable = {"DSA Entity": cfg.franchise_payable_account, "DSA Agent": cfg.agent_payable_account}.get(beneficiary_doctype)
	if payable:
		pi.credit_to = payable
	category, group = frappe.db.get_value("Supplier", b.supplier, ["tax_withholding_category", "tax_withholding_group"])
	if b.tax_withholding_category and b.tax_withholding_category != category:
		frappe.throw(_("Reconcile the beneficiary and Supplier withholding categories before payout."))
	if category or group:
		if not s.payout_tds_enabled:
			frappe.throw(_("Review payout TDS settings before invoicing a Supplier configured for withholding."))
		pi.apply_tds = 1
	expected = None
	if settlement and settlement.get("apply_input_gst"):
		from .purchase_gst import prepare_invoice
		expected = prepare_invoice(pi, settlement, cfg)
		supplier_gstin = pi.tax_id
	pi.insert(ignore_permissions=True)
	if expected:
		if pi.tax_id != supplier_gstin:
			frappe.throw(_("Check the Supplier tax ID against its reviewed GST registration."))
		from .purchase_gst import verify_invoice
		verify_invoice(pi, expected)
	if submit:
		pi.submit()
		if expected:
			verify_invoice(pi, expected)
	return pi.name


def pay_purchase_invoice(pi_name, amount, company, mode_of_payment, reference_no, reference_date, posting_date, link_fields: dict):
	"""Allocate exactly the requested amount or reject the transaction."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	amount = payment_amount("Purchase Invoice", pi_name, company, amount, link_fields)
	pe = get_payment_entry("Purchase Invoice", pi_name, party_amount=amount)
	pe.mode_of_payment, pe.posting_date = mode_of_payment, posting_date
	pe.reference_no, pe.reference_date = reference_no, reference_date
	for k, v in link_fields.items():
		pe.set(k, v)
	pe.insert(ignore_permissions=True)
	pe.submit()
	verify_allocation(pe, pi_name, amount)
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
	lines = [i for i in ret.items if commission in (i.description or "").split()]
	if len(lines) != 1:
		frappe.throw(_("Cannot uniquely identify the commission line to credit."))
	line = lines[0]
	line.qty, line.rate = -1, amount
	ret.items = [line]
	ret.dsa_commission_invoice = link_batch or frappe.db.get_value("DSA Commission", commission, "commission_invoice")
	ret.remarks = reason
	ret.insert(ignore_permissions=True)
	return ret.name
