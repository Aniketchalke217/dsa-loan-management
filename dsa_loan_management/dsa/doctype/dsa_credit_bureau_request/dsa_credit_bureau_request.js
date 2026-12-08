frappe.ui.form.on("DSA Credit Bureau Request", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (["Draft", "Failed"].includes(frm.doc.status)) frm.add_custom_button(__("Send Request"), () => frm.call({ doc: frm.doc, method: "submit_request", freeze: true }).then(() => frm.reload_doc()));
		if (frm.doc.status === "Requested") frm.add_custom_button(__("Enter Report"), () => frappe.new_doc("DSA Credit Bureau Report", { request: frm.doc.name }));
	},
});
