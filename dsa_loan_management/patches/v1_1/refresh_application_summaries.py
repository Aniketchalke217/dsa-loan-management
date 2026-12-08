import frappe

from dsa_loan_management import aggregate, workflow


def execute():
	for a in frappe.get_all("DSA Loan Application", filters={"status": ("in", list(aggregate.AGGREGATED_APP_STATES))}, pluck="name"):
		workflow.refresh_application(a)
