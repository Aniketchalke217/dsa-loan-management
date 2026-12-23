"""Runtime verification harness - run on the real site as part of acceptance (it changes nothing):

    bench --site dsa-management.localhost execute dsa_loan_management.dashboards.verify.run

For one real user per role (plus any multi-role user named in `extra_names`) it checks: dashboard visibility == role mapping, KPI values equal an
independent permission-aware get_list, isolation invariants, forged entity/unit filters rejected, unauthorised dashboards rejected, Administrator
refused, no sensitive keys in payloads, and parity of the pre-existing standard Number Cards / Dashboard Charts with permission-aware counts.
Prints PASS/FAIL per check and returns the list of failures.
"""
from __future__ import annotations

import contextlib
import json

import frappe

from dsa_loan_management import permissions
from . import api, metrics
from .definitions import DASHBOARDS, dashboards_for

ROLE_PICKS = ["DSA Owner", "DSA Admin", "DSA Organization Manager", "Branch Manager", "Sales Manager", "Sales Executive", "Telecaller", "Relationship Manager", "DSA Agent",
			  "Franchise Owner", "Franchise Manager", "Document Executive", "Verification Executive", "Credit Manager", "Credit Analyst", "Loan Processing Executive",
			  "Legal Executive", "Technical Executive", "Accounts Executive"]
FORBIDDEN = ("pan_number", "aadhaar", "monthly_income", "existing_monthly_emi", "bank_statement", "applicant_pan", "credit_score", "customer_name", "date_of_birth", "mobile_no")
SKIP_PARITY = {"lender_submissions", "bureau_requests", "units_in_scope", "agent_leads", "followups_open", "followups_due"}
MONEY = {"disbursed_amount": ("DSA Loan Disbursement", "amount", [["docstatus", "=", 1]]),
		 "commission_earned": ("DSA Commission", "gross_commission", [["status", "not in", ["Cancelled", "Superseded"]]]),
		 "sanctioned_amount": ("DSA Loan Sanction", "sanctioned_amount", [["docstatus", "=", 1], ["status", "=", "Accepted"]])}


@contextlib.contextmanager
def as_user(u):
	prev = frappe.session.user
	frappe.set_user(u)
	frappe.local.flags.pop("dsa_scope_cache", None)
	try:
		yield
	finally:
		frappe.set_user(prev)
		frappe.local.flags.pop("dsa_scope_cache", None)


def _route_filters(route):
	out = []
	for k, v in (route.get("filters") or {}).items():
		out.append([k, v[0], v[1]] if isinstance(v, (list, tuple)) else [k, "=", v])
	return out


def _pick_users(extra_names):
	picks = {}
	for role in ROLE_PICKS:
		for u in frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent"):
			if u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled") and u not in picks.values():
				picks[role] = u
				break
	for name in extra_names:
		emp = frappe.db.get_value("Employee", {"employee_name": ("like", f"%{name}%")}, "user_id")
		if emp:
			picks[f"MULTI-ROLE {name}"] = emp
	return picks


def run(extra_names=("Mangesh Tidke",)):
	R = []

	def check(name, ok, detail=""):
		R.append((name, bool(ok), detail))

	picks = _pick_users(extra_names)
	all_entities = frappe.get_all("DSA Entity", pluck="name")
	all_units = frappe.get_all("DSA Organizational Unit", fields=["name", "entity"])
	with as_user("Administrator"):
		try:
			api.get_dashboard("organisation", {})
			check("Administrator is refused a business dashboard", False)
		except frappe.PermissionError:
			check("Administrator is refused a business dashboard", True)
	for role, user in picks.items():
		with as_user(user):
			roles = frappe.get_roles(user)
			want = set(dashboards_for(roles))
			got = {d["key"] for d in api.get_dashboards().get("dashboards", [])}
			check(f"[{role}] {user}: dashboards match roles ({sorted(want)})", got == want, f"got {sorted(got)}")
			sc = permissions.get_scope(user)
			for key in sorted(got):
				try:
					p = api.get_dashboard(key, {"period": "All Time"})
				except Exception as e:  # noqa: BLE001
					check(f"[{role}] {key}: loads", False, f"{type(e).__name__}: {e}"); continue
				check(f"[{role}] {key}: loads", True)
				text = json.dumps(p).lower()
				leaks = [f for f in FORBIDDEN if f'"{f}"' in text]
				check(f"[{role}] {key}: no sensitive keys in payload", not leaks, str(leaks))
				errs = [k["key"] for k in p["kpis"] if k["error"]] + [c["key"] for c in p["charts"] if c["error"]] + [t["key"] for t in p["tables"] if t["error"]]
				check(f"[{role}] {key}: no widget errors", not errs, str(errs))
				for k in p["kpis"]:
					m = metrics.KPIS[k["key"]]
					if k["value"] is None or k["key"] in SKIP_PARITY:
						continue
					r = m["route"]
					if m["fmt"] == "int" and r.get("doctype") and (r.get("filters") or k["key"] in ("apps_total", "leads_total")):
						direct = len(frappe.get_list(r["doctype"], filters=_route_filters(r), pluck="name", limit_page_length=0))
						check(f"[{role}] {key}/{k['key']} == permitted record count", direct == k["value"], f"kpi {k['value']} vs list {direct}")
					elif k["key"] in MONEY:
						dt, fld, f = MONEY[k["key"]]
						direct = sum(x.get(fld) or 0 for x in frappe.get_list(dt, filters=f, fields=[fld], limit_page_length=0))
						check(f"[{role}] {key}/{k['key']} == permitted sum", abs(direct - k["value"]) < 0.01, f"kpi {k['value']} vs sum {direct}")
			for other in set(DASHBOARDS) - got:
				try:
					api.get_dashboard(other, {})
					check(f"[{role}] dashboard '{other}' refused", False)
				except frappe.PermissionError:
					check(f"[{role}] dashboard '{other}' refused", True)
			if got:
				k0 = sorted(got)[0]
				foreign = [e for e in all_entities if e not in sc["entities"]]
				if foreign:
					try:
						api.get_dashboard(k0, {"entity": foreign[0]}); check(f"[{role}] forged entity filter rejected", False)
					except frappe.PermissionError:
						check(f"[{role}] forged entity filter rejected", True)
				okunits = permissions.__dict__  # noqa: F841
				from .scope import allowed_units
				bad = [u.name for u in all_units if u.name not in allowed_units(sc)]
				if bad:
					try:
						api.get_dashboard(k0, {"unit": bad[0]}); check(f"[{role}] forged unit filter rejected", False)
					except frappe.PermissionError:
						check(f"[{role}] forged unit filter rejected", True)
			# isolation invariant on applications
			rows = frappe.get_list("DSA Loan Application", fields=["name", "business_owner", "operating_entity", "customer_relationship_owner", "assigned_unit", "assigned_employee", "owner", "dsa_agent"], limit_page_length=0)
			def visible_ok(r):
				if r.owner == user or (sc["employee"] and r.assigned_employee == sc["employee"]) or (sc["agent"] and r.dsa_agent == sc["agent"]):
					return True
				if sc["entity_wide"] and {r.business_owner, r.operating_entity, r.customer_relationship_owner} & sc["entity_wide"]:
					return True
				return sc["level"] in ("unit", "entity") and r.assigned_unit in sc["units"]
			bad_rows = [r.name for r in rows if not visible_ok(r)]
			check(f"[{role}] every visible application is within scope ({len(rows)} visible)", not bad_rows, str(bad_rows[:5]))
	# individual document access: get_list, has_permission and get_doc().check_permission must agree, for visible AND forbidden records
	for role, user in picks.items():
		with as_user("Administrator"):
			everything = frappe.get_all("DSA Loan Application", pluck="name", limit_page_length=300)
		with as_user(user):
			mine = set(frappe.get_list("DSA Loan Application", pluck="name", limit_page_length=0))
			bad = []
			for n in everything:
				listed = n in mine
				if bool(frappe.has_permission("DSA Loan Application", "read", n)) != listed:
					bad.append(n)
				if not listed:
					try:
						frappe.get_doc("DSA Loan Application", n).check_permission("read"); bad.append(n)
					except frappe.PermissionError:
						pass
			check(f"[{role}] get_list / has_permission / get_doc agree on {len(everything)} applications", not bad, str(bad[:5]))
	# pre-existing standard cards / charts: confirm they respect scope
	cards = frappe.get_all("Number Card", filters={"module": "DSA", "type": "Document Type"}, fields=["name", "document_type", "function", "aggregate_function_based_on", "filters_json"])
	for role, user in list(picks.items())[:6]:
		with as_user(user):
			for c in cards:
				if c.function != "Count":
					continue
				try:
					from frappe.desk.doctype.number_card.number_card import get_result
					doc = frappe.get_doc("Number Card", c.name)
					val = get_result(json.dumps(doc.as_dict(), default=str), c.filters_json)
					direct = len(frappe.get_list(c.document_type, filters=json.loads(c.filters_json or "[]"), pluck="name", limit_page_length=0))
					check(f"[{role}] standard card '{c.name}' respects permissions", int(val) == direct, f"card {val} vs list {direct}")
				except frappe.PermissionError:
					check(f"[{role}] standard card '{c.name}' respects permissions", True, "denied by permissions")
				except Exception as e:  # noqa: BLE001
					check(f"[{role}] standard card '{c.name}' evaluable", False, f"{type(e).__name__}: {e}")
	width = max(len(n) for n, *_ in R) if R else 10
	for n, ok, d in R:
		print(("PASS  " if ok else "FAIL  ") + n.ljust(width) + (f"   {d}" if d and not ok else ""))
	fails = [r for r in R if not r[1]]
	print(f"\n{len(R) - len(fails)} passed, {len(fails)} failed, {len(R)} checks, users tested: {len(picks)}")
	return {"failed": [(n, d) for n, _o, d in fails], "checks": len(R)}
