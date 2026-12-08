"""Register identities for customers created by the earlier version so DB-level duplicate protection covers them."""
import frappe

from dsa_loan_management import customers


def execute():
	for c in frappe.get_all("Customer", filters={"dsa_customer_relationship_owner": ("is", "set")},
							fields=["name", "dsa_mobile_normalized", "dsa_email_normalized", "dsa_pan_hash"]):
		keys = []
		if c.dsa_mobile_normalized and len(c.dsa_mobile_normalized) == 10:
			keys.append(("Mobile", "M:" + c.dsa_mobile_normalized))
		if c.dsa_email_normalized:
			keys.append(("Email", "E:" + c.dsa_email_normalized))
		if c.dsa_pan_hash:
			keys.append(("PAN", "P:" + c.dsa_pan_hash))
		try:
			customers.register_identities(c.name, keys)
		except customers.DuplicateCustomerError:
			frappe.log_error(title=f"DSA patch: duplicate identity for existing customer {c.name}; needs manual merge")
