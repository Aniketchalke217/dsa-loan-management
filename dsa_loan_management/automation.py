"""Idempotent reminders and bounded retries, tracked in `DSA Automation Log` (one row per job key)."""
from __future__ import annotations

import frappe
from frappe.utils import add_days, now_datetime, nowdate, get_datetime

MAX_ATTEMPTS = 5


def _log_name(key):
	return frappe.db.get_value("DSA Automation Log", key, "name", for_update=True)


def _get(key, job_type, ref_dt, ref_name):
	if _log_name(key):
		return frappe.get_doc("DSA Automation Log", key)
	return frappe.get_doc({"doctype": "DSA Automation Log", "job_key": key, "job_type": job_type, "reference_doctype": ref_dt,
						   "reference_name": ref_name, "status": "Open", "attempts": 0}).insert(ignore_permissions=True)


def should_remind(reminder_type: str, ref_dt: str, ref_name: str) -> bool:
	"""True at most once per cooldown and at most `reminder_max_count` times per item; records the send."""
	s = frappe.get_cached_doc("DSA Settings")
	cooldown, cap = int(s.reminder_cooldown_days or 3), int(s.reminder_max_count or 5)
	log = _get(f"remind::{reminder_type}::{ref_dt}::{ref_name}", f"reminder:{reminder_type}", ref_dt, ref_name)
	if log.status == "Gave Up" or (log.attempts or 0) >= cap:
		if log.status != "Gave Up":
			log.db_set("status", "Gave Up")
		return False
	if log.last_attempt_on and get_datetime(log.last_attempt_on) > get_datetime(add_days(nowdate(), -cooldown)):
		return False
	log.db_set({"attempts": (log.attempts or 0) + 1, "last_attempt_on": now_datetime(), "status": "Open"})
	return True


def clear_reminders(ref_dt: str, ref_name: str) -> None:
	"""Resolve reminder state when the underlying condition ends."""
	for n in frappe.get_all("DSA Automation Log", filters={"reference_doctype": ref_dt, "reference_name": ref_name,
							"job_type": ("like", "reminder:%"), "status": "Open"}, pluck="name"):
		frappe.db.set_value("DSA Automation Log", n, "status", "Resolved")


def may_retry(key: str) -> bool:
	name = frappe.db.get_value("DSA Automation Log", key, ["name", "status", "attempts"], as_dict=True)
	return not name or (name.status == "Open" and (name.attempts or 0) < MAX_ATTEMPTS)


def record_failure(key, job_type, ref_dt, ref_name, error: str) -> None:
	log = _get(key, job_type, ref_dt, ref_name)
	attempts = (log.attempts or 0) + 1
	log.db_set({"attempts": attempts, "last_attempt_on": now_datetime(), "last_error": (error or "")[:500],
				"status": "Gave Up" if attempts >= MAX_ATTEMPTS else "Open"})


def resolve(key: str) -> None:
	if frappe.db.exists("DSA Automation Log", key):
		frappe.db.set_value("DSA Automation Log", key, "status", "Resolved")
