import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime


def valid_gstin(value):
	"""Format and base-36 check digit for a regular PAN-based registration."""
	if not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value or ""):
		return False
	total = 0
	for i, char in enumerate(value[:-1]):
		product = int(char, 36) * (1 + i % 2)
		total += product // 36 + product % 36
	return (total + int(value[-1], 36)) % 36 == 0


class DSAGSTRegistration(Document):
	def validate(self):
		self.gstin = (self.gstin or "").strip().upper()
		if self.gstin and not valid_gstin(self.gstin):
			frappe.throw(_("Check the GSTIN format and check digit."))
		if self.gstin:
			if self.state_code and self.state_code != self.gstin[:2]:
				frappe.throw(_("State code differs from the GSTIN."))
			self.state_code = self.gstin[:2]
		if self.status == "Pending":
			self.reviewed_by = self.reviewed_on = None
			return
		if (self.status == "Registered") != bool(self.gstin):
			frappe.throw(_("Registered parties need a GSTIN. Leave it blank for unregistered parties."))
		if not all((self.get(k) or "").strip() for k in ("legal_name", "billing_address", "evidence")) or not self.valid_from:
			frappe.throw(_("Add legal name, address, effective date and review evidence."))
		if not re.fullmatch(r"[0-9]{2}", self.state_code or "") or self.state_code == "00":
			frappe.throw(_("Enter a two-digit GST state code."))
		if self.valid_to and getdate(self.valid_to) < getdate(self.valid_from):
			frappe.throw(_("Effective through date precedes the start date."))
		self.reviewed_by, self.reviewed_on = frappe.session.user, now_datetime()


def checked(name, kind, party, on, state=None, registered=True):
	if not name:
		frappe.throw(_("Select a reviewed GST registration for {0}.").format(party))
	r = frappe.get_doc("DSA GST Registration", name)
	if (r.party_type != kind or r.party != party or not r.reviewed_by or r.status == "Pending"
			or (registered and r.status != "Registered") or (state and r.state_code != state)
			or getdate(on) < getdate(r.valid_from) or (r.valid_to and getdate(on) > getdate(r.valid_to))):
		frappe.throw(_("Check the party, status, state and effective dates of GST registration {0}.").format(name))
	return r


def provision():
	"""Populate the review queue without assigning registration status or changing masters."""
	frappe.only_for("System Manager")
	parties = {"Company": {r.company for r in frappe.get_doc("DSA Settings").accounting},
		"Customer": set(frappe.get_all("DSA Lender", pluck="customer")),
		"Supplier": set(frappe.get_all("DSA Agent", pluck="supplier") + frappe.get_all("DSA Entity", pluck="supplier"))}
	for side, kind, field in (("Sales", "Customer", "customer"), ("Purchase", "Supplier", "supplier")):
		links = ["dsa_commission_invoice"] if side == "Sales" else ["dsa_settlement", "dsa_franchise_settlement"]
		for row in frappe.get_all(side + " Invoice", filters={"docstatus": 1}, fields=["company", field, *links]):
			if any(row.get(k) for k in links):
				parties["Company"].add(row.company)
				parties[kind].add(row.get(field))
	counts = {}
	for kind, names in parties.items():
		counts[kind] = 0
		for party in sorted(filter(None, names)):
			if not frappe.db.exists("DSA GST Registration", {"party_type": kind, "party": party}):
				frappe.get_doc(dict(doctype="DSA GST Registration", party_type=kind, party=party, status="Pending")).insert()
				counts[kind] += 1
	return counts


def sales_pair(profile, on):
	customer = frappe.db.get_value("DSA Lender", profile.lender, "customer")
	company = checked(profile.company_registration, "Company", profile.company, on, profile.supplier_state,
		registered=profile.treatment == "Forward Charge")
	lender = checked(profile.party_registration, "Customer", customer, on,
		registered=profile.treatment == "Reverse Charge")
	return company, lender
