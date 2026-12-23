"""GST for verified agent and franchise supplier bills. ERPNext calculates withholding separately."""
import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from .accounting import apply_gst_template, company_config, currency
from .utils.gst import components


def breakdown(doc, cfg):
	if doc.get("party_doctype") == "Employee":
		frappe.throw(_("Supplier GST cannot be applied to employee payouts."))
	if not (doc.supplier_bill_no or "").strip() or not doc.supplier_bill_date or getdate(doc.supplier_bill_date) > getdate(doc.get("posting_date") or nowdate()):
		frappe.throw(_("Enter the supplier invoice number and a bill date no later than posting."))
	local = doc.supplier_state_code == doc.supply_state_code
	name = doc.purchase_gst_template or (cfg.purchase_intrastate_gst if local else cfg.purchase_interstate_gst)
	if not name:
		frappe.throw(_("Configure the company's purchase GST template."))
	template = frappe.get_doc("Purchase Taxes and Charges Template", name)
	if template.disabled or template.company != doc.company:
		frappe.throw(_("Select an enabled purchase GST template for this company."))
	for row in template.taxes:
		if (row.add_deduct_tax != "Add" or row.category != "Total" or row.included_in_print_rate
				or row.charge_type != "On Net Total" or flt(row.rate) <= 0 or not frappe.db.exists("Account", {
					"name": row.account_head, "company": doc.company, "root_type": "Asset",
					"account_type": "Tax", "is_group": 0, "disabled": 0})):
			frappe.throw(_("Use exclusive percentage rows on net total with input tax asset ledgers."))
	profile = frappe._dict(supplier_state=doc.supplier_state_code, place_of_supply=doc.supply_state_code,
		treatment="Forward Charge", sales_template=name)
	base = doc.total_amount if doc.doctype == "DSA Commission Settlement" else doc.net_before_tds
	try:
		amounts = components(profile, template.taxes, base)
	except ValueError as exc:
		frappe.throw(str(exc))
	if currency(doc.supplier_gst) <= 0 or currency(sum(amounts.values())) != currency(doc.supplier_gst):
		frappe.throw(_("Supplier GST differs from the calculated amount {0}. Review the taxable value and template.").format(currency(sum(amounts.values()))))
	return name, amounts, [(t.account_head, flt(t.rate), v) for t, v in zip(template.taxes, amounts.values(), strict=True)]


def preview(doc):
	amounts = {}
	if doc.get("apply_input_gst"):
		_, amounts, _ = breakdown(doc, company_config(doc.company))
		if doc.doctype == "DSA Franchise Settlement" and doc.status in ("Draft", "Pending Approval"):
			doc.net_payable = doc.outstanding_amount = currency(doc.net_before_tds + sum(amounts.values()))
	for code in ("cgst", "sgst", "igst"):
		doc.set("input_" + code, amounts.get(code + "_amount", 0))


def prepare_invoice(pi, doc, cfg):
	from .dsa.doctype.dsa_gst_registration.dsa_gst_registration import checked

	name, amounts, expected = breakdown(doc, cfg)
	checked(doc.company_registration, "Company", doc.company, doc.supplier_bill_date)
	supplier = checked(doc.party_registration, "Supplier", pi.supplier, doc.supplier_bill_date, doc.supplier_state_code)
	pi.tax_id = supplier.gstin
	if any(currency(doc.get("input_" + k.split("_")[0])) != currency(v) for k, v in amounts.items()):
		frappe.throw(_("GST split changed after settlement review. Review the supplier bill again."))
	pi.bill_no = doc.supplier_bill_no.strip()
	pi.bill_date = doc.supplier_bill_date
	if doc.get("posting_date"):
		pi.posting_date = doc.posting_date
	apply_gst_template(pi, name)
	return expected


def verify_invoice(pi, expected):
	actual = [(t.account_head, flt(t.rate), currency(t.tax_amount_after_discount_amount))
		for t in pi.taxes if not (t.is_tax_withholding_account and t.add_deduct_tax == "Deduct")]
	if actual != expected:
		frappe.throw(_("ERPNext input tax rows differ from the verified supplier GST."))
