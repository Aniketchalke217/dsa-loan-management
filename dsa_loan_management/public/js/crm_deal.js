frappe.ui.form.on("CRM Deal", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Create Loan Application"), () => {
			frappe.prompt([
				{ fieldname: "loan_product", default: frm.doc.dsa_loan_product || undefined, label: "Loan Product", fieldtype: "Link", options: "DSA Loan Product", reqd: 1 },
				{ fieldname: "requested_amount", default: frm.doc.dsa_requested_amount || undefined, label: "Requested Amount", fieldtype: "Currency", reqd: 1 },
				{ fieldname: "tenure_months", default: frm.doc.dsa_tenure_months || undefined, label: "Tenure (Months)", fieldtype: "Int", reqd: 1 },
				{ fieldname: "property_value", label: "Property Value", fieldtype: "Currency", default: frm.doc.dsa_property_value },
				{ fieldname: "property_city", label: "Property City", fieldtype: "Data", default: frm.doc.dsa_property_city },
				{ fieldname: "monthly_income", label: "Declared Monthly Income", fieldtype: "Currency", default: frm.doc.dsa_monthly_income },
				{ fieldname: "existing_monthly_emi", label: "Existing Monthly EMI", fieldtype: "Currency", default: frm.doc.dsa_existing_monthly_emi },
				{ fieldname: "full_name", label: "Applicant Name", fieldtype: "Data", reqd: 1 },
				{ fieldname: "mobile_no", label: "Mobile", fieldtype: "Data", default: frm.doc.mobile_no },
				{ fieldname: "email_id", label: "Email", fieldtype: "Data", default: frm.doc.email },
				{ fieldname: "pan_number", label: "PAN", fieldtype: "Data" },
				{ fieldname: "employment_type", default: frm.doc.dsa_employment_type || undefined, label: "Employment Type", fieldtype: "Select",
				  options: "\nSalaried\nSelf Employed Professional\nSelf Employed Business\nRetired\nOther" },
			], (v) => {
				const { loan_product, requested_amount, tenure_months, property_value, property_city, ...applicant } = v;
				frappe.call({
					method: "dsa_loan_management.api.create_application_from_deal",
					args: { deal: frm.doc.name, loan_product, requested_amount, tenure_months, property_value, property_city, applicant },
					freeze: true,
				}).then((r) => frappe.set_route("Form", "DSA Loan Application", r.message));
			}, __("New Loan Application"));
		}, __("DSA"));
	},
});
