frappe.ui.form.on("DSA Lender Submission Document", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.status === "Uploaded") frm.add_custom_button(__("Start Verification"), () => frm.call({ doc: frm.doc, method: "mark_under_verification" }).then(() => frm.reload_doc()));
		if (["Uploaded", "Under Verification"].includes(frm.doc.status)) frm.add_custom_button(__("Verify / Reject"), () => frappe.new_doc("DSA Document Verification",
			{ application: frm.doc.application, submission_document: frm.doc.name, bank_link: frm.doc.bank_link }));
	},
});
