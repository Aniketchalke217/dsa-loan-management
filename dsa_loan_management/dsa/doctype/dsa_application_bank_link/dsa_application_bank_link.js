frappe.ui.form.on("DSA Application Bank Link", {
	setup(frm) {
		frm.set_query("lender_loan_product", (d) => ({ filters: { lender: d.lender, status: "Active" } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, args, msg) => frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => { frappe.show_alert({ message: msg, indicator: "green" }); frm.reload_doc(); });
		const s = frm.doc.status, G = __("Lender Actions");
		if (s === "Draft") frm.add_custom_button(__("Submit to Lender"), () => frappe.prompt([{ fieldname: "lender_reference", label: "Lender Reference No", fieldtype: "Data" }],
			(v) => run("submit_to_lender", v, __("Submitted")), __("Submit")), G);
		if (["Submitted", "Under Review", "Query Raised"].includes(s)) {
			frm.add_custom_button(__("Raise Query"), () => frappe.prompt([{ fieldname: "query", label: "Query", fieldtype: "Small Text", reqd: 1 }, { fieldname: "due_in_days", label: "Response Due (days)", fieldtype: "Int", default: 3 }],
				(v) => run("raise_query", v, __("Query recorded"))), G);
			(frm.doc.queries || []).filter((q) => q.status === "Open").forEach((q) => frm.add_custom_button(__("Respond: {0}", [q.query.substring(0, 20)]),
				() => frappe.prompt([{ fieldname: "response", label: "Response", fieldtype: "Small Text", reqd: 1 }], (v) => run("respond_query", { row_name: q.name, ...v }, __("Response saved"))), G));
			if (s === "Submitted") frm.add_custom_button(__("Mark Under Review"), () => run("mark_under_review", {}, __("Updated")), G);
			frm.add_custom_button(__("Record Sanction"), () => frappe.new_doc("DSA Loan Sanction", { bank_link: frm.doc.name }), G);
			frm.add_custom_button(__("Record Rejection"), () => frappe.prompt([{ fieldname: "reason", label: "Rejection Reason", fieldtype: "Small Text", reqd: 1 }], (v) => run("record_rejection", v, __("Rejected"))), G);
		}
		if (["Sanctioned", "Agreement Pending"].includes(s) && frm.doc.sanction && !frm.doc.agreement)
			frm.add_custom_button(__("Create Agreement"), () => frappe.new_doc("DSA Loan Agreement", { sanction: frm.doc.sanction }), G);
		if (["Agreement Executed", "Partially Disbursed"].includes(s))
			frm.add_custom_button(__("Request Disbursement"), () => frappe.new_doc("DSA Loan Disbursement", { sanction: frm.doc.sanction }), G);
		if (!["Rejected", "Withdrawn", "Disbursed"].includes(s) && !frm.doc.sanction)
			frm.add_custom_button(__("Withdraw"), () => frappe.prompt([{ fieldname: "reason", label: "Reason", fieldtype: "Small Text" }], (v) => run("withdraw", v, __("Withdrawn"))), G);
	},
});
