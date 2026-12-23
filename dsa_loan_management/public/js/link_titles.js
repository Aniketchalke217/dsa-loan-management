// Desk resolves Link fields from this cache before requesting a directory lookup.
$(document).on("app_ready", () => {
	if (frappe.boot?.dsa_link_titles) {
		frappe._link_titles = { ...frappe._link_titles, ...frappe.boot.dsa_link_titles };
	}
});
