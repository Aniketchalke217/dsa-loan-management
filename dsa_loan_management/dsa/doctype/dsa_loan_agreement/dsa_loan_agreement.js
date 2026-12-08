frappe.ui.form.on("DSA Loan Agreement", {
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, args) => frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => frm.reload_doc());
		if (frm.doc.status === "Draft") frm.add_custom_button(__("Mark Executed"), () => run("mark_executed"), __("Actions"));
		if (frm.doc.status === "Executed") frm.add_custom_button(__("Verify Agreement"), () => run("verify"), __("Actions"));
		if (["Draft", "Executed"].includes(frm.doc.status)) frm.add_custom_button(__("Cancel Agreement"),
			() => frappe.prompt([{ fieldname: "reason", label: "Reason", fieldtype: "Small Text", reqd: 1 }], (v) => run("cancel_agreement", v)), __("Actions"));
	},
});
