"""Accounting audit for DSA-linked ERPNext vouchers (read-only).

ERPNext remains the source of truth; this proves the DSA operational records and the ERPNext ledger agree. Scope: only vouchers linked to DSA
documents the caller is permitted to read (permission-aware get_list first, then voucher lookups restricted to those names).

    bench --site <site> execute dsa_loan_management.accounting_audit.run   (as a business user: use the Accounts console)
"""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt

from dsa_loan_management import accounting, permissions

TOL = 0.01
LIMIT = 5000
AUDIT_ROLES = ("Accounts Executive", "Accounts Manager", "DSA Admin", "DSA Owner")


def _names(doctype, filters=None):
	return frappe.get_list(doctype, filters=filters or {}, pluck="name", limit_page_length=LIMIT)


def _linked_vouchers(doctype, links, fields):
	# Empty IN lists can match unset links in Frappe. Omit those branches entirely.
	conditions = [[field, "in", names] for field, names in links.items() if names]
	if not conditions:
		return []
	return frappe.get_all(doctype, filters=[["docstatus", "<", 2]], or_filters=conditions,
						  fields=["name", "docstatus", *links, *fields], limit_page_length=LIMIT)


def _gl_balance(vouchers):
	if not vouchers:
		return {}
	rows = frappe.db.sql("""select voucher_no, round(sum(debit),2) d, round(sum(credit),2) c, count(*) n from `tabGL Entry`
		where voucher_no in %(v)s and is_cancelled = 0 group by voucher_no""", {"v": list(vouchers)}, as_dict=True)
	return {r.voucher_no: r for r in rows}


def run(company: str | None = None) -> dict:
	issues: list[dict] = []
	scanned: dict[str, int] = {}

	def issue(check, doctype, name, detail):
		issues.append({"check": check, "doctype": doctype, "name": name, "detail": detail})

	company_filter = {"company": company} if company else {}
	batches = _names("DSA Commission Invoice", {**company_filter, "status": ("!=", "Cancelled")})
	statements = _names("DSA Lender Payout Statement", {**company_filter, "docstatus": 1})
	f_settle = _names("DSA Franchise Settlement", {**company_filter, "status": ("!=", "Cancelled")})
	c_settle = _names("DSA Commission Settlement", {**company_filter, "docstatus": 1})
	scanned.update(batches=len(batches), statements=len(statements), franchise_settlements=len(f_settle), commission_settlements=len(c_settle))

	# --- Sales Invoices <-> commission invoice batches --------------------------------------------------------------------
	sis = frappe.get_all("Sales Invoice", filters={"dsa_commission_invoice": ("in", batches)}, fields=["name", "docstatus", "dsa_commission_invoice", "is_return",
						 "grand_total", "rounded_total", "total_taxes_and_charges", "outstanding_amount", "company"], limit_page_length=LIMIT) if batches else []
	scanned["sales_invoices"] = len(sis)
	per_batch = {}
	for si in sis:
		if company and si.company != company:
			continue
		if not si.is_return and si.docstatus < 2:
			per_batch.setdefault(si.dsa_commission_invoice, []).append(si)
	for b, rows in per_batch.items():
		if len(rows) > 1:
			issue("duplicate invoice", "DSA Commission Invoice", b, f"{len(rows)} live Sales Invoices: {', '.join(r.name for r in rows)}")
		bd = frappe.db.get_value("DSA Commission Invoice", b, ["status", "invoice_total", "total_gst", "sales_invoice"], as_dict=True)
		si = rows[0]
		if bd.sales_invoice != si.name:
			issue("traceability", "DSA Commission Invoice", b, f"batch points to {bd.sales_invoice}, ERPNext has {si.name}")
		if si.docstatus == 1 and bd.status != "Invoiced":
			issue("status", "DSA Commission Invoice", b, f"Sales Invoice {si.name} is submitted but the batch is {bd.status}")
		if si.docstatus == 1 and accounting.invoice_due(si) != accounting.currency(bd.invoice_total):
			issue("amount", "DSA Commission Invoice", b, f"batch total {bd.invoice_total} vs Sales Invoice {accounting.invoice_due(si)}")
		if si.docstatus == 1 and accounting.currency(si.total_taxes_and_charges) != accounting.currency(bd.total_gst):
			issue("tax", "DSA Commission Invoice", b, f"batch GST {bd.total_gst} vs invoice tax {si.total_taxes_and_charges}")
	for r in frappe.get_all("DSA Commission Invoice", filters={"name": ("in", batches), "status": "Invoiced"}, fields=["name", "sales_invoice"]) if batches else []:
		if not r.sales_invoice or frappe.db.get_value("Sales Invoice", r.sales_invoice, "docstatus") != 1:
			issue("traceability", "DSA Commission Invoice", r.name, "batch is Invoiced but has no submitted Sales Invoice")
	# commission outstanding vs invoice outstanding (per batch)
	for b, rows in per_batch.items():
		si = rows[0]
		if si.docstatus != 1:
			continue
		dsa_out = frappe.db.sql("""select coalesce(sum(c.outstanding_amount),0) from `tabDSA Commission` c join `tabDSA Commission Invoice Item` i on i.commission = c.name
			where i.parent = %s and c.status not in ('Cancelled','Superseded')""", b)[0][0]
		credit = flt(frappe.db.sql("select coalesce(sum(grand_total),0) from `tabSales Invoice` where is_return=1 and docstatus=1 and dsa_commission_invoice=%s", b)[0][0])
		if accounting.currency(dsa_out) != accounting.currency(si.outstanding_amount) and not credit:
			issue("outstanding", "DSA Commission Invoice", b, f"DSA outstanding {dsa_out} vs ERPNext invoice outstanding {si.outstanding_amount}")

	# --- Payment Entries -----------------------------------------------------------------------------------------------------
	payout_links = {"dsa_franchise_settlement": f_settle, "dsa_settlement": c_settle}
	pes = _linked_vouchers("Payment Entry", {"dsa_statement": statements, **payout_links}, ["paid_amount", "company"])
	scanned["payment_entries"] = len(pes)
	seen = {}
	for pe in pes:
		ref = pe.dsa_statement or pe.dsa_franchise_settlement or pe.dsa_settlement
		invoices = tuple(sorted(frappe.get_all("Payment Entry Reference", filters={"parent": pe.name}, pluck="reference_name")))
		key = (ref, invoices, round(flt(pe.paid_amount), 2))
		if pe.docstatus == 1 and key in seen and pe.dsa_statement:
			issue("duplicate payment", "Payment Entry", pe.name, f"same statement, invoices and amount as {seen[key]}")
		seen[key] = pe.name
		if pe.dsa_statement and frappe.db.get_value("DSA Lender Payout Statement", pe.dsa_statement, "docstatus") != 1:
			issue("status", "Payment Entry", pe.name, f"statement {pe.dsa_statement} is not submitted but the Payment Entry is live")

	# --- Purchase Invoices / Journal Entries ----------------------------------------------------------------------------------
	pis = _linked_vouchers("Purchase Invoice", payout_links, ["company"])
	scanned["purchase_invoices"] = len(pis)
	by_fs = {}
	for pi in pis:
		if pi.dsa_franchise_settlement:
			by_fs.setdefault(pi.dsa_franchise_settlement, []).append(pi.name)
	for fs, names in by_fs.items():
		if len(names) > 1:
			issue("duplicate invoice", "DSA Franchise Settlement", fs, f"{len(names)} live Purchase Invoices: {', '.join(names)}")
	for fs in frappe.get_all("DSA Franchise Settlement", filters={"name": ("in", f_settle), "status": ("in", ["Invoiced", "Partially Paid", "Paid"])}, fields=["name", "purchase_invoice", "outstanding_amount", "net_payable", "company"]) if f_settle else []:
		inv = frappe.db.get_value("Purchase Invoice", fs.purchase_invoice, ["docstatus", "outstanding_amount", "rounded_total", "grand_total", "company", "dsa_franchise_settlement"], as_dict=True) if fs.purchase_invoice else None
		if not inv or inv.docstatus != 1:
			issue("traceability", "DSA Franchise Settlement", fs.name, "no submitted Purchase Invoice behind an invoiced settlement")
		elif inv.company != fs.company or inv.dsa_franchise_settlement != fs.name:
			issue("traceability", "DSA Franchise Settlement", fs.name, "Purchase Invoice company or settlement link differs")
		elif accounting.invoice_due(inv) != accounting.currency(fs.net_payable):
			issue("amount", "DSA Franchise Settlement", fs.name, f"settlement payable {fs.net_payable} vs posted {accounting.invoice_due(inv)}")
		elif abs(flt(inv.outstanding_amount) - flt(fs.outstanding_amount)) > TOL:
			issue("outstanding", "DSA Franchise Settlement", fs.name, f"settlement outstanding {fs.outstanding_amount} vs ERPNext {inv.outstanding_amount}")
	jes = frappe.get_all("Journal Entry", filters={"dsa_settlement": ("in", c_settle), "docstatus": ("<", 2)}, pluck="name", limit_page_length=LIMIT) if c_settle else []
	scanned["journal_entries"] = len(jes)

	# --- General Ledger balance for every live voucher ---------------------------------------------------------------------------
	vouchers = [r.name for r in sis if r.docstatus == 1] + [p.name for p in pes if p.docstatus == 1] + [p.name for p in pis if p.docstatus == 1] + jes
	gl = _gl_balance(vouchers)
	scanned["gl_vouchers"] = len(gl)
	for v in vouchers:
		row = gl.get(v)
		if not row:
			issue("general ledger", "Voucher", v, "submitted voucher has no General Ledger entries")
		elif abs(flt(row.d) - flt(row.c)) > TOL:
			issue("general ledger", "Voucher", v, f"debit {row.d} != credit {row.c}")

	# --- Commission sharing reconciles with the commission (gross = retained + shares) ---------------------------------------------
	coms = frappe.get_list("DSA Commission", filters={**company_filter, "status": ("not in", ["Cancelled", "Superseded"])}, fields=["name", "gross_commission", "dsa_retained_amount"], limit_page_length=LIMIT)
	scanned["commissions"] = len(coms)
	shares = {}
	if coms:
		for r in frappe.db.sql("select parent, coalesce(sum(amount),0) s from `tabDSA Commission Share` where parent in %(p)s and status not in ('Cancelled','Superseded') group by parent",
							   {"p": [c.name for c in coms]}, as_dict=True):
			shares[r.parent] = flt(r.s)
	for c in coms:
		if abs(flt(c.gross_commission) - (flt(c.dsa_retained_amount) + shares.get(c.name, 0))) > TOL:
			issue("commission sharing", "DSA Commission", c.name, f"gross {c.gross_commission} != retained {c.dsa_retained_amount} + shares {shares.get(c.name, 0)}")
	return {"scanned": scanned, "issue_count": len(issues), "issues": issues[:500], "truncated": len(issues) > 500}


def mapping_status(company: str | None = None) -> list[dict]:
	"""Per company: which required mappings are configured / valid, plus non-binding candidates (nothing is chosen for you)."""
	settings = frappe.get_cached_doc("DSA Settings")
	out = []
	for row in settings.accounting:
		if company and row.company != company:
			continue
		res = {"company": row.company, "mapped": {}, "missing": [], "errors": [], "candidates": {}}
		for fn, (root, types, strict) in accounting.ACCOUNT_RULES.items():
			val = row.get(fn)
			if val:
				res["mapped"][fn] = val
			else:
				res["missing"].append(fn)
				f = {"company": row.company, "is_group": 0, "disabled": 0}
				if root:
					f["root_type"] = root
				if types:
					f["account_type"] = ("in", list(types))
				res["candidates"][fn] = frappe.get_all("Account", filters=f, pluck="name", limit_page_length=8)
		try:
			accounting.validate_company_config(row)
		except frappe.ValidationError as e:
			res["errors"].append(str(e))
		res["gst_template"] = row.sales_taxes_template
		out.append(res)
	if not out:
		out.append({"company": company, "errors": [_("No Company Accounting Configuration rows in DSA Settings.")], "mapped": {}, "missing": [], "candidates": {}})
	return out


@frappe.whitelist()
def accounting_audit(company=None):
	permissions.assert_role(*AUDIT_ROLES)
	return run(company)


@frappe.whitelist()
def accounting_mapping_status(company=None):
	permissions.assert_role(*AUDIT_ROLES)
	return mapping_status(company)
