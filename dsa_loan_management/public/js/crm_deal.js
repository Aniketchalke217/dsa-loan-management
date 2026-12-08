frappe.ui.form.on("CRM Deal", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Create Loan Application"), () => {
			frappe.prompt([
				{ fieldname: "loan_product", label: "Loan Product", fieldtype: "Link", options: "DSA Loan Product", reqd: 1 },
				{ fieldname: "requested_amount", label: "Requested Amount", fieldtype: "Currency", reqd: 1 },
				{ fieldname: "tenure_months", label: "Tenure (Months)", fieldtype: "Int", reqd: 1 },
				{ fieldname: "full_name", label: "Applicant Name", fieldtype: "Data", reqd: 1 },
				{ fieldname: "mobile_no", label: "Mobile", fieldtype: "Data", default: frm.doc.mobile_no },
				{ fieldname: "email_id", label: "Email", fieldtype: "Data", default: frm.doc.email },
				{ fieldname: "pan_number", label: "PAN", fieldtype: "Data" },
				{ fieldname: "employment_type", label: "Employment Type", fieldtype: "Select",
				  options: "\nSalaried\nSelf Employed Professional\nSelf Employed Business\nRetired\nOther" },
			], (v) => {
				const { loan_product, requested_amount, tenure_months, ...applicant } = v;
				frappe.call({
					method: "dsa_loan_management.api.create_application_from_deal",
					args: { deal: frm.doc.name, loan_product, requested_amount, tenure_months, applicant },
					freeze: true,
				}).then((r) => frappe.set_route("Form", "DSA Loan Application", r.message));
			}, __("New Loan Application"));
		}, __("DSA"));
	},
});
