frappe.ui.form.on("DSA Commission Clawback", {
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, args) => frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => frm.reload_doc());
		if (frm.doc.status === "Draft") frm.add_custom_button(__("Submit for Approval"), () => run("submit_for_approval"));
		if (frm.doc.status === "Pending Approval") {
			frm.add_custom_button(__("Approve"), () => run("approve", {}));
			frm.add_custom_button(__("Reject"), () => frappe.prompt([{ fieldname: "remarks", label: "Remarks", fieldtype: "Small Text", reqd: 1 }], (v) => run("reject", v)));
		}
	},
	commission(frm) {
		if (!frm.doc.commission) return;
		frm.set_query("franchise_share_row", () => ({}));
	},
});
