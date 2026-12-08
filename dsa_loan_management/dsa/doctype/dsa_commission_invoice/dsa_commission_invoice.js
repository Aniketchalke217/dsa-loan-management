frappe.ui.form.on("DSA Commission Invoice", {
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, args) => frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => frm.reload_doc());
		const s = frm.doc.status, G = __("Batch");
		if (s === "Draft") {
			frm.add_custom_button(__("Fetch Eligible Calculations"), () => run("fetch_eligible"), G);
			frm.add_custom_button(__("Submit for Approval"), () => run("submit_for_approval"), G);
		}
		if (s === "Pending Approval") frm.add_custom_button(__("Approve"), () => run("approve"), G);
		if (s === "Approved") frm.add_custom_button(__("Generate Sales Invoice"), () => run("generate_invoice"), G);
		if (["Draft", "Pending Approval", "Approved", "Invoice Drafted", "Invoiced"].includes(s))
			frm.add_custom_button(__("Cancel Batch"), () => frappe.prompt([{ fieldname: "reason", label: "Reason", fieldtype: "Small Text", reqd: 1 }], (v) => run("cancel_batch", v)), G);
	},
});
