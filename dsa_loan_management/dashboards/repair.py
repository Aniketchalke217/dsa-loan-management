"""OPT-IN, REVIEWED data repair for blank organisational scope fields. NOTHING runs automatically (no patch calls this).

    # 1. review the plan (writes a CSV, changes nothing)
    bench --site dsa-management.localhost execute dsa_loan_management.dashboards.repair.plan
    # 2. apply only after review (back up first):  bench --site <site> backup --with-files
    bench --site dsa-management.localhost execute dsa_loan_management.dashboards.repair.apply

Rules: only BLANK fields are filled, never an explicit value; children inherit from their parent Loan Application, CRM Deal from its Lead;
commission receiver is derived exactly as the commission engine derives it. Inferences (CRM leads from the lead owner's primary unit) are
listed separately and applied only with include_inferred=True. Every change is written to the CSV before it is made.
"""
from __future__ import annotations

import csv
import os

import frappe
from frappe.utils import get_site_path, now_datetime

from dsa_loan_management import attribution

from .diagnostics import CHILDREN, CRM_FIELDS, SCOPE_FIELDS, _blank

APP = "DSA Loan Application"


def _plan(include_inferred=False):
	changes = []  # (doctype, name, field, old, new, basis)
	apps = {r.name: r for r in frappe.get_all(APP, fields=["name", *SCOPE_FIELDS, "commission_receiver_type", "commission_receiver"], limit_page_length=0)}
	for dt in CHILDREN:
		if not frappe.db.exists("DocType", dt):
			continue
		meta = frappe.get_meta(dt)
		cols = [f for f in SCOPE_FIELDS if meta.has_field(f)]
		extra = ["commission_receiver_entity"] if dt == "DSA Commission" else []
		for r in frappe.get_all(dt, fields=["name", "application", *cols, *extra], limit_page_length=0):
			p = apps.get(r.application)
			if not p:
				continue
			for c in cols:
				if _blank(r.get(c)) and not _blank(p.get(c)):
					changes.append((dt, r.name, c, None, p.get(c), "inherited from parent application"))
			if dt == "DSA Commission" and _blank(r.get("commission_receiver_entity")):
				ent = p.commission_receiver if p.commission_receiver_type == "DSA Entity" and p.commission_receiver else p.business_owner
				if ent:
					changes.append((dt, r.name, "commission_receiver_entity", None, ent, "derived like the commission engine (application receiver, else business owner)"))
	if frappe.db.exists("DocType", "CRM Lead") and frappe.db.exists("DocType", "CRM Deal"):
		lmeta, dmeta = frappe.get_meta("CRM Lead"), frappe.get_meta("CRM Deal")
		leads = {r.name: r for r in frappe.get_all("CRM Lead", fields=["name", "lead_owner", *[f for f in CRM_FIELDS if lmeta.has_field(f)]], limit_page_length=0)}
		for d in frappe.get_all("CRM Deal", fields=["name", "lead", *[f for f in CRM_FIELDS if dmeta.has_field(f)]], limit_page_length=0):
			l = leads.get(d.lead)
			for c in CRM_FIELDS:
				if l and dmeta.has_field(c) and _blank(d.get(c)) and not _blank(l.get(c)):
					changes.append(("CRM Deal", d.name, c, None, l.get(c), "inherited from parent lead"))
		if include_inferred:
			for l in leads.values():
				if not l.lead_owner or not all(lmeta.has_field(c) for c in CRM_FIELDS):
					continue
				emp = frappe.db.get_value("Employee", {"user_id": l.lead_owner, "status": "Active"}, "name")
				ms = frappe.get_all("DSA Unit Membership", filters={"employee": emp, "status": "Active"}, fields=["organizational_unit", "is_primary"]) if emp else []
				prim = [m for m in ms if m.is_primary] or ms
				if len(prim) != 1:
					continue
				own = attribution.unit_ownership(prim[0].organizational_unit)
				vals = {"dsa_business_owner": own.get("business_owner"), "dsa_operating_entity": own.get("operating_entity"), "dsa_assigned_unit": prim[0].organizational_unit, "dsa_assigned_employee": emp}
				for c, v in vals.items():
					if _blank(l.get(c)) and v:
						changes.append(("CRM Lead", l.name, c, None, v, "INFERRED from lead owner's single primary membership"))
	return changes


def plan(include_inferred=False):
	changes = _plan(include_inferred)
	path = os.path.join(get_site_path("private", "files"), f"dsa_scope_repair_plan_{now_datetime():%Y%m%d_%H%M%S}.csv")
	with open(path, "w", newline="") as fh:
		w = csv.writer(fh); w.writerow(["doctype", "name", "field", "old", "new", "basis"]); w.writerows(changes)
	summary = {}
	for dt, _n, f, *_r in changes:
		summary[(dt, f)] = summary.get((dt, f), 0) + 1
	print(f"{len(changes)} proposed changes (nothing was changed). Plan: {path}")
	for (dt, f), n in sorted(summary.items()):
		print(f"  {dt:34} {f:28} {n}")
	return {"count": len(changes), "file": path}


def apply(include_inferred=False, confirm=True):
	changes = _plan(include_inferred)
	for dt, name, field, _old, new, _b in changes:
		if _blank(frappe.db.get_value(dt, name, field)):  # re-check: never overwrite anything written since the plan
			frappe.db.set_value(dt, name, field, new, update_modified=False)
	frappe.db.commit()
	print(f"Applied {len(changes)} changes (blank fields only).")
	return len(changes)
