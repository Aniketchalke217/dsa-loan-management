"""DSA26 operational reconciliation. No invoice, payment or GL writes. Run inside one transaction."""
import frappe
from frappe.utils import nowdate

from dsa_loan_management import accounting, commission

# The signed difference is the ERPNext posted amount less the contractual total.
EXPECTED = {"SINV": {31: -0.50, 32: 0.50}, "PINV": {20: 0.40, 32: 0.20, 37: -0.40, 38: -0.20}}


def reconcile(*, apply=False):
	if apply and (frappe.local.site != "dsa-qa.localhost" or frappe.conf.db_name != "qa"):
		frappe.throw("Execution is restricted to the isolated rehearsal database.", frappe.PermissionError)
	results = []
	for kind, amounts in EXPECTED.items():
		for number, delta in amounts.items():
			sales = kind == "SINV"
			name = f"ACC-{kind}-2026-{number:05d}"
			inv = frappe.get_doc("Sales Invoice" if sales else "Purchase Invoice", name, for_update=True)
			due = accounting.invoice_due(inv)
			if inv.docstatus != 1 or inv.is_return or accounting.currency(due - inv.grand_total) != delta:
				frappe.throw(f"Changed invoice {name}. Review again.")
			parent = frappe.get_doc("DSA Commission Invoice" if sales else "DSA Franchise Settlement",
				inv.dsa_commission_invoice if sales else inv.dsa_franchise_settlement, for_update=True)
			parent.check_permission("write")
			field = "invoice_total" if sales else "net_payable"
			if (parent.docstatus or parent.company != inv.company
					or (parent.sales_invoice if sales else parent.purchase_invoice) != name):
				frappe.throw(f"Unexpected DSA link for {name}")
			current = accounting.currency(parent.get(field))
			results.append(dict(invoice=name, document=parent.name, before=current, posted=due,
								difference=accounting.currency(due-current), outstanding=inv.outstanding_amount))
			if current == due:
				continue
			if current != accounting.currency(inv.grand_total):
				frappe.throw(f"Unexpected operational total for {name}")
			note = f"ERPNext rounding on {name}. Operational total {current} to {due}. Payments unchanged."
			if sales:
				if len(parent.items) != 1:
					frappe.throw("Expected a single commission line.")
				com = frappe.get_doc("DSA Commission", parent.items[0].commission, for_update=True)
				open_amount = accounting.currency(due - com.received_amount - com.tds_deducted)
				if (com.docstatus or com.sales_invoice != name or com.company != inv.company or com.status in commission.INACTIVE
						or com.invoice_total != current or open_amount != inv.outstanding_amount):
					frappe.throw(f"Review the receipts for {name}")
				if apply:
					commission._ledger(com.name, nowdate(), "Receivable", "Adjustment", "DSA Lender", com.lender,
						debit=max(delta, 0), credit=max(-delta, 0), ref=(inv.doctype, name),
						disbursement=com.disbursement, remarks=note)
					com.db_set(dict(invoice_total=due, outstanding_amount=open_amount,
									status="Partially Received" if open_amount else "Received"))
					com.add_comment("Info", note)
			elif accounting.currency(due-parent.paid_amount) != inv.outstanding_amount or parent.outstanding_amount != inv.outstanding_amount:
				frappe.throw(f"Review the payments for {name}")
			if apply:
				parent.db_set(field, due)
				parent.add_comment("Info", note)
	return results
