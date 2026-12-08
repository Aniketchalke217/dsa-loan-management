import frappe
from frappe import _

from dsa_loan_management import attribution, customers


def stamp_lead_or_deal(doc, method=None):
	if doc.is_new():
		if doc.doctype == "CRM Deal" and doc.get("lead") and frappe.db.exists("CRM Lead", doc.lead):
			lead = frappe.get_doc("CRM Lead", doc.lead)
			attribution.copy_origin(lead, doc)
			for fn in ("dsa_business_owner", "dsa_operating_entity", "dsa_assigned_unit", "dsa_assigned_employee"):
				doc.set(fn, doc.get(fn) or lead.get(fn))
		attribution.stamp_origin(doc)


def validate_lead(doc, method=None):
	attribution.assert_origin_unchanged(doc)
	_check_duplicate(doc)


def validate_deal(doc, method=None):
	attribution.assert_origin_unchanged(doc)


def _check_duplicate(doc):
	if not doc.is_new() or not (doc.get("mobile_no") or doc.get("email")):
		return
	dups = customers.find_duplicates(doc.get("mobile_no"), None, doc.get("email"))
	if not dups:
		return
	owner = doc.get("dsa_operating_entity")
	if any(d["relationship_owner"] not in (owner, None, "") for d in dups) and \
			frappe.db.get_single_value("DSA Settings", "block_cross_org_duplicates"):
		frappe.throw(_("A customer with these details already exists in another organization."), customers.DuplicateCustomerError)
	frappe.msgprint(_("Existing customer {0} matches this lead; link it to avoid duplicates.").format(dups[0]["customer"]),
					indicator="orange", alert=True)


# ---- ERPNext voucher integrity ------------------------------------------------------------------------
GUARDED_FIELDS = {
	"Sales Invoice": ("dsa_commission_invoice",),
	"Purchase Invoice": ("dsa_franchise_settlement", "dsa_settlement", "dsa_commission_share"),
	"Payment Entry": ("dsa_statement", "dsa_franchise_settlement", "dsa_settlement"),
	"Journal Entry": ("dsa_settlement",),
}


def guard_dsa_voucher_cancel(doc, method=None):
	"""A voucher created for a DSA document may only be cancelled through that DSA document, which also reverses the
	operational records (so DSA and ERPNext can never silently diverge)."""
	if doc.get("is_return") or frappe.flags.get("dsa_cancelling"):
		return
	if any(doc.get(f) for f in GUARDED_FIELDS.get(doc.doctype, ())):
		frappe.throw(_("This {0} belongs to a DSA commission document. Cancel it from that document (batch / statement / settlement).")
					 .format(doc.doctype), frappe.ValidationError)


def sales_invoice_on_submit(doc, method=None):
	if doc.get("dsa_commission_invoice") and not doc.get("is_return"):
		from dsa_loan_management.dsa.doctype.dsa_commission_invoice.dsa_commission_invoice import mark_invoiced
		frappe.db.set_value("DSA Commission Invoice", doc.dsa_commission_invoice, "sales_invoice", doc.name)
		mark_invoiced(doc.dsa_commission_invoice)


def sales_invoice_on_trash(doc, method=None):
	"""Deleting the draft invoice returns the batch to Approved so a new invoice can be generated."""
	if doc.get("dsa_commission_invoice") and doc.docstatus == 0 and not doc.get("is_return"):
		if frappe.db.get_value("DSA Commission Invoice", doc.dsa_commission_invoice, "sales_invoice") == doc.name:
			frappe.db.set_value("DSA Commission Invoice", doc.dsa_commission_invoice, {"sales_invoice": None, "status": "Approved"})
			for c in frappe.get_all("DSA Commission", filters={"sales_invoice": doc.name}, pluck="name"):
				frappe.db.set_value("DSA Commission", c, "sales_invoice", None)
