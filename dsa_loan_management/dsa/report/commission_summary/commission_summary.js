frappe.query_reports["DSA Commission Summary"] = {
	filters: [
		{ fieldname: "group_by", label: __("Group By"), fieldtype: "Select", options: "Lender\nStatus\nReceiver Entity\nOperating Entity", default: "Lender" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
};
