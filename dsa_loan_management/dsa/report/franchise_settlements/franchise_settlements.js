frappe.query_reports["DSA Franchise Settlements"] = { filters: [{ fieldname: "franchise_entity", label: __("Franchise"), fieldtype: "Link", options: "DSA Entity" },
	{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nDraft\nPending Approval\nApproved\nInvoiced\nPartially Paid\nPaid\nCancelled" }] };
