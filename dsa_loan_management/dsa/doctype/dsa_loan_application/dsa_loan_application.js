frappe.ui.form.on("DSA Loan Application", {
	setup(frm) {
		frm.set_query("commission_receiver_type", () => ({ filters: { name: ["in", ["DSA Entity", "DSA Agent"]] } }));
		frm.set_query("assigned_unit", () => ({ filters: { status: "Active" } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const call = (method, args, msg) => frappe.call({ method: `dsa_loan_management.api.${method}`, args: { application: frm.doc.name, ...args }, freeze: true })
			.then(() => { frappe.show_alert({ message: msg, indicator: "green" }); frm.reload_doc(); });
		const s = frm.doc.status;
		if (s === "Draft") frm.add_custom_button(__("Start Processing"), () => call("start_processing", {}, __("Processing started")), __("Actions"));
		if (["Document Collection", "Document Verification", "Credit Verification", "Risk Assessment"].includes(s))
			frm.add_custom_button(__("Regenerate Document Checklist"), () => call("generate_document_checklist", {}, __("Checklist updated")), __("Actions"));
		if (["Internally Approved", "Lender Submission", "Rejected"].includes(s)) {
			frm.add_custom_button(__("Check Lender Eligibility"), () => frappe.call({
				method: "dsa_loan_management.api.check_lender_eligibility", args: { application: frm.doc.name } }).then((r) => {
				const rows = r.message.map((x) => `<tr><td>${x.lender}</td><td>${x.eligible ? "Eligible" : "Not eligible"}</td><td>${(x.reasons || []).join("; ")}</td></tr>`).join("");
				frappe.msgprint({ title: __("Lender Eligibility"), message: `<table class="table"><tr><th>Lender</th><th>Result</th><th>Reasons</th></tr>${rows}</table>` });
			}), __("Actions"));
			frm.add_custom_button(__("Add Lender Submission"), () => frappe.new_doc("DSA Application Bank Link", { application: frm.doc.name }), __("Actions"));
		}
		if (!["Closed", "Cancelled"].includes(s)) {
			frm.add_custom_button(__("Reassign"), () => frappe.prompt([
				{ fieldname: "assigned_unit", label: "Unit", fieldtype: "Link", options: "DSA Organizational Unit" },
				{ fieldname: "assigned_employee", label: "Employee", fieldtype: "Link", options: "Employee" },
				{ fieldname: "assigned_team", label: "Team", fieldtype: "Link", options: "DSA Team" },
				{ fieldname: "reason", label: "Reason", fieldtype: "Small Text", reqd: 1 }],
				(v) => call("reassign_application", v, __("Reassigned (origin attribution unchanged)"))), __("Actions"));
			const application = frm.doc.name;
			frappe.xcall("dsa_loan_management.api.control_actions", { application }).then((actions) => {
				if (frm.doc.name !== application || frm.doc.status !== s) return;
				for (const status of actions) {
					const apply = (reason) => call("change_application_status", { status, reason }, __("Status updated"));
					const label = status === "Cancelled" ? __("Cancel Application") : __(status);
					frm.add_custom_button(label, () => status === "Resume" ? apply() : frappe.prompt([
						{ fieldname: "reason", label: __("Reason"), fieldtype: "Small Text", reqd: 1 }
					], (v) => apply(v.reason), label), __("Actions"));
				}
			});
		}
		if (s === "Disbursed") frm.add_custom_button(__("Close Application"), () => call("close_application", {}, __("Closed")), __("Actions"));
	},
});
