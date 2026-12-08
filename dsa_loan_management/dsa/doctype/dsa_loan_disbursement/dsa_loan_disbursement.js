frappe.ui.form.on("DSA Loan Disbursement", {
	refresh(frm) {
		if (frm.doc.docstatus === 1 && !frm.doc.reconciled) frm.add_custom_button(__("Reconcile"), () => frappe.prompt(
			[{ fieldname: "reference", label: "Bank Statement Reference", fieldtype: "Data", reqd: 1 }, { fieldname: "reconciled_on", label: "Date", fieldtype: "Date", default: frappe.datetime.get_today() }],
			(v) => frm.call({ doc: frm.doc, method: "reconcile", args: v }).then(() => frm.reload_doc())), __("Actions"));
		if (frm.doc.docstatus === 1 && frm.doc.sanction) frm.add_custom_button(__("Close Disbursement (no further draws)"), () => frappe.prompt(
			[{ fieldname: "reason", label: "Reason", fieldtype: "Small Text", reqd: 1 }],
			(v) => frappe.call({ method: "dsa_loan_management.dsa.doctype.dsa_loan_disbursement.dsa_loan_disbursement.close_disbursement", args: { sanction: frm.doc.sanction, ...v } }).then(() => frm.reload_doc())), __("Actions"));
	},
});
