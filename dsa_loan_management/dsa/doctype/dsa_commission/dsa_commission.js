frappe.ui.form.on("DSA Commission", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.status === "Cancelled") return;
		const G = __("Actions");
		if (!frm.doc.commission_invoice && frm.doc.status === "Accrued")
			frm.add_custom_button(__("Add to Commission Invoice Batch"), () => frappe.new_doc("DSA Commission Invoice",
				{ lender: frm.doc.lender, company: frm.doc.company, receiver_entity: frm.doc.commission_receiver_entity }), G);
		frm.add_custom_button(__("Request Adjustment"), () => frappe.new_doc("DSA Commission Adjustment", { commission: frm.doc.name }), G);
		if (frm.doc.sales_invoice && frm.doc.received_amount > 0)
			frm.add_custom_button(__("Record Lender Clawback"), () => frappe.new_doc("DSA Commission Clawback", { commission: frm.doc.name }), G);
	},
});
