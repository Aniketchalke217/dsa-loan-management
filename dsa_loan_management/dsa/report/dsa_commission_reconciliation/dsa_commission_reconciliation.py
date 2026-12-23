"""Operational sub-ledger vs ERPNext. The DSA Commission Ledger never posts GL; this report proves it agrees with
ERPNext invoice outstanding so that nothing is double counted or missed."""
import frappe
from frappe import _
from frappe.utils import flt
from dsa_loan_management.accounting import currency

LIMIT = 5000


def execute(filters=None):
	f = frappe._dict(filters or {})
	coms = frappe.get_list("DSA Commission", filters={"status": ("not in", ["Cancelled", "Superseded"])}, fields=["name", "lender", "company", "sales_invoice", "invoice_total",
						   "received_amount", "tds_deducted", "outstanding_amount"], limit_page_length=LIMIT + 1)
	msg = _("Showing the first {0} commissions only.").format(LIMIT) if len(coms) > LIMIT else None
	coms = coms[:LIMIT]
	names = [c.name for c in coms] or [""]
	led = {r.commission: r for r in frappe.db.sql("""select commission, coalesce(sum(debit),0) debit, coalesce(sum(credit),0) credit from `tabDSA Commission Ledger`
		where ledger_type='Receivable' and commission in %(n)s group by commission""", {"n": names}, as_dict=True)}
	invs = [c.sales_invoice for c in coms if c.sales_invoice] or [""]
	si = {r.name: r for r in frappe.db.sql("select name, docstatus, outstanding_amount from `tabSales Invoice` where name in %(n)s", {"n": invs}, as_dict=True)}
	# Compare each ERP invoice once, against all visible lines. Never extrapolate a partial batch.
	balances = {}
	for c in coms:
		if c.sales_invoice:
			balances.setdefault(c.sales_invoice, []).append(flt(c.outstanding_amount))
	counts = dict(frappe.db.sql("""select sales_invoice, count(*) from `tabDSA Commission`
		where sales_invoice in %(n)s and status not in ('Superseded','Cancelled') group by sales_invoice""", {"n": invs}))
	out = []
	for c in coms:
		l = led.get(c.name)
		ledger_out = flt(l.debit - l.credit) if l else 0.0
		erp = si.get(c.sales_invoice)
		lines = balances.pop(c.sales_invoice, [])
		complete = lines and len(lines) == counts.get(c.sales_invoice)
		erp_out = flt(erp.outstanding_amount) if complete and erp and erp.docstatus == 1 else None
		diff_ledger = currency(flt(c.outstanding_amount) - ledger_out)
		diff_erp = None if erp_out is None else currency(sum(lines) - erp_out)
		if f.only_differences and not diff_ledger and not diff_erp:
			continue
		out.append({"commission": c.name, "lender": c.lender, "sales_invoice": c.sales_invoice, "dsa_outstanding": c.outstanding_amount, "ledger_outstanding": ledger_out,
					"erpnext_outstanding": erp_out, "diff_vs_ledger": diff_ledger, "diff_vs_erpnext": diff_erp})
	cols = [("commission", "Commission", "Link/DSA Commission", 150), ("lender", "Lender", "Link/DSA Lender", 130), ("sales_invoice", "Sales Invoice", "Link/Sales Invoice", 140),
			("dsa_outstanding", "DSA Outstanding", "Currency", 130), ("ledger_outstanding", "Ledger Outstanding", "Currency", 130), ("erpnext_outstanding", "ERPNext Outstanding", "Currency", 130),
			("diff_vs_ledger", "Diff vs Ledger", "Currency", 110), ("diff_vs_erpnext", "Invoice Diff vs ERPNext", "Currency", 110)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": (c.split("/") + [None])[1], "width": d} for a, b, c, d in cols], out, msg
