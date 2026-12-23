"""Posted movement on the company's DSA GST ledgers, including reversals."""
import frappe
from frappe import _
from frappe.utils import flt, getdate


def execute(filters=None):
	f = frappe._dict(filters or {})
	if not f.company or not f.from_date or not f.to_date or getdate(f.from_date) > getdate(f.to_date):
		frappe.throw(_("Choose a company and valid posting date range."))
	frappe.has_permission("Company", "read", doc=f.company, throw=True)
	accounts = frappe.get_list("Account", filters={"company": f.company, "is_group": 0, "account_type": "Tax",
		"account_name": ("in", [f"DSA {side} {code}" for side in ("Input", "Output") for code in ("CGST", "SGST", "IGST")])},
		fields=["name", "root_type"], limit_page_length=0)
	roots = {a.name: a.root_type for a in accounts}
	entries = frappe.get_list("GL Entry", filters={"company": f.company, "is_cancelled": 0,
		"posting_date": ("between", [f.from_date, f.to_date]), "account": ("in", list(roots))},
		fields=["posting_date", "voucher_type", "voucher_no", "account", "debit", "credit"],
		order_by="posting_date, voucher_no, account", limit_page_length=0) if roots else []
	for entry in entries:
		entry.net = flt(entry.credit) - flt(entry.debit)
		entry.output_tax = entry.net if roots[entry.account] == "Liability" else 0
		entry.input_tax = -entry.net if roots[entry.account] == "Asset" else 0
	return [
		dict(fieldname="posting_date", label=_("Posting Date"), fieldtype="Date", width=115),
		dict(fieldname="voucher_type", label=_("Type"), fieldtype="Data", width=145),
		dict(fieldname="voucher_no", label=_("Voucher"), fieldtype="Dynamic Link", options="voucher_type", width=190),
		dict(fieldname="account", label=_("GST Ledger"), fieldtype="Link", options="Account", width=225),
		*[dict(fieldname=k, label=_(label), fieldtype="Currency", width=140) for k, label in
			[("output_tax", "Output GST"), ("input_tax", "Input GST"), ("net", "Net Movement")]],
	], entries
