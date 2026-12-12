"""Allow multiple (versioned) commission calculations per disbursement.

The DocType no longer marks `disbursement` unique, but an existing unique index is not always
dropped by schema sync. Remove it and ensure a plain lookup index remains.
"""
import frappe

TABLE = "tabDSA Commission"
COLUMN = "disbursement"


def execute():
	if not frappe.db.table_exists("DSA Commission"):
		return

	indexes = frappe.db.sql(
		"""
		SELECT INDEX_NAME, NON_UNIQUE
		FROM information_schema.STATISTICS
		WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s
		""",
		(TABLE, COLUMN),
		as_dict=True,
	)

	unique_names = {r.INDEX_NAME for r in indexes if not int(r.NON_UNIQUE)}
	for name in unique_names:
		frappe.db.sql(f"ALTER TABLE `{TABLE}` DROP INDEX `{name}`")

	if not frappe.db.sql(
		"""
		SELECT 1 FROM information_schema.STATISTICS
		WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s
		LIMIT 1
		""",
		(TABLE, COLUMN),
	):
		frappe.db.sql(f"ALTER TABLE `{TABLE}` ADD INDEX `{COLUMN}` (`{COLUMN}`)")
