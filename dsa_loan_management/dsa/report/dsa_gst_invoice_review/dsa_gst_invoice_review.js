frappe.query_reports["DSA GST Invoice Review"] = {
	filters: [
		{fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company"},
		{fieldname: "side", label: __("Invoice Type"), fieldtype: "Select", options: "\nSales Invoice\nPurchase Invoice"},
		{fieldname: "from_date", label: __("From"), fieldtype: "Date"},
		{fieldname: "to_date", label: __("To"), fieldtype: "Date"},
		{fieldname: "status", label: __("Invoice Status"), fieldtype: "Select", options: "\nPaid\nOverdue\nUnpaid\nPartly Paid"},
	],
}
