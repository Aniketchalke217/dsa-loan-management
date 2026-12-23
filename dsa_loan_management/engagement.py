"""Lead engagement is independent of qualification and uses CRM's native temperature."""
import json

import frappe
from frappe.utils import now_datetime

TEMP = "lead_temperature"
TEMPERATURES = ("Hot", "Warm", "Cold", "Unassessed")
CONTACT = "dsa_contact_method"
LAST = "dsa_last_contacted"


def fields():
	return [
		dict(fieldname=CONTACT, label="Preferred Contact Method", fieldtype="Select",
			 options="\nCall\nEmail\nIn-person", insert_after=TEMP),
		dict(fieldname=LAST, label="Last Contacted On", fieldtype="Datetime",
			 insert_after=CONTACT, no_copy=1),
		dict(fieldname="dsa_enquiry_date", label="Enquiry Date", fieldtype="Datetime",
			 is_virtual=1, read_only=1, options="doc.creation", insert_after=LAST, no_copy=1),
	]


def stamp_contact(doc):
	if doc.status == "Contacted" and doc.has_value_changed("status"):
		if not doc.get(LAST) or not doc.has_value_changed(LAST):
			doc.set(LAST, now_datetime())


def add_column(data):
	columns, rows = data["columns"], data["rows"]
	if TEMP not in rows:
		rows.append(TEMP)
	if not any(c.get("key") == TEMP for c in columns):
		idx = next((i + 1 for i, c in enumerate(columns) if c.get("key") == "status"), len(columns))
		columns.insert(idx, dict(key=TEMP, label="Temperature", type="Select", width="10rem"))
	return data


class LeadViews:
	@classmethod
	def default_list_data(cls):
		return add_column(super().default_list_data())

	@classmethod
	def default_kanban_settings(cls):
		settings = super().default_kanban_settings()
		keys = json.loads(settings["kanban_fields"])
		if TEMP not in keys:
			settings["kanban_fields"] = json.dumps([TEMP, *keys])
		return settings


def add_details(layout, kind):
	sections = [s for tab in layout for s in tab.get("sections", [tab])]
	cols = [c["fields"] for s in sections for c in s.get("columns", [])]
	seen = {key for col in cols for key in col}
	target = next((col for col in cols if "lead_owner" in col), None)
	if target is None:
		target = next((col for col in cols if "source" in col), None)
	if target is None:
		target = []
		sections[0].setdefault("columns", []).append(dict(name="dsa_contact", fields=target))
	keys = [TEMP, CONTACT]
	if kind != "Quick Entry":
		keys += ["dsa_enquiry_date", LAST]
	pos = target.index("lead_owner") + 1 if "lead_owner" in target else len(target)
	target[pos:pos] = [k for k in keys if k not in seen]


def configure_views():
	name = frappe.db.exists("CRM Global Settings", dict(dt="CRM Lead", type="Quick Filters"))
	if name:
		doc = frappe.get_doc("CRM Global Settings", name)
		keys = json.loads(doc.json or "[]")
		if TEMP not in keys:
			doc.json = json.dumps([*keys, TEMP])
			doc.save(ignore_permissions=True)
	# Preserve named views and manually selected columns.
	for name in frappe.get_all("CRM View Settings", filters=dict(dt="CRM Lead", type="list",
			is_standard=1, load_default_columns=1), pluck="name"):
		view = frappe.get_doc("CRM View Settings", name)
		if not view.columns or not view.rows:
			continue
		data = dict(columns=json.loads(view.columns), rows=json.loads(view.rows))
		if TEMP not in data["rows"] or not any(c.get("key") == TEMP for c in data["columns"]):
			add_column(data)
			view.columns, view.rows = json.dumps(data["columns"]), json.dumps(data["rows"])
			view.save(ignore_permissions=True)
