"""Operational sub-ledger vs ERPNext. The DSA Commission Ledger never posts GL; this report proves it agrees with
ERPNext invoice outstanding so that nothing is double counted or missed."""
import frappe
from frappe import _
from frappe.utils import flt

LIMIT = 5000


def execute(filters=None):
	f = frappe._dict(filters or {})
	coms = frappe.get_list("DSA Commission", filters={"status": ("!=", "Cancelled")}, fields=["name", "lender", "company", "sales_invoice", "invoice_total",
						   "received_amount", "tds_deducted", "outstanding_amount"], limit_page_length=LIMIT + 1)
	msg = _("Showing the first {0} commissions only.").format(LIMIT) if len(coms) > LIMIT else None
	coms = coms[:LIMIT]
	names = [c.name for c in coms] or [""]
	led = {r.commission: r for r in frappe.db.sql("""select commission, coalesce(sum(debit),0) debit, coalesce(sum(credit),0) credit from `tabDSA Commission Ledger`
		where ledger_type='Receivable' and commission in %(n)s group by commission""", {"n": names}, as_dict=True)}
	invs = [c.sales_invoice for c in coms if c.sales_invoice] or [""]
	si = {r.name: r for r in frappe.db.sql("select name, docstatus, outstanding_amount from `tabSales Invoice` where name in %(n)s", {"n": invs}, as_dict=True)}
	out = []
	for c in coms:
		l = led.get(c.name)
		ledger_out = flt(l.debit - l.credit) if l else 0.0
		erp = si.get(c.sales_invoice)
		erp_out = flt(erp.outstanding_amount) if erp and erp.docstatus == 1 else None
		diff_ledger = round(flt(c.outstanding_amount) - ledger_out, 2)
		diff_erp = None if erp_out is None else round(flt(c.outstanding_amount) - erp_out, 2)
		if f.only_differences and not diff_ledger and not diff_erp:
			continue
		out.append({"commission": c.name, "lender": c.lender, "sales_invoice": c.sales_invoice, "dsa_outstanding": c.outstanding_amount, "ledger_outstanding": ledger_out,
					"erpnext_outstanding": erp_out, "diff_vs_ledger": diff_ledger, "diff_vs_erpnext": diff_erp})
	cols = [("commission", "Commission", "Link/DSA Commission", 150), ("lender", "Lender", "Link/DSA Lender", 130), ("sales_invoice", "Sales Invoice", "Link/Sales Invoice", 140),
			("dsa_outstanding", "DSA Outstanding", "Currency", 130), ("ledger_outstanding", "Ledger Outstanding", "Currency", 130), ("erpnext_outstanding", "ERPNext Outstanding", "Currency", 130),
			("diff_vs_ledger", "Diff vs Ledger", "Currency", 110), ("diff_vs_erpnext", "Diff vs ERPNext", "Currency", 110)]
	return [{"fieldname": a, "label": _(b), "fieldtype": c.split("/")[0], "options": (c.split("/") + [None])[1], "width": d} for a, b, c, d in cols], out, msg
