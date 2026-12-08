frappe.query_reports["DSA Performance"] = {
	filters: [{ fieldname: "dimension", label: __("Dimension"), fieldtype: "Select", options: "Branch / Unit\nFranchise\nEmployee\nAgent\nLead Source", default: "Branch / Unit" },
			  { fieldname: "from_date", label: __("From"), fieldtype: "Date" }, { fieldname: "to_date", label: __("To"), fieldtype: "Date" }],
};
