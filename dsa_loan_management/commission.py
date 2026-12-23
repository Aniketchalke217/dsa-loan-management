"""Commission engine: rule selection -> gross commission -> shares -> ledger. Idempotent per disbursement."""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from dsa_loan_management.notifications import notify
from dsa_loan_management.utils import finance

INACTIVE = ("Cancelled", "Superseded")
SHARE_RULE_TYPES = ("Franchise Share", "DSA Override", "Employee Commission", "Agent Commission")
RULE_FIELDS = ["name", "rule_type", "is_active", "priority", "lender", "loan_product", "lender_loan_product", "business_model",
			   "commission_arrangement", "valid_from", "valid_to", "calculation_type", "value", "calculation_base",
			   "min_commission", "max_commission", "employee_basis", "fixed_employee", "gst_applicable", "tds_applicable", "tds_percent"]


class CommissionRuleMissing(frappe.ValidationError):
	pass


def business_model_of(owner_entity, operating_entity):
	t = lambda e: frappe.db.get_value("DSA Entity", e, "entity_type") if e else None
	if t(owner_entity) == "DSA" and t(operating_entity) == "DSA":
		return "DSA Owned & DSA Operated"
	if t(owner_entity) == "DSA":
		return "DSA Owned & Franchise Operated"
	return "Franchise Owned & Franchise Operated"


def _ledger(commission, posting_date, ledger_type, entry_type, party_doctype, party, debit=0, credit=0, share_row=None,
			ref=None, remarks=None, disbursement=None, scope=None):
	scope = scope or frappe.db.get_value("DSA Commission", commission, ["business_owner", "operating_entity", "assigned_unit", "assigned_employee"], as_dict=True) or {}
	frappe.get_doc({"doctype": "DSA Commission Ledger", "posting_date": posting_date, "commission": commission,
					"disbursement": disbursement, "ledger_type": ledger_type, "entry_type": entry_type,
					"party_doctype": party_doctype, "party": party, "share_row": share_row, "debit": debit, "credit": credit,
					"reference_doctype": ref[0] if ref else None, "reference_name": ref[1] if ref else None, "remarks": remarks,
					**scope}).insert(ignore_permissions=True)


def outstanding(party_doctype, party, ledger_type="Payable") -> float:
	"""Ledger-derived balance (credit-debit for Payable, debit-credit for Receivable)."""
	r = frappe.db.sql("""select coalesce(sum(debit),0), coalesce(sum(credit),0) from `tabDSA Commission Ledger`
		where party_doctype=%s and party=%s and ledger_type=%s""", (party_doctype, party, ledger_type))[0]
	return flt(r[1] - r[0]) if ledger_type == "Payable" else flt(r[0] - r[1])


def resolve_beneficiary(rule, app):
	if rule.rule_type == "Franchise Share":
		op = app.operating_entity
		recv = app.commission_receiver if app.commission_receiver_type == "DSA Entity" else None
		if op and frappe.db.get_value("DSA Entity", op, "entity_type") == "Franchise" and op != recv:
			return "DSA Entity", op
	elif rule.rule_type == "DSA Override":
		bo = app.business_owner
		recv = app.commission_receiver if app.commission_receiver_type == "DSA Entity" else None
		if bo and bo != recv:
			return "DSA Entity", bo
	elif rule.rule_type == "Employee Commission":
		emp = {"Assigned Employee": app.assigned_employee, "Lead Generating Employee": app.dsa_lead_generating_employee,
			   "Fixed Employee": rule.fixed_employee}.get(rule.employee_basis or "Assigned Employee")
		if emp:
			return "Employee", emp
	elif rule.rule_type == "Agent Commission":
		agent = app.dsa_agent or app.dsa_origin_agent
		if agent:
			return "DSA Agent", agent
	return None


def active_commission(disbursement: str):
	"""The latest live (non-cancelled, non-superseded) calculation for a disbursement."""
	return frappe.db.get_value("DSA Commission",
		{"disbursement": disbursement, "status": ("not in", INACTIVE)}, "name",
		order_by="version desc", for_update=True)



def create_commission_for_disbursement(disbursement: str, supersedes: str | None = None):
	"""Background job entry point. Exactly one live calculation per confirmed disbursement (DB-locked); safe to re-run.
	The result is an immutable snapshot: later rule edits never change it. A superseded version can be replaced."""
	import json

	from dsa_loan_management import accounting
	frappe.db.get_value("DSA Loan Disbursement", disbursement, "name", for_update=True)
	existing = active_commission(disbursement)
	if existing and not supersedes:
		return existing
	if supersedes and existing:
		frappe.throw(_("Disbursement {0} already has a live commission {1}.").format(disbursement, existing), frappe.ValidationError)
	d = frappe.get_doc("DSA Loan Disbursement", disbursement)
	if d.docstatus != 1:
		return None
	app = frappe.get_doc("DSA Loan Application", d.application)
	llp = frappe.db.get_value("DSA Application Bank Link", d.bank_link, "lender_loan_product")
	loan_product = app.loan_product
	model = business_model_of(app.business_owner, app.operating_entity)
	arrangement = app.commission_arrangement or "Centralized"
	ctx = {"lender": d.lender, "loan_product": loan_product, "lender_loan_product": llp, "business_model": model,
		   "commission_arrangement": arrangement}
	on = getdate(d.disbursement_date or nowdate())
	rules = frappe.get_all("DSA Commission Rule", filters={"is_active": 1}, fields=RULE_FIELDS)
	try:
		main = finance.select_rule([r for r in rules if r.rule_type == "Lender Commission"], ctx, on)
		share_rules = finance_select_share_rules(rules, ctx, on)
	except ValueError as exc:
		return _fail(disbursement, str(exc), app)
	if not main:
		return _fail(disbursement, _("No active Lender Commission rule matches disbursement {0} ({1}, {2}).").format(disbursement, d.lender, loan_product), app)
	main = frappe._dict(main)
	slabs = [s.as_dict() for s in frappe.get_doc("DSA Commission Rule", main.name).slabs]
	slab = finance.pick_slab(slabs, d.amount)
	if slabs and not slab:
		return _fail(disbursement, _("Rule {0} has slabs but none covers {1}.").format(main.name, d.amount), app)
	ctype, cvalue = (slab["calculation_type"], slab["value"]) if slab else (main.calculation_type, main.value)
	gross = finance.calc_commission(d.amount, ctype, cvalue, main.min_commission, main.max_commission)
	s = frappe.get_cached_doc("DSA Settings")
	recv_type = app.commission_receiver_type or "DSA Entity"
	recv = app.commission_receiver or app.business_owner
	receiver_entity = recv if recv_type == "DSA Entity" else app.business_owner
	company = frappe.db.get_value("DSA Entity", receiver_entity, "company") if receiver_entity else None
	if not company:
		return _fail(disbursement, _("Map a company on the commission receiver before accrual."), app)
	gst_applicable = bool(s.gst_enabled and main.gst_applicable)
	try:
		gst_rate, gst, details = 0.0, 0.0, {}
		if gst_applicable:
			branch = frappe.db.get_value("DSA Application Bank Link", d.bank_link, "lender_branch")
			gst_rate, gst, details = accounting.commission_gst(s, company, d.lender, on, gross, app.assigned_unit, branch)
	except frappe.ValidationError as e:
		return _fail(disbursement, str(e), app)
	tds = finance.apply_tax(gross, main.tds_percent) if (s.tds_enabled and main.tds_applicable) else 0.0

	shares = []
	for r in share_rules:
		r = frappe._dict(r)
		ben = resolve_beneficiary(r, app)
		if not ben:
			continue
		base = gross if r.calculation_base == "Gross Commission" else d.amount
		share_slabs = [x.as_dict() for x in frappe.get_doc("DSA Commission Rule", r.name).slabs]
		tier = finance.pick_slab(share_slabs, d.amount)
		if share_slabs and not tier:
			return _fail(disbursement, _("No slab covers the disbursement for {0}.").format(r.name), app)
		if tier:
			r.calculation_type, r.value = tier["calculation_type"], tier["value"]
		amt = finance.calc_commission(base, r.calculation_type, r.value, r.min_commission, r.max_commission)
		if amt > 0:
			shares.append({"share_type": r.rule_type, "beneficiary_doctype": ben[0], "beneficiary": ben[1], "rule": r.name,
						   "calculation_type": r.calculation_type, "rule_value": r.value, "base_amount": base, "amount": amt,
						   "paid_amount": 0, "outstanding_amount": amt, "status": "Accrued"})
	total_shares = round(sum(x["amount"] for x in shares), 2)
	if total_shares > gross + 0.005:
		return _fail(disbursement, _("Commission shares ({0}) exceed gross commission ({1}) for {2}; fix the share rules.").format(total_shares, gross, disbursement), app)
	by_type = lambda t: round(sum(x["amount"] for x in shares if x["share_type"] == t), 2)
	rule_doc = frappe.get_doc("DSA Commission Rule", main.name)
	snapshot = {"rule": {k: (str(v) if v is not None else None) for k, v in rule_doc.as_dict().items()
						 if k in RULE_FIELDS + ["rule_name", "modified"]}, "slab": slab and {k: slab[k] for k in ("min_amount", "max_amount", "calculation_type", "value")},
				"shares": [{k: x[k] for k in ("share_type", "beneficiary_doctype", "beneficiary", "rule", "calculation_type", "rule_value")} for x in shares]}
	max_version = frappe.db.sql("select coalesce(max(version),0) from `tabDSA Commission` where disbursement=%s", disbursement)[0][0]
	version = int(max_version) + 1
	com = frappe.get_doc({
		"doctype": "DSA Commission", "disbursement": disbursement, "application": app.name, "bank_link": d.bank_link, "lender": d.lender,
		"version": version, "supersedes": supersedes,
		"loan_product": loan_product, "status": "Accrued", "rule": main.name, "calculation_type": ctype, "rule_value": cvalue,
		"commission_basis": main.calculation_base, "slab_snapshot": json.dumps(snapshot["slab"]) if slab else None,
		"rule_snapshot": json.dumps(snapshot, default=str), "calculation_date": nowdate(), "disbursed_amount": d.amount,
		"gross_commission": gross, "gst_applicable": 1 if gst_applicable else 0, "gst_rate": gst_rate, "gst_amount": gst, **details,
		"invoice_total": gross + gst, "tds_amount": tds, "adjustment_amount": 0, "received_amount": 0, "tds_deducted": 0,
		"outstanding_amount": gross + gst, "business_owner": app.business_owner, "operating_entity": app.operating_entity,
		"commission_receiver_entity": receiver_entity, "commission_receiver_type": recv_type, "commission_receiver": recv,
		"commission_arrangement": arrangement, "assigned_unit": app.assigned_unit, "assigned_employee": app.assigned_employee,
		"company": company, "shares": shares, "franchise_share_total": by_type("Franchise Share"),
		"employee_share_total": by_type("Employee Commission"), "agent_share_total": by_type("Agent Commission"),
		"dsa_override_total": by_type("DSA Override"), "dsa_retained_amount": gross - total_shares})
	com.insert(ignore_permissions=True)
	today = nowdate()
	_ledger(com.name, today, "Receivable", "Accrual", "DSA Lender", d.lender, debit=gross + gst, ref=("DSA Loan Disbursement", disbursement),
			remarks="Commission accrued (operational sub-ledger; ERPNext holds the accounting)", disbursement=disbursement)
	for row in com.shares:
		_ledger(com.name, today, "Payable", "Accrual", row.beneficiary_doctype, row.beneficiary, credit=row.amount, share_row=row.name,
				ref=("DSA Loan Disbursement", disbursement), remarks=row.share_type, disbursement=disbursement)
	frappe.db.set_value("DSA Loan Disbursement", disbursement, "commission", com.name)
	return com.name


def _fail(disbursement, msg, app):
	from dsa_loan_management import automation
	from dsa_loan_management.notifications import recipients_for
	automation.record_failure(f"commission::{disbursement}", "commission", "DSA Loan Disbursement", disbursement, msg)
	notify(recipients_for(app.business_owner, app.assigned_unit, ["Accounts Executive", "DSA Admin"]), msg, "DSA Loan Disbursement", disbursement)
	return None


def finance_select_share_rules(rules, ctx, on):
	"""One best rule per share type (most specific, then priority)."""
	out = []
	for t in SHARE_RULE_TYPES:
		best = finance.select_rule([r for r in rules if r.rule_type == t], ctx, on)
		if best:
			out.append(best)
	return out


def cancel_commission(name: str, reason: str):
	com = frappe.get_doc("DSA Commission", name)
	if com.status in INACTIVE:
		return
	if com.status != "Accrued" or com.commission_invoice or com.sales_invoice or flt(com.received_amount) or any(flt(s.paid_amount) or s.settlement_reference for s in com.shares):
		frappe.throw(_("Commission {0} has settlements/invoice and cannot be cancelled directly.").format(name), frappe.ValidationError)
	led = frappe.get_all("DSA Commission Ledger", filters={"commission": name, "entry_type": ("!=", "Reversal")},
						 fields=["ledger_type", "party_doctype", "party", "debit", "credit", "share_row", "name"])
	for r in led:
		_ledger(name, nowdate(), r.ledger_type, "Reversal", r.party_doctype, r.party, debit=r.credit, credit=r.debit,
				share_row=r.share_row, remarks=reason, disbursement=com.disbursement)
	frappe.db.set_value("DSA Commission", name, {"status": "Cancelled", "outstanding_amount": 0})
	for s in com.shares:
		frappe.db.set_value("DSA Commission Share", s.name, {"status": "Cancelled", "outstanding_amount": 0})


def _reverse_operational(com, reason: str):
	led = frappe.get_all("DSA Commission Ledger", filters={"commission": com.name, "entry_type": ("!=", "Reversal")},
						 fields=["ledger_type", "party_doctype", "party", "debit", "credit", "share_row"])
	for r in led:
		_ledger(com.name, nowdate(), r.ledger_type, "Reversal", r.party_doctype, r.party, debit=r.credit, credit=r.debit,
				share_row=r.share_row, remarks=reason, disbursement=com.disbursement)


def supersede_and_recreate(disbursement: str, reason: str, *, expected_commission: str | None = None):
	"""Replace the live calculation of a disbursement with a fresh one (new version). Only allowed before invoicing /
	receipts. Pass the reviewed commission ID on retries to avoid replacing its successor.
	The old version is kept as a Superseded snapshot with the operational ledger reversed."""
	if not reason:
		frappe.throw(_("A reason is required to supersede a commission."), frappe.ValidationError)
	frappe.db.get_value("DSA Loan Disbursement", disbursement, "name", for_update=True)
	old = active_commission(disbursement)
	if expected_commission and old != expected_commission:
		frappe.throw(_("The commission has changed. Review the current version before recalculating."),
			frappe.TimestampMismatchError)
	if not old:
		return {"old": None, "new": create_commission_for_disbursement(disbursement)}
	frappe.db.get_value("DSA Commission", old, "name", for_update=True)
	if frappe.db.get_value("DSA Commission Adjustment", {"commission": old, "docstatus": 1}, "name", for_update=True):
		frappe.throw(_("Resolve submitted adjustments before recalculating a commission."))
	com = frappe.get_doc("DSA Commission", old, for_update=True)
	if (com.status != "Accrued" or com.sales_invoice or com.commission_invoice or flt(com.received_amount)
			or flt(com.tds_deducted) or any(flt(s.paid_amount) or s.settlement_reference for s in com.shares)):
		frappe.throw(_("Commission {0} is not an un-invoiced, unpaid accrual and cannot be superseded.").format(old), frappe.ValidationError)
	frappe.db.savepoint("dsa_commission_supersede")
	_reverse_operational(com, reason)
	frappe.db.set_value("DSA Commission", old, {"status": "Superseded", "outstanding_amount": 0})
	for s in com.shares:
		frappe.db.set_value("DSA Commission Share", s.name, {"status": "Superseded", "outstanding_amount": 0})
	new = create_commission_for_disbursement(disbursement, supersedes=old)
	if not new:
		frappe.db.rollback(save_point="dsa_commission_supersede")
		frappe.throw(_("Regeneration failed for disbursement {0}; supersede rolled back.").format(disbursement), frappe.ValidationError)
	frappe.db.set_value("DSA Commission", old, "superseded_by", new)
	frappe.db.set_value("DSA Loan Disbursement", disbursement, "commission", new)
	return {"old": old, "new": new}


def post_adjustment(commission: str, amount: float, reason: str, share_row: str | None = None):
	"""Signed adjustment: positive increases what is owed, negative reduces it (e.g. clawback)."""
	com = frappe.get_doc("DSA Commission", commission, for_update=True)
	amount = finance.money(amount)
	if com.status in INACTIVE or not reason or not amount:
		frappe.throw(_("A reason and a non-zero amount on a live commission are required."), frappe.ValidationError)
	if flt(com.dsa_retained_amount) + (-amount if share_row else amount) < -0.005:
		frappe.throw(_("Adjustment would allocate more than the gross commission."))
	if share_row:
		row = next((s for s in com.shares if s.name == share_row), None)
		if not row:
			frappe.throw(_("Share row not found."), frappe.ValidationError)
		if row.settlement_reference:
			frappe.throw(_("Resolve the open settlement before adjusting this share."))
		if row.amount + amount < row.paid_amount - 0.005:
			frappe.throw(_("Adjustment would reduce the share below the amount already paid."), frappe.ValidationError)
		new_amt = row.amount + amount
		frappe.db.set_value("DSA Commission Share", row.name, {"amount": new_amt, "outstanding_amount": new_amt - row.paid_amount,
							"status": "Paid" if new_amt - row.paid_amount <= 0.005 else ("Partially Paid" if row.paid_amount else "Accrued")})
		_ledger(commission, nowdate(), "Payable", "Adjustment", row.beneficiary_doctype, row.beneficiary,
				debit=-amount if amount < 0 else 0, credit=amount if amount > 0 else 0, share_row=row.name, remarks=reason,
				disbursement=com.disbursement)
		field = {"Franchise Share": "franchise_share_total", "Agent Commission": "agent_share_total",
				 "Employee Commission": "employee_share_total", "DSA Override": "dsa_override_total"}[row.share_type]
		frappe.db.set_value("DSA Commission", commission, {
			field: finance.money(flt(com.get(field)) + amount),
			"dsa_retained_amount": finance.money(flt(com.dsa_retained_amount) - amount)})
	else:
		if com.commission_invoice or com.gst_applicable or com.tds_amount:
			frappe.throw(_("Review the invoice batch and statutory amounts before changing gross commission."))
		new_total = flt(com.invoice_total) + amount
		if new_total < flt(com.received_amount) + flt(com.tds_deducted) - 0.005:
			frappe.throw(_("Adjustment would reduce the receivable below what is already received."), frappe.ValidationError)
		if com.sales_invoice:
			frappe.throw(_("Invoice already raised. Issue a credit note in ERPNext and record the receivable change there."), frappe.ValidationError)
		frappe.db.set_value("DSA Commission", commission, {
			"adjustment_amount": flt(com.adjustment_amount) + amount, "gross_commission": flt(com.gross_commission) + amount,
			"invoice_total": new_total, "outstanding_amount": new_total - flt(com.received_amount) - flt(com.tds_deducted),
			"dsa_retained_amount": flt(com.dsa_retained_amount) + amount})
		_ledger(commission, nowdate(), "Receivable", "Adjustment", "DSA Lender", com.lender, debit=amount if amount > 0 else 0,
				credit=-amount if amount < 0 else 0, remarks=reason, disbursement=com.disbursement)


def retry_missing_commissions():
	"""Scheduler: create commissions for confirmed disbursements that have none. Bounded retries, failures visible in
	DSA Automation Log; resolved automatically on success."""
	from dsa_loan_management import automation
	rows = frappe.db.sql("""select d.name from `tabDSA Loan Disbursement` d
		where d.docstatus = 1 and not exists (
			select 1 from `tabDSA Commission` c
			where c.disbursement = d.name and c.status not in ('Cancelled','Superseded')
		) limit 200""")
	for (name,) in rows:
		key = f"commission::{name}"
		if not automation.may_retry(key):
			continue
		try:
			if create_commission_for_disbursement(name):
				automation.resolve(key)
			frappe.db.commit()
		except Exception as e:
			frappe.db.rollback()
			automation.record_failure(key, "commission", "DSA Loan Disbursement", name, f"{type(e).__name__}")
			frappe.log_error(title=f"DSA commission retry failed {name}")
