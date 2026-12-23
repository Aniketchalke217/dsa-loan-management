"""Idempotent install / migrate setup. Safe to run on every `bench migrate`; never deletes or overwrites data."""
from __future__ import annotations

import json

import frappe

from dsa_loan_management import qualification, display, engagement
from dsa_loan_management.roles import ROLE_PROFILES, ensure_dsa_roles

ORIGIN = [
	dict(fieldname="dsa_origin_business_owner", label="Origin Business Owner", fieldtype="Link", options="DSA Entity"),
	dict(fieldname="dsa_origin_operating_entity", label="Origin Operating Entity", fieldtype="Link", options="DSA Entity"),
	dict(fieldname="dsa_lead_generating_entity", label="Lead Generating Entity", fieldtype="Link", options="DSA Entity"),
	dict(fieldname="dsa_lead_generating_employee", label="Lead Generating Employee", fieldtype="Link", options="Employee"),
	dict(fieldname="dsa_origin_unit", label="Origin Branch / Unit", fieldtype="Link", options="DSA Organizational Unit"),
	dict(fieldname="dsa_origin_franchise", label="Origin Franchise", fieldtype="Link", options="DSA Organizational Unit"),
	dict(fieldname="dsa_origin_agent", label="Origin Agent", fieldtype="Link", options="DSA Agent"),
]
CURRENT = [
	dict(fieldname="dsa_business_owner", label="Business Owner", fieldtype="Link", options="DSA Entity", search_index=1),
	dict(fieldname="dsa_operating_entity", label="Operating Entity", fieldtype="Link", options="DSA Entity", search_index=1),
	dict(fieldname="dsa_assigned_unit", label="Assigned Unit", fieldtype="Link", options="DSA Organizational Unit", search_index=1),
	dict(fieldname="dsa_assigned_employee", label="Assigned Employee", fieldtype="Link", options="Employee", search_index=1),
]


def _section(name, label):
	return dict(fieldname=name, label=label, fieldtype="Section Break", collapsible=1)


def _ro(fields):
	return [{**f, "read_only": 1, "set_only_once": 1, "no_copy": 1} for f in fields]


def custom_fields():
	crm = [_section("dsa_section", "DSA Attribution")] + _ro(ORIGIN) + [dict(fieldname="dsa_col", fieldtype="Column Break")] + \
		[{**f, "no_copy": 1} for f in CURRENT]
	cust = [_section("dsa_section", "DSA")] + _ro(ORIGIN) + [
		dict(fieldname="dsa_customer_relationship_owner", label="Customer Relationship Owner", fieldtype="Link", options="DSA Entity", search_index=1),
		dict(fieldname="dsa_mobile_normalized", label="Mobile (normalized)", fieldtype="Data", hidden=1, search_index=1, no_copy=1),
		dict(fieldname="dsa_email_normalized", label="Email (normalized)", fieldtype="Data", hidden=1, search_index=1, no_copy=1),
		dict(fieldname="dsa_pan_hash", label="PAN Hash", fieldtype="Data", hidden=1, search_index=1, no_copy=1),
		dict(fieldname="dsa_pan_masked", label="PAN (masked)", fieldtype="Data", read_only=1, no_copy=1),
	]
	ref = lambda fn, label, opt: dict(fieldname=fn, label=label, fieldtype="Link", options=opt, read_only=1, no_copy=1, search_index=1)
	return {
		"CRM Lead": crm + qualification.fields() + display.crm_fields() + engagement.fields(), "CRM Deal": crm + qualification.fields() + display.crm_fields(), "Customer": cust,
		"Sales Invoice": [ref("dsa_commission_invoice", "DSA Commission Invoice", "DSA Commission Invoice")],
		"Purchase Invoice": [ref("dsa_franchise_settlement", "DSA Franchise Settlement", "DSA Franchise Settlement"),
							 ref("dsa_settlement", "DSA Commission Settlement", "DSA Commission Settlement"),
							 dict(fieldname="dsa_commission_share", label="DSA Commission Share Row", fieldtype="Data", read_only=1, no_copy=1)],
		"Payment Entry": [ref("dsa_statement", "DSA Lender Payout Statement", "DSA Lender Payout Statement"),
						  ref("dsa_franchise_settlement", "DSA Franchise Settlement", "DSA Franchise Settlement"),
						  ref("dsa_settlement", "DSA Commission Settlement", "DSA Commission Settlement")],
		"Journal Entry": [ref("dsa_settlement", "DSA Commission Settlement", "DSA Commission Settlement")],
	}


def ensure_custom_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	fields = {dt: f for dt, f in custom_fields().items() if frappe.db.exists("DocType", dt)}
	create_custom_fields(fields, ignore_validate=True, update=True)


DEFAULT_LOAN_TYPES = ["Home Loan", "Loan Against Property", "Property Resale", "Balance Transfer"]
DEFAULT_DOC_TYPES = [
	("PAN Card", "Identity", 1), ("Aadhaar Card (masked copy)", "Identity", 1), ("Passport Size Photograph", "Identity", 0),
	("Address Proof", "Address", 0), ("Salary Slips", "Income", 1), ("Form 16", "Income", 1), ("Income Tax Returns", "Income", 1),
	("Bank Statements", "Banking", 1), ("Employment Proof", "Employment", 0), ("Business Proof", "Employment", 0),
	("Property Documents", "Property", 0), ("Sale Agreement", "Property", 0), ("Existing Loan Statement", "Credit", 1),
	("Credit Bureau Report", "Credit", 1), ("Signed Application Form", "Legal", 0),
]
LEAD_SOURCES = ["Website", "Social Media", "Telecalling", "Referral", "DSA Agent", "Franchise", "Bank Reference", "Builder", "Walk-in", "Other"]


def _insert_missing(doctype, key, rows):
	if not frappe.db.exists("DocType", doctype):
		return
	for row in rows:
		if not frappe.db.exists(doctype, row[key]):
			frappe.get_doc({"doctype": doctype, **row}).insert(ignore_permissions=True)


def ensure_master_defaults():
	_insert_missing("DSA Loan Type", "loan_type_name", [{"loan_type_name": n} for n in DEFAULT_LOAN_TYPES])
	_insert_missing("DSA Document Type", "document_type_name",
					[{"document_type_name": n, "category": c, "is_sensitive": s} for n, c, s in DEFAULT_DOC_TYPES])
	if frappe.db.exists("DocType", "CRM Lead Source"):
		for n in LEAD_SOURCES:
			if not frappe.db.exists("CRM Lead Source", n):
				frappe.get_doc({"doctype": "CRM Lead Source", "source_name": n}).insert(ignore_permissions=True)


CRM_ROLES = ["DSA Owner", "DSA Admin", "Branch Manager", "Franchise Owner", "Franchise Manager", "Sales Manager",
			 "Sales Executive", "Telecaller", "Relationship Manager", "DSA Agent"]


def ensure_crm_permissions():
	"""Grant DSA roles access to CRM Lead / Deal (doc-level isolation is enforced by permissions.py hooks)."""
	from frappe.permissions import add_permission, update_permission_property
	for dt in ("CRM Lead", "CRM Deal"):
		if not frappe.db.exists("DocType", dt):
			continue
		for role in CRM_ROLES:
			if not frappe.db.exists("Custom DocPerm", {"parent": dt, "role": role, "permlevel": 0}):
				add_permission(dt, role, 0)
				for p in ("read", "write", "create") if role not in ("DSA Agent", "Telecaller") or dt == "CRM Lead" else ("read",):
					update_permission_property(dt, role, 0, p, 1)
				if role in ("DSA Owner", "DSA Admin"):
					update_permission_property(dt, role, 0, "delete", 1)


def ensure_role_profiles():
	if not frappe.db.exists("DocType", "Role Profile"):
		return
	for name, roles in ROLE_PROFILES.items():
		if frappe.db.exists("Role Profile", name):
			continue
		valid = [r for r in roles if frappe.db.exists("Role", r)]
		frappe.get_doc({"doctype": "Role Profile", "role_profile": name, "roles": [{"role": r} for r in valid]}).insert(ignore_permissions=True)


def ensure_settings():
	"""Persist field defaults on the very first run only; never overwrites values an administrator has set."""
	if frappe.db.exists("DocType", "DSA Settings") and frappe.db.get_single_value("DSA Settings", "risk_max_foir") is None:
		frappe.get_doc("DSA Settings").save(ignore_permissions=True)


def run_setup():
	ensure_dsa_roles()
	ensure_custom_fields()
	ensure_master_defaults()
	ensure_crm_permissions()
	from dsa_loan_management.setup.crm import configure
	display.configure_titles()
	configure()
	ensure_role_profiles()
	ensure_settings()
	from dsa_loan_management.setup.dashboards import ensure_dashboards, ensure_role_dashboards
	ensure_dashboards()
	ensure_role_dashboards()
	frappe.db.commit()


def after_install():
	run_setup()


def after_migrate():
	run_setup()
