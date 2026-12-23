"""DSA enquiry details and qualification audit for CRM leads and deals."""
import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

FIELDS = [
	("loan_product", "Loan Product", "Link", "DSA Loan Product"),
	("requested_amount", "Requested Amount", "Currency", None),
	("tenure_months", "Tenure (Months)", "Int", None),
	("employment_type", "Employment Type", "Select",
	 "\nSalaried\nSelf Employed Professional\nSelf Employed Business\nRetired\nOther"),
	("monthly_income", "Monthly Income", "Currency", None),
	("existing_monthly_emi", "Existing EMI", "Currency", None),
	("property_value", "Property Value", "Currency", None),
	("property_city", "Property City", "Data", None),
	("interest", "Customer Interest", "Select", "\nInterested\nUndecided\nNot Interested"),
	("documents", "Documents Available", "Select", "\nPending\nPartial\nAvailable\nUnavailable"),
	("consent", "Customer Consent", "Check", None),
	("duplicate_check", "Duplicate Review", "Select", "\nPending\nClear\nPossible Duplicate\nResolved"),
	("qualification_remarks", "Review Notes", "Small Text", None),
	("qualified_by", "Qualified By", "Link", "User"),
	("qualified_on", "Qualified On", "Datetime", None),
]
AUDIT = ("dsa_qualified_by", "dsa_qualified_on")
LEVEL = 7


def fields():
	return [
		dict(fieldname="dsa_business_model", label="Business Model", fieldtype="Data", read_only=1,
			 is_virtual=1, options="frappe.db.get_value('DSA Organizational Unit', doc.dsa_assigned_unit, 'business_model') if doc.dsa_assigned_unit else None"),
		dict(fieldname="dsa_qualification", label="Lead Qualification", fieldtype="Section Break"),
		*(dict(fieldname="dsa_" + key, label=label, fieldtype=kind, options=options, no_copy=1,
			   permlevel=LEVEL, read_only=int("dsa_" + key in AUDIT)) for key, label, kind, options in FIELDS),
	]


def validate(doc):
	old = doc.get_doc_before_save()
	for key in AUDIT:
		doc.set(key, old.get(key) if old else None)
	for key, label, kind, _options in FIELDS:
		if kind in ("Currency", "Int") and flt(doc.get("dsa_" + key)) < 0:
			frappe.throw(_("{0} cannot be negative.").format(label))
	if not doc.get("dsa_assigned_unit") or doc.status not in ("Qualified", "Converted"):
		return
	if old and old.status == doc.status and not old.get("dsa_qualified_on"):
		return  # Preserve existing qualified records without inventing an audit trail.
	checks = [
		(doc.get("source"), _("Source")),
		(doc.get("dsa_loan_product"), _("Loan Product")),
		(flt(doc.get("dsa_requested_amount")) > 0, _("Positive requested amount")),
		(doc.get("dsa_interest") == "Interested", _("Customer interest marked Interested")),
		(cint(doc.get("dsa_consent")), _("Recorded customer consent")),
		(doc.get("dsa_duplicate_check") in ("Clear", "Resolved"), _("Duplicate review marked Clear or Resolved")),
		((doc.get("dsa_qualification_remarks") or "").strip(), _("Qualification remarks")),
	]
	missing = [label for ok, label in checks if not ok]
	if missing:
		frappe.throw(_("Complete lead qualification first. Missing checks include {0}.").format(", ".join(missing)))
	if not old or old.status not in ("Qualified", "Converted"):
		doc.dsa_qualified_by = frappe.session.user
		doc.dsa_qualified_on = now_datetime()
