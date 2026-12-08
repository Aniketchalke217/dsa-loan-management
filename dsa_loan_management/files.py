import frappe
from frappe import _


def assert_private(file_url: str | None, label: str = "File") -> None:
	"""Reject public files for sensitive documents. Checks the File record, not just the URL prefix."""
	if not file_url:
		return
	is_private = frappe.db.get_value("File", {"file_url": file_url}, "is_private")
	if is_private is None:
		# File record not yet created (e.g. unit tests): fall back to the URL convention
		is_private = 1 if file_url.startswith("/private/") else 0
	if not is_private:
		frappe.throw(_("{0} must be uploaded as a private file.").format(label), frappe.ValidationError)
