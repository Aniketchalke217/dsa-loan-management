frappe.query_reports["DSA Disbursements"] = { filters: [{ fieldname: "application", label: __("Application"), fieldtype: "Link", options: "DSA Loan Application" },
	{ fieldname: "only_partial", label: __("Only Partial (sanction not fully disbursed)"), fieldtype: "Check" }] };
