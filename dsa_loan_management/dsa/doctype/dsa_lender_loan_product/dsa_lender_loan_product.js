frappe.ui.form.on("DSA Lender Loan Product", {
	setup(frm) { frm.set_query("loan_product", () => ({ filters: { status: "Active" } })); },
});
