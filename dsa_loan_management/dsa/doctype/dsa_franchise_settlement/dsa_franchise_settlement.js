frappe.ui.form.on("DSA Franchise Settlement", {
	refresh(frm) {
		if (frm.is_new()) return;
		const run = (method, args) => frm.call({ doc: frm.doc, method, args, freeze: true }).then(() => frm.reload_doc());
		const s = frm.doc.status, G = __("Settlement");
		if (s === "Draft") {
			frm.add_custom_button(__("Fetch Eligible Shares"), () => run("fetch_eligible"), G);
			frm.add_custom_button(__("Submit for Approval"), () => run("submit_for_approval"), G);
		}
		if (s === "Pending Approval") frm.add_custom_button(__("Approve"), () => run("approve"), G);
		if (s === "Approved") frm.add_custom_button(__("Generate Purchase Invoice"), () => run("generate_invoice"), G);
		if (["Invoiced", "Partially Paid"].includes(s)) frm.add_custom_button(__("Record Payment"), () => frappe.prompt([
			{ fieldname: "amount", label: "Amount", fieldtype: "Currency", reqd: 1, default: frm.doc.outstanding_amount },
			{ fieldname: "mode_of_payment", label: "Mode of Payment", fieldtype: "Link", options: "Mode of Payment", reqd: 1 },
			{ fieldname: "reference_no", label: "Reference / UTR", fieldtype: "Data", reqd: 1 },
			{ fieldname: "reference_date", label: "Reference Date", fieldtype: "Date", default: frappe.datetime.get_today() }], (v) => run("record_payment", v)), G);
		if (["Draft", "Pending Approval", "Approved", "Invoiced"].includes(s) && !(frm.doc.payments || []).length)
			frm.add_custom_button(__("Cancel Settlement"), () => frappe.prompt([{ fieldname: "reason", label: "Reason", fieldtype: "Small Text", reqd: 1 }], (v) => run("cancel_settlement", v)), G);
	},
});
