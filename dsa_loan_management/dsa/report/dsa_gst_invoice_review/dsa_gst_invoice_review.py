"""Read-only review of submitted DSA invoices. Registration alone never establishes taxability."""
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import getdate


def registration(rows, on):
	active = [r for r in rows if r.reviewed_by and r.status in ("Registered", "Unregistered")
		and r.valid_from and getdate(r.valid_from) <= on and (not r.valid_to or on <= getdate(r.valid_to))]
	if len(active) == 1:
		return active[0].name, active[0].status
	if active:
		return None, "Multiple registrations"
	if not rows:
		return None, "Missing or restricted"
	ref = rows[0].name if len(rows) == 1 else None
	if all(r.status == "Pending" for r in rows):
		return ref, "Pending evidence"
	if all(r.valid_to and getdate(r.valid_to) < on for r in rows):
		return ref, "Expired before invoice"
	return ref, "Check effective dates"


def execute(filters=None):
	frappe.has_permission("DSA GST Registration", "read", throw=True)
	f = frappe._dict(filters or {})
	where = {"docstatus": 1, "is_return": 0}
	for key in ("company", "status"):
		if f.get(key):
			where[key] = f[key]
	if f.from_date and f.to_date:
		if getdate(f.from_date) > getdate(f.to_date):
			frappe.throw(_("Check the posting date range."))
		where["posting_date"] = ("between", [f.from_date, f.to_date])
	elif f.from_date:
		where["posting_date"] = (">=", f.from_date)
	elif f.to_date:
		where["posting_date"] = ("<=", f.to_date)
	regs = defaultdict(list)
	for r in frappe.get_list("DSA GST Registration", fields=["name", "party_type", "party", "status",
			"valid_from", "valid_to", "reviewed_by"], limit_page_length=0):
		regs[r.party_type, r.party].append(r)
	rows = []
	for dt, kind, links in (("Sales Invoice", "Customer", ["dsa_commission_invoice"]),
			("Purchase Invoice", "Supplier", ["dsa_settlement", "dsa_franchise_settlement"])):
		if (f.side and f.side != dt) or not frappe.has_permission(dt, "read"):
			continue
		fields = ["name", "company", "posting_date", "status", "currency", "net_total", "total_taxes_and_charges",
			"outstanding_amount", kind.lower(), *links]
		if kind == "Supplier":
			fields.append("bill_date")
		for row in frappe.get_list(dt, fields=fields, filters=where, order_by="posting_date, name", limit_page_length=0):
			if not any(row.get(k) for k in links):
				continue
			row.invoice_type, row.invoice, row.party = dt, row.name, row[kind.lower()]
			row.review_date = row.get("bill_date") or row.posting_date
			for key, party_type, party in (("company", "Company", row.company), ("party", kind, row.party)):
				ref, state = registration(regs[party_type, party], getdate(row.review_date))
				row[key + "_registration"], row[key + "_review"] = ref, _(state)
			if row.total_taxes_and_charges:
				row.action = _("Reconcile existing charges")
			elif kind == "Supplier":
				row.action = _("Verify original supplier bill, GST and place of supply")
			else:
				row.action = _("Verify lender terms, charge type and place of supply")
			for key in [*links, kind.lower(), "bill_date", "name"]:
				row.pop(key, None)
			rows.append(row)
	cols = [
		("invoice_type", "Type", "Data", 135, None), ("invoice", "Invoice", "Dynamic Link", 190, "invoice_type"),
		("status", "Status", "Data", 100, None), ("review_date", "Bill / Posting Date", "Date", 145, None),
		("company", "Company", "Link", 190, "Company"), ("company_review", "Company Review", "Data", 195, None),
		("company_registration", "Company Record", "Link", 155, "DSA GST Registration"),
		("party", "Customer / Supplier", "Data", 190, None), ("party_review", "Party Review", "Data", 195, None),
		("party_registration", "Party Record", "Link", 155, "DSA GST Registration"),
		("action", "Evidence to Check", "Data", 370, None), ("currency", "Currency", "Data", 90, None),
		("net_total", "Net Amount", "Currency", 130, "currency"),
		("total_taxes_and_charges", "Existing Charges", "Currency", 145, "currency"),
		("outstanding_amount", "Outstanding", "Currency", 130, "currency")]
	return [dict(fieldname=k, label=_(l), fieldtype=t, width=w, options=o) for k, l, t, w, o in cols], rows
