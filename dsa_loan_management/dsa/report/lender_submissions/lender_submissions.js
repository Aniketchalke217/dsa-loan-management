frappe.query_reports["DSA Lender Submissions"] = { filters: [
	{ fieldname: "lender", label: __("Lender"), fieldtype: "Link", options: "DSA Lender" },
	{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nSubmitted\nQuery Raised\nUnder Review\nSanctioned\nAgreement Pending\nAgreement Executed\nPartially Disbursed\nDisbursed\nRejected\nWithdrawn" }] };
