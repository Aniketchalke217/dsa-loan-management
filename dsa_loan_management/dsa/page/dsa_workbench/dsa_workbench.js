// DSA Workbench: task-oriented front end on top of the existing Frappe DocTypes and permission model.
// Every read and write goes through dsa_loan_management.workbench (server-validated, permission-aware); nothing is stored in the browser.
frappe.pages["dsa-workbench"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("DSA Workbench"), single_column: true });
	wrapper.dsw = new DSAWorkbench(page);
};
frappe.pages["dsa-workbench"].on_page_show = function (wrapper) {
	wrapper.dsw && wrapper.dsw.route();
};

const WB = "dsa_loan_management.workbench.";
const AU = "dsa_loan_management.accounting_audit.";

class DSAWorkbench {
	constructor(page) {
		this.page = page;
		this.inject_css();
		this.$root = $(`<div class="dsw"><aside class="dsw-nav"></aside><section class="dsw-main"></section></div>`).appendTo(page.main);
		this.$nav = this.$root.find(".dsw-nav");
		this.$main = this.$root.find(".dsw-main");
		this.nav_ready = this.load_nav();
	}

	esc(s) { return frappe.utils.escape_html(String(s ?? "")); }
	money(v) { return v === null || v === undefined ? "-" : format_currency(v, frappe.defaults.get_default("currency") || "INR"); }
	chip(text, kind) { return `<span class="dsw-chip ${kind || this.kind(text)}">${this.esc(text)}</span>`; }
	kind(s) {
		s = String(s || "");
		if (/Verified|Approved|Accepted|Disbursed|Paid|Received|Executed|Closed|Invoiced|Confirmed|Sanctioned|Active/.test(s)) return "ok";
		if (/Rejected|Cancelled|Failed|Withdrawn|Expired|Disputed/.test(s)) return "bad";
		if (/Pending|Query|Hold|Draft|Partially|Review|Uploaded|Requested|Under/.test(s)) return "warn";
		return "info";
	}
	loading() { this.$main.html(`<div class="dsw-empty">${__("Loading...")}</div>`); }

	async load_nav() {
		const nav = await frappe.xcall(WB + "get_navigation");
		this.$nav.html(`<div class="dsw-user">${this.esc(nav.full_name)}</div>` + nav.groups.map((g) => `<div class="dsw-g"><div class="dsw-gt">${this.esc(g.name)}</div>${g.items.map((i, n) =>
			`<a data-r='${this.esc(JSON.stringify(i.route))}'>${this.esc(i.label)}</a>${i.new_route ? `<a class="dsw-plus" title="${__("New")}" data-r='${this.esc(JSON.stringify(i.new_route))}'>+</a>` : ""}`).join("")}</div>`).join(""));
		this.$nav.find("a").on("click", (e) => frappe.set_route(...JSON.parse($(e.currentTarget).attr("data-r"))));
	}

	async route() {
		await this.nav_ready;
		const r = frappe.get_route();
		const view = r[1] || "home";
		this.loading();
		try {
			if (view === "application" && r[2]) await this.application(r[2]);
			else if (view === "new-application") await this.wizard(r[2]);
			else if (view === "accounts") await this.accounts();
			else await this.home();
		} catch (e) {
			this.$main.html(`<div class="dsw-empty">${__("This screen could not be loaded. You may not have access to this record.")}</div>`);
		}
	}

	// ------------------------------------------------------------------ home
	async home() {
		const nav = await frappe.xcall(WB + "get_navigation");
		const has = (l) => nav.groups.some((g) => g.items.some((i) => i.label === l));
		const tile = (label, sub, route, icon) => `<a class="dsw-tile" data-r='${this.esc(JSON.stringify(route))}'><b>${icon} ${this.esc(label)}</b><span>${this.esc(sub)}</span></a>`;
		const t = [];
		if (has("Dashboards")) t.push(tile(__("My Dashboards"), __("KPIs and charts for your roles"), ["dsa-dashboard"], "&#9638;"));
		if (has("New Application (guided)")) t.push(tile(__("New Loan Application"), __("Guided, saves as a draft you can resume"), ["dsa-workbench", "new-application"], "&#10133;"));
		if (has("All Applications")) t.push(tile(__("Loan Applications"), __("Open any case for the 360 view"), ["List", "DSA Loan Application"], "&#128193;"));
		if (has("Leads")) t.push(tile(__("Leads"), __("Qualify, follow up, convert"), ["List", "CRM Lead"], "&#128222;"));
		if (has("Lender Submissions")) t.push(tile(__("Lender Submissions"), __("Queries, sanctions, agreements"), ["List", "DSA Application Bank Link"], "&#127970;"));
		if (has("Accounts Console")) t.push(tile(__("Accounts Console"), __("Mapping check and accounting audit"), ["dsa-workbench", "accounts"], "&#129534;"));
		this.$main.html(`<h3 class="dsw-h">${__("Welcome")}, ${this.esc(nav.full_name)}</h3><p class="dsw-sub">${__("Menus show only what your roles allow; the server enforces access on every action.")}</p><div class="dsw-tiles">${t.join("")}</div>
			<div class="dsw-open"><label>${__("Open application")}</label><input class="dsw-in" placeholder="DSA-APP-2026-00001"><button class="btn btn-sm btn-default">${__("Open")}</button></div>`);
		this.$main.find(".dsw-tile").on("click", (e) => frappe.set_route(...JSON.parse($(e.currentTarget).attr("data-r"))));
		this.$main.find(".dsw-open button").on("click", () => { const v = this.$main.find(".dsw-in").val().trim(); if (v) frappe.set_route("dsa-workbench", "application", v); });
	}

	// ------------------------------------------------------------------ application 360
	async application(name) {
		const d = await frappe.xcall(WB + "get_application_360", { name });
		this.d = d;
		const s = d.summary;
		const steps = d.tracker.stages.map((x) => `<li class="${x.state}"><i></i><span>${this.esc(x.stage)}</span></li>`).join("");
		const acts = d.actions.map((a) => `<button class="btn btn-sm ${a.style === "primary" ? "btn-primary" : a.style === "danger" ? "btn-danger" : "btn-default"}" data-act="${a.key}">${this.esc(a.label)}</button>`).join(" ");
		this.$main.html(`
			<div class="dsw-bar"><div><h3 class="dsw-h">${this.esc(d.name)} ${this.chip(d.status)}${d.tracker.flag ? " " + this.chip(d.tracker.flag, "bad") : ""}</h3>
				<div class="dsw-sub">${this.esc(s.customer_name || "")} &middot; ${this.esc(s.loan_product_title || s.loan_product || "")} &middot; ${this.money(s.requested_amount)} / ${this.esc(s.tenure_months)} ${__("months")}</div></div>
				<div class="dsw-acts">${acts} <button class="btn btn-sm btn-default" data-act="full">${__("Open full record")}</button></div></div>
			<ol class="dsw-steps">${steps}</ol>
			<div class="dsw-tabs">${["overview", "documents", "lenders", "money", "commission", "timeline"].map((t, i) => `<a data-t="${t}" class="${i ? "" : "on"}">${{ overview: __("Overview"), documents: __("Documents"), lenders: __("Lender Submissions"), money: __("Sanction & Disbursement"), commission: __("Commission"), timeline: __("Timeline") }[t]}</a>`).join("")}</div>
			<div class="dsw-pane"></div>`);
		this.$main.find(".dsw-tabs a").on("click", (e) => { this.$main.find(".dsw-tabs a").removeClass("on"); $(e.currentTarget).addClass("on"); this.pane($(e.currentTarget).data("t")); });
		this.$main.find("[data-act]").on("click", (e) => this.act($(e.currentTarget).data("act")));
		this.pane("overview");
	}

	table(cols, rows, empty) {
		if (!rows.length) return `<div class="dsw-empty">${this.esc(empty || __("Nothing to show"))}</div>`;
		return `<div class="dsw-scroll"><table class="dsw-t"><thead><tr>${cols.map((c) => `<th>${this.esc(c[0])}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td>${c[1](r)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
	}
	denied() { return `<div class="dsw-empty">${__("You do not have access to this section.")}</div>`; }
	link(dt, n) { return `<a href="/app/${frappe.router.slug(dt)}/${encodeURIComponent(n)}">${this.esc(n)}</a>`; }

	pane(t) {
		const d = this.d, s = d.summary, $p = this.$main.find(".dsw-pane");
		const kv = (k, v) => `<div class="dsw-kv"><label>${this.esc(k)}</label><div>${v === null || v === undefined || v === "" ? "-" : v}</div></div>`;
		if (t === "overview") {
			$p.html(`<div class="dsw-grid">
				<div class="dsw-card"><div class="dsw-ct">${__("Loan requirement")}${d.can_edit_draft ? ` <a class="dsw-edit" data-e="loan">${__("Edit")}</a>` : ""}</div>${kv(__("Product"), this.esc(s.loan_product_title || s.loan_product))}${kv(__("Requested"), this.money(s.requested_amount))}${kv(__("Tenure"), this.esc(s.tenure_months) + " " + __("months"))}${kv(__("Purpose"), this.esc(s.purpose))}${kv(__("Property"), this.esc([s.property_city, s.property_state].filter(Boolean).join(", ")) + (s.property_value ? " &middot; " + this.money(s.property_value) : ""))}</div>
				<div class="dsw-card"><div class="dsw-ct">${__("Ownership & assignment")}</div>${kv(__("Business model"), this.esc(s.business_model))}${kv(__("Business owner"), this.esc(s.business_owner_title))}${kv(__("Operator"), this.esc(s.operating_entity_title))}${kv(__("Assigned to"), this.esc(s.assigned_employee))}${kv(__("Unit"), this.esc(s.assigned_unit))}${kv(__("Agent"), this.esc(s.dsa_agent_title || s.dsa_agent))}${kv(__("Lead source"), this.esc(s.lead_source))}${kv(__("Internal approval"), this.chip(s.internal_approval))}</div>
				<div class="dsw-card"><div class="dsw-ct">${__("Progress")}</div>${kv(__("Pending mandatory documents"), this.esc(s.pending_documents))}${kv(__("Lenders"), this.esc(s.lender_summary || "-"))}${kv(__("Accepted sanctions"), this.money(s.sanctioned_amount))}${kv(__("Disbursed"), this.money(s.disbursed_amount))}</div></div>
				<div class="dsw-card"><div class="dsw-ct">${__("Applicant, co-applicants and guarantors")}${d.can_edit_draft ? ` <a class="dsw-edit" data-e="applicant">${__("Edit applicant")}</a>` : ""}</div>${this.table([[__("Role"), (r) => this.esc(r.role)], [__("Name"), (r) => this.esc(r.name)], [__("Employment"), (r) => this.esc(r.employment || "-")],
				[__("City"), (r) => this.esc(r.city || "-")], [__("PAN"), (r) => (r.sensitive_visible ? this.esc(r.pan || "-") : `<span class="dsw-mut">${__("restricted")}</span>`)], [__("Income"), (r) => (r.income === null || r.income === undefined ? `<span class="dsw-mut">${__("restricted")}</span>` : this.money(r.income))]], d.parties)}</div>`);
			$p.find(".dsw-edit").on("click", (e) => this.edit_draft($(e.currentTarget).data("e")));
		} else if (t === "documents") {
			const doc = d.documents;
			const part = (title, dt, rows, kind) => `<div class="dsw-card"><div class="dsw-ct">${title}</div>${this.table([[__("Document"), (r) => this.esc(r.document_type_title || r.document_type) + (r.is_mandatory ? " *" : "")], [__("For"), (r) => this.esc((r.party_role || "") + (r.party_name ? ": " + r.party_name : ""))],
				...(kind === "lender" ? [[__("Lender"), (r) => this.esc(r.lender_title || r.lender)]] : []), [__("Status"), (r) => this.chip(r.status) + (r.rejection_reason ? `<div class="dsw-mut">${this.esc(r.rejection_reason)}</div>` : "") + (kind === "lender" && r.attempt_no > 1 ? ` <span class="dsw-mut">#${r.attempt_no}</span>` : "")],
				[__("File"), (r) => (r.file ? `<a href="${this.esc(r.file)}" target="_blank">${__("View")}</a>` : "-")],
				["", (r) => (["Pending", "Rejected"].includes(r.status) ? `<button class="btn btn-xs btn-default" data-up="${dt}|${r.name}">${r.status === "Rejected" ? __("Replace") : __("Upload")}</button>` : "") + (["Uploaded", "Under Verification"].includes(r.status) ? ` <button class="btn btn-xs btn-primary" data-ver="${kind}|${r.name}">${__("Verify")}</button>` : "")]], rows, __("No documents"))}</div>`;
			$p.html((doc.denied ? this.denied() : part(__("Application documents"), "DSA Loan Document", doc.rows, "application")) + (d.lender_documents.denied ? "" : part(__("Lender-specific requirements"), "DSA Lender Submission Document", d.lender_documents.rows, "lender")));
			$p.find("[data-up]").on("click", (e) => this.upload(...$(e.currentTarget).attr("data-up").split("|")));
			$p.find("[data-ver]").on("click", (e) => this.verify(...$(e.currentTarget).attr("data-ver").split("|")));
		} else if (t === "lenders") {
			const L = d.lender_submissions;
			$p.html(L.length ? L.map((l) => `<div class="dsw-card"><div class="dsw-ct">${this.link("DSA Application Bank Link", l.name)} &middot; ${this.esc(l.lender_title || l.lender)} ${this.chip(l.status)}</div>
				<div class="dsw-grid3">${[[__("Scheme"), l.scheme_name], [__("Branch"), l.lender_branch], [__("External ref"), l.lender_reference], [__("Requested"), this.money(l.requested_amount)], [__("Sanctioned"), this.money(l.sanctioned_amount)], [__("Disbursed"), this.money(l.total_disbursed)], [__("Pending lender docs"), l.pending_lender_documents], [__("Agreement"), l.agreement_status], [__("Disbursement"), l.disbursement_status]].map(([k, v]) => `<div class="dsw-kv"><label>${this.esc(k)}</label><div>${v === null || v === undefined || v === "" ? "-" : (typeof v === "string" && v.startsWith("<") ? v : this.esc(v))}</div></div>`).join("")}</div>
				${l.rejection_reason ? `<div class="dsw-note">${this.esc(l.rejection_reason)}</div>` : ""}
				${l.queries.length ? `<div class="dsw-ct2">${__("Queries")}</div>${l.queries.map((q) => `<div class="dsw-q">${this.chip(q.status)} ${this.esc(q.query)}${q.response ? `<div class="dsw-mut">${__("Response")}: ${this.esc(q.response)}</div>` : ""}${q.status === "Open" ? ` <button class="btn btn-xs btn-default" data-lk="${l.name}|respond_query|${q.row}">${__("Respond")}</button>` : ""}</div>`).join("")}` : ""}
				<div class="dsw-acts">${l.actions.map((a) => `<button class="btn btn-xs btn-default" data-lk="${l.name}|${a}|${l.sanction || ""}|${l.agreement || ""}">${this.esc({ submit_to_lender: __("Submit to lender"), raise_query: __("Raise query"), mark_under_review: __("Mark under review"), record_rejection: __("Record rejection"), withdraw: __("Withdraw"), new_sanction: __("Record sanction"), new_agreement: __("Create agreement"), open_agreement: __("Open agreement"), new_disbursement: __("Request disbursement"), respond_query: __("Respond") }[a] || a)}</button>`).join(" ")}</div></div>`).join("") : `<div class="dsw-empty">${__("No lender submissions yet")}</div>`);
			$p.find("[data-lk]").on("click", (e) => this.lender_action(...$(e.currentTarget).attr("data-lk").split("|")));
		} else if (t === "money") {
			const sec = (title, o, cols, dt) => `<div class="dsw-card"><div class="dsw-ct">${title}</div>${o.denied ? this.denied() : this.table(cols, o.rows, __("None yet"))}</div>`;
			$p.html(sec(__("Sanctions"), d.sanctions, [[__("Sanction"), (r) => this.link("DSA Loan Sanction", r.name)], [__("Lender"), (r) => this.esc(r.lender_title || r.lender)], [__("Status"), (r) => this.chip(r.status)], [__("Amount"), (r) => this.money(r.sanctioned_amount)], [__("Rate %"), (r) => this.esc(r.interest_rate)], [__("EMI"), (r) => this.money(r.emi)], [__("Valid till"), (r) => this.esc(r.valid_till || "-")], [__("Disbursed"), (r) => this.money(r.disbursed_amount)], [__("Pending"), (r) => this.money(r.pending_amount)]])
				+ sec(__("Agreements"), d.agreements, [[__("Agreement"), (r) => this.link("DSA Loan Agreement", r.name)], [__("Lender"), (r) => this.esc(r.lender_title || r.lender)], [__("Status"), (r) => this.chip(r.status)], [__("Number"), (r) => this.esc(r.agreement_number || "-")], [__("Date"), (r) => this.esc(r.agreement_date || "-")]])
				+ sec(__("Disbursement tranches"), d.disbursements, [[__("Disbursement"), (r) => this.link("DSA Loan Disbursement", r.name)], [__("Lender"), (r) => this.esc(r.lender_title || r.lender)], [__("Tranche"), (r) => this.esc(r.tranche_no || "-")], [__("Amount"), (r) => this.money(r.amount)], [__("Date"), (r) => this.esc(r.disbursement_date || "-")], [__("UTR"), (r) => this.esc(r.utr_number || "-")], [__("Status"), (r) => this.chip(r.status)], [__("Reconciled"), (r) => (r.reconciled ? this.chip(__("Yes"), "ok") : "-")]]));
		} else if (t === "commission") {
			const c = d.commissions;
			$p.html(`<div class="dsw-card"><div class="dsw-ct">${__("Commission calculations")}</div>${c.denied ? this.denied() : this.table([[__("Commission"), (r) => this.link("DSA Commission", r.name)], [__("Lender"), (r) => this.esc(r.lender_title || r.lender)], [__("Status"), (r) => this.chip(r.status)], [__("Disbursed"), (r) => this.money(r.disbursed_amount)], [__("Gross"), (r) => this.money(r.gross_commission)], [__("Invoice total"), (r) => this.money(r.invoice_total)], [__("Received"), (r) => this.money(r.received_amount)], [__("Outstanding"), (r) => this.money(r.outstanding_amount)], [__("Sales invoice"), (r) => (r.sales_invoice ? this.link("Sales Invoice", r.sales_invoice) : "-")]], c.rows, __("No commission has been calculated yet"))}</div>`);
		} else if (t === "timeline") {
			const T = d.timeline;
			$p.html(`<div class="dsw-grid"><div class="dsw-card"><div class="dsw-ct">${__("Stage history")}</div>${this.table([[__("When"), (r) => this.esc(r.when)], [__("Stage"), (r) => this.esc((r.from ? r.from + " -> " : "") + r.stage)], [__("By"), (r) => this.esc(r.by)], [__("Remarks"), (r) => this.esc(r.remarks || "")]], T.status.slice().reverse(), __("No history"))}</div>
				<div class="dsw-card"><div class="dsw-ct">${__("Field changes (audit)")}</div>${this.table([[__("When"), (r) => this.esc(r.when)], [__("By"), (r) => this.esc(r.who)], [__("Change"), (r) => this.esc(r.text)]], T.changes, __("No changes recorded"))}</div></div>
				<div class="dsw-card"><div class="dsw-ct">${__("Comments")}</div>${this.table([[__("When"), (r) => this.esc(r.creation)], [__("By"), (r) => this.esc(r.owner)], [__("Comment"), (r) => this.esc($("<div>").html(r.content || "").text())]], T.comments, __("No comments"))}</div>`);
		}
	}

	// ------------------------------------------------------------------ actions
	async call(method, args, ok) {
		try {
			const r = await frappe.xcall(WB + method, args);
			if (ok) frappe.show_alert({ message: ok, indicator: "green" });
			return r;
		} catch (e) { throw e; }
	}
	refresh() { return this.application(this.d.name); }

	act(a) {
		const n = this.d.name;
		const go = async (fn) => { try { await fn(); await this.refresh(); } catch (e) { /* server message already shown by frappe */ } };
		if (a === "full") return frappe.set_route("Form", "DSA Loan Application", n);
		if (a === "start_processing") return go(() => this.call("application_action", { name: n, action: a }, __("Processing started")));
		if (a === "generate_checklist") return go(() => this.call("application_action", { name: n, action: a }, __("Checklist refreshed")));
		if (a === "new_bureau_request") return frappe.new_doc("DSA Credit Bureau Request", { application: n });
		if (a === "new_risk_assessment") return frappe.new_doc("DSA Risk Assessment", { application: n });
		if (a === "new_lender_submission") return frappe.new_doc("DSA Application Bank Link", { application: n });
		if (a === "close") return frappe.confirm(__("Close this application? Commission must be fully settled."), () => go(() => this.call("application_action", { name: n, action: "close" }, __("Closed"))));
		if (a === "reopen_risk") return frappe.prompt([{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }], (v) => go(() => this.call("application_action", { name: n, action: a, reason: v.reason })), __("Re-open Risk Assessment"));
		if (["hold", "cancel"].includes(a)) return frappe.prompt([{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }], (v) => frappe.confirm(a === "cancel" ? __("Cancel this application? This cannot be undone.") : __("Put this application on hold?"), () => go(() => this.call("application_action", { name: n, action: a, reason: v.reason }, __("Status updated")))), a === "cancel" ? __("Cancel application") : __("Put on hold"));
		if (a === "resume") return go(() => this.call("application_action", { name: n, action: a }, __("Application resumed")));
	}

	upload(dt, name) {
		new frappe.ui.FileUploader({ doctype: dt, docname: name, folder: "Home/Attachments", restrictions: { allowed_file_types: [".pdf", ".jpg", ".jpeg", ".png"] }, make_attachments_public: false,
			on_success: async (file) => {
				try { const r = await this.call("attach_document_file", { doctype: dt, name, file_url: file.file_url }, __("File attached")); await this.refresh(); this.$main.find('.dsw-tabs a[data-t="documents"]').click(); }
				catch (e) { /* message shown */ }
			} });
	}

	verify(kind, name) {
		const d = new frappe.ui.Dialog({ title: __("Verify document"), fields: [{ fieldname: "result", label: __("Result"), fieldtype: "Select", options: "Verified\nRejected\nDiscrepancy Found", reqd: 1, default: "Verified" }, { fieldname: "remarks", label: __("Remarks"), fieldtype: "Small Text" }],
			primary_action_label: __("Save verification"), primary_action: async (v) => { d.hide(); try { await this.call("verify_document", { kind, name, result: v.result, remarks: v.remarks }, __("Verification recorded")); await this.refresh(); this.$main.find('.dsw-tabs a[data-t="documents"]').click(); } catch (e) {} } });
		d.show();
	}

	lender_action(link, action, a1, a2) {
		const done = async (args, msg) => { try { await this.call("link_action", { link, ...args }, msg); await this.refresh(); this.$main.find('.dsw-tabs a[data-t="lenders"]').click(); } catch (e) {} };
		if (action === "new_sanction") return frappe.new_doc("DSA Loan Sanction", { bank_link: link });
		if (action === "new_agreement") return frappe.new_doc("DSA Loan Agreement", { sanction: a1 });
		if (action === "open_agreement") return frappe.set_route("Form", "DSA Loan Agreement", a2);
		if (action === "new_disbursement") return frappe.new_doc("DSA Loan Disbursement", { sanction: a1 });
		if (action === "submit_to_lender") return frappe.prompt([{ fieldname: "lender_reference", fieldtype: "Data", label: __("External lender application no") }], (v) => done({ action, lender_reference: v.lender_reference }, __("Submitted")), __("Submit to lender"));
		if (action === "raise_query") return frappe.prompt([{ fieldname: "query", fieldtype: "Small Text", label: __("Query"), reqd: 1 }], (v) => done({ action, query: v.query }, __("Query recorded")), __("Raise query"));
		if (action === "respond_query") return frappe.prompt([{ fieldname: "response", fieldtype: "Small Text", label: __("Response"), reqd: 1 }], (v) => done({ action, row_name: a1, response: v.response }, __("Response saved")), __("Respond to query"));
		if (action === "mark_under_review") return done({ action }, __("Updated"));
		if (["record_rejection", "withdraw"].includes(action)) return frappe.prompt([{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: action === "record_rejection" }], (v) => frappe.confirm(__("Confirm?"), () => done({ action, reason: v.reason }, __("Updated"))), action === "withdraw" ? __("Withdraw submission") : __("Record rejection"));
	}

	edit_draft(section) {
		const d = this.d;
		const loan = [{ fieldname: "loan_product", label: __("Loan Product"), fieldtype: "Link", options: "DSA Loan Product", reqd: 1, default: d.summary.loan_product }, { fieldname: "requested_amount", label: __("Requested Amount"), fieldtype: "Currency", reqd: 1, default: d.summary.requested_amount },
			{ fieldname: "tenure_months", label: __("Tenure (months)"), fieldtype: "Int", reqd: 1, default: d.summary.tenure_months }, { fieldname: "purpose", label: __("Purpose"), fieldtype: "Data", default: d.summary.purpose }, { fieldname: "property_value", label: __("Property Value"), fieldtype: "Currency", default: d.summary.property_value },
			{ fieldname: "property_city", label: __("Property City"), fieldtype: "Data", default: d.summary.property_city }, { fieldname: "property_state", label: __("Property State"), fieldtype: "Data", default: d.summary.property_state }];
		const app = this.party_fields();
		const dlg = new frappe.ui.Dialog({ title: section === "loan" ? __("Edit loan requirement") : __("Edit applicant details"), fields: section === "loan" ? loan : app, primary_action_label: __("Save draft"),
			primary_action: async (v) => { dlg.hide(); try { await this.call("update_application_draft", { name: d.name, section, data: v }, __("Draft saved")); await this.refresh(); } catch (e) {} } });
		dlg.show();
	}

	party_fields(defaults = {}) {
		return [{ fieldname: "date_of_birth", label: __("Date of Birth"), fieldtype: "Date" }, { fieldname: "employment_type", label: __("Employment Type"), fieldtype: "Select", options: "\nSalaried\nSelf Employed Professional\nSelf Employed Business\nRetired\nOther" },
			{ fieldname: "employer_name", label: __("Employer / Business"), fieldtype: "Data" }, { fieldname: "employment_years", label: __("Years in Employment"), fieldtype: "Float" }, { fieldname: "monthly_income", label: __("Monthly Income"), fieldtype: "Currency" },
			{ fieldname: "existing_monthly_emi", label: __("Existing Monthly EMI"), fieldtype: "Currency" }, { fieldname: "pan_number", label: __("PAN"), fieldtype: "Data" }, { fieldname: "aadhaar_last4", label: __("Aadhaar (last 4 digits only)"), fieldtype: "Data" },
			{ fieldname: "residential_address", label: __("Address"), fieldtype: "Small Text" }, { fieldname: "city", label: __("City"), fieldtype: "Data" }, { fieldname: "state", label: __("State"), fieldtype: "Data" }, { fieldname: "pincode", label: __("Pincode"), fieldtype: "Data" }];
	}

	// ------------------------------------------------------------------ guided new application (saves as Draft; resumable from the 360 view)
	async wizard() {
		const [products, units] = await Promise.all([frappe.xcall(WB + "get_loan_products"), frappe.xcall(WB + "get_my_units")]);
		this.w = { step: 0, data: { customer: {}, loan: {}, applicant: {}, co_applicants: [], guarantors: [], unit: units.default }, key: frappe.utils.get_random(14), products, units };
		const steps = [__("Customer"), __("Loan requirement"), __("Applicant"), __("Co-applicants & guarantors"), __("Review")];
		this.$main.html(`<h3 class="dsw-h">${__("New Loan Application")}</h3><p class="dsw-sub">${__("Saved as a Draft you can resume. Amounts such as EMI, FOIR and commission are calculated by the system later; you only enter facts.")}</p>
			<ol class="dsw-steps small">${steps.map((s, i) => `<li data-i="${i}"><i></i><span>${s}</span></li>`).join("")}</ol><div class="dsw-card dsw-wz"></div><div class="dsw-acts dsw-wz-nav"></div>`);
		this.wz_render();
	}

	wz_fields(step) {
		const w = this.w, d = w.data;
		if (step === 0) return [{ fieldname: "full_name", label: __("Customer Name"), fieldtype: "Data", reqd: 1, default: d.customer.full_name }, { fieldname: "mobile_no", label: __("Mobile"), fieldtype: "Data", options: "Phone", default: d.customer.mobile_no },
			{ fieldname: "email_id", label: __("Email"), fieldtype: "Data", options: "Email", default: d.customer.email_id }, { fieldname: "pan_number", label: __("PAN"), fieldtype: "Data", default: d.customer.pan_number },
			...(w.units.units.length > 1 ? [{ fieldname: "assigned_unit", label: __("Branch / Unit"), fieldtype: "Select", options: w.units.units.map(u => ({value: u.name, label: this.esc(u.unit_name || u.name)})), default: d.unit, reqd: 1 }] : []),
			{ fieldname: "crm_lead", label: __("From CRM Lead (optional)"), fieldtype: "Link", options: "CRM Lead", default: d.crm_lead }];
		if (step === 1) return [{ fieldname: "loan_product", label: __("Loan Product"), fieldtype: "Select", options: ["", ...w.products.map(p => ({value: p.name, label: this.esc(p.product_name || p.name)}))], reqd: 1, default: d.loan.loan_product, onchange: () => this.wz_hint() },
			{ fieldname: "hint", fieldtype: "HTML" }, { fieldname: "requested_amount", label: __("Requested Amount"), fieldtype: "Currency", reqd: 1, default: d.loan.requested_amount }, { fieldname: "tenure_months", label: __("Tenure (months)"), fieldtype: "Int", reqd: 1, default: d.loan.tenure_months },
			{ fieldname: "purpose", label: __("Purpose"), fieldtype: "Data", default: d.loan.purpose }, { fieldname: "property_value", label: __("Property Value"), fieldtype: "Currency", default: d.loan.property_value },
			{ fieldname: "property_city", label: __("Property City"), fieldtype: "Data", default: d.loan.property_city }, { fieldname: "property_state", label: __("Property State"), fieldtype: "Data", default: d.loan.property_state }, { fieldname: "property_pincode", label: __("Property Pincode"), fieldtype: "Data", default: d.loan.property_pincode }];
		if (step === 2) return this.party_fields().map((f) => ({ ...f, default: d.applicant[f.fieldname] }));
		return [];
	}

	wz_hint() {
		const v = this.fg && this.fg.get_value("loan_product"); const p = this.w.products.find((x) => x.name === v);
		this.fg && this.fg.get_field("hint") && this.fg.get_field("hint").$wrapper.html(p ? `<div class="dsw-note">${__("Limits")}: ${this.money(p.min_loan_amount)} - ${this.money(p.max_loan_amount)}, ${p.min_tenure_months}-${p.max_tenure_months} ${__("months")}</div>` : "");
	}

	wz_render() {
		const w = this.w, $c = this.$main.find(".dsw-wz"), $n = this.$main.find(".dsw-wz-nav");
		this.$main.find(".dsw-steps li").each((i, el) => $(el).toggleClass("current", i === w.step).toggleClass("done", i < w.step));
		$n.empty(); this.fg = null;
		if (w.step <= 2) {
			$c.empty();
			this.fg = new frappe.ui.FieldGroup({ fields: this.wz_fields(w.step), body: $c[0] }); this.fg.make();
			if (w.step === 1) this.wz_hint();
			if (w.step === 0) $c.append(`<div class="dsw-acts"><button class="btn btn-xs btn-default dsw-dup">${__("Check for existing customer")}</button><span class="dsw-dupres dsw-mut"></span></div>`);
			$c.find(".dsw-dup").on("click", async () => { const v = this.fg.get_values(true) || {}; const r = await this.call("check_duplicate", { mobile_no: v.mobile_no, pan_number: v.pan_number, email_id: v.email_id });
				$c.find(".dsw-dupres").text(r.duplicates.length ? __("Existing customer in your organisation: {0}. The application will be linked to it.", [r.duplicates[0].customer]) : r.exists_in_other_organization ? __("This customer already exists in another organisation. You cannot proceed.") : __("No existing customer found.")); });
		} else if (w.step === 3) {
			const rows = (key) => (w.data[key].length ? w.data[key].map((r, i) => `<div class="dsw-q">${this.esc(r.full_name)} (${this.esc(r.relationship || "")}) <a data-rm="${key}|${i}">${__("remove")}</a></div>`).join("") : `<div class="dsw-mut">${__("None added")}</div>`);
			$c.html(`<div class="dsw-ct">${__("Co-applicants")} <a data-add="co_applicants">${__("+ Add")}</a></div>${rows("co_applicants")}<div class="dsw-ct2">${__("Guarantors")} <a data-add="guarantors">${__("+ Add")}</a></div>${rows("guarantors")}`);
			$c.find("[data-add]").on("click", (e) => this.wz_add_party($(e.currentTarget).data("add")));
			$c.find("[data-rm]").on("click", (e) => { const [k, i] = $(e.currentTarget).attr("data-rm").split("|"); w.data[k].splice(+i, 1); this.wz_render(); });
		} else {
			const d = w.data;
			$c.html(`<div class="dsw-ct">${__("Review")}</div><div class="dsw-grid3">${[[__("Customer"), d.customer.full_name], [__("Mobile"), d.customer.mobile_no], [__("Product"), this.esc(w.products.find(p => p.name === d.loan.loan_product)?.product_name || d.loan.loan_product)], [__("Amount"), this.money(d.loan.requested_amount)], [__("Tenure"), d.loan.tenure_months], [__("Unit"), this.esc(w.units.units.find(u => u.name === d.unit)?.unit_name || d.unit)], [__("Co-applicants"), d.co_applicants.length], [__("Guarantors"), d.guarantors.length]].map(([k, v]) => `<div class="dsw-kv"><label>${this.esc(k)}</label><div>${v === undefined || v === null || v === "" ? "-" : (typeof v === "string" && v.startsWith("<") ? v : this.esc(v))}</div></div>`).join("")}</div>
				<p class="dsw-sub">${__("Saving creates a Draft application. Documents, credit assessment and lender submission follow from its 360 view.")}</p>`);
		}
		$n.html(`${w.step ? `<button class="btn btn-default dsw-back">${__("Back")}</button>` : ""}${w.step < 4 ? `<button class="btn btn-primary dsw-next">${__("Next")}</button>` : `<button class="btn btn-primary dsw-save">${__("Save as Draft")}</button>`}`);
		$n.find(".dsw-back").on("click", () => { this.wz_collect(false); w.step--; this.wz_render(); });
		$n.find(".dsw-next").on("click", () => { if (this.wz_collect(true)) { w.step++; this.wz_render(); } });
		$n.find(".dsw-save").on("click", () => this.wz_save());
	}

	wz_collect(validate) {
		const w = this.w;
		if (!this.fg) return true;
		const v = this.fg.get_values(!validate);
		if (!v) return false;
		if (w.step === 0) { const { assigned_unit, crm_lead, ...cust } = v; w.data.customer = cust; if (assigned_unit) w.data.unit = assigned_unit; w.data.crm_lead = crm_lead; }
		if (w.step === 1) { const { hint, ...loan } = v; w.data.loan = loan; }
		if (w.step === 2) w.data.applicant = v;
		return true;
	}

	wz_add_party(key) {
		const dlg = new frappe.ui.Dialog({ title: key === "guarantors" ? __("Add guarantor") : __("Add co-applicant"), fields: [{ fieldname: "full_name", label: __("Name"), fieldtype: "Data", reqd: 1 }, { fieldname: "relationship", label: __("Relationship"), fieldtype: "Data" }, ...this.party_fields()],
			primary_action_label: __("Add"), primary_action: (v) => { this.w.data[key].push(v); dlg.hide(); this.wz_render(); } });
		dlg.show();
	}

	async wz_save() {
		const w = this.w, d = w.data;
		const $b = this.$main.find(".dsw-save").prop("disabled", true);
		try {
			const r = await this.call("create_application", { payload: { customer: d.customer, loan: d.loan, applicant: d.applicant, co_applicants: d.co_applicants, guarantors: d.guarantors, assigned_unit: d.unit, crm_lead: d.crm_lead || null }, idempotency_key: w.key },
				__("Draft application saved"));
			frappe.set_route("dsa-workbench", "application", r.name);
		} catch (e) { $b.prop("disabled", false); }
	}

	// ------------------------------------------------------------------ accounts console
	async accounts() {
		const map = await frappe.xcall(AU + "accounting_mapping_status").catch(() => null);
		if (!map) { this.$main.html(this.denied()); return; }
		const card = (m) => `<div class="dsw-card"><div class="dsw-ct">${this.esc(m.company || "")}</div>${m.errors.length ? m.errors.map((e) => `<div class="dsw-note bad">${this.esc(e)}</div>`).join("") : `<div class="dsw-note ok">${__("Configured accounts pass validation.")}</div>`}
			<div class="dsw-ct2">${__("Mapped")}</div>${Object.entries(m.mapped).map(([k, v]) => `<div class="dsw-kv"><label>${this.esc(frappe.unscrub(k))}</label><div>${this.esc(v)}</div></div>`).join("") || `<div class="dsw-mut">${__("None")}</div>`}
			<div class="dsw-ct2">${__("Not mapped yet (candidates are suggestions only)")}</div>${m.missing.map((k) => `<div class="dsw-kv"><label>${this.esc(frappe.unscrub(k))}</label><div class="dsw-mut">${(m.candidates[k] || []).map((x) => this.esc(x)).join(", ") || __("no matching account found")}</div></div>`).join("")}</div>`;
		this.$main.html(`<div class="dsw-bar"><div><h3 class="dsw-h">${__("Accounts Console")}</h3><div class="dsw-sub">${__("ERPNext is the accounting source of truth. This checks that DSA records and ERPNext agree.")}</div></div>
			<div class="dsw-acts"><button class="btn btn-sm btn-primary dsw-run">${__("Run accounting audit")}</button><a class="btn btn-sm btn-default" href="/app/dsa-settings">${__("DSA Settings")}</a><a class="btn btn-sm btn-default" href="/app/query-report/DSA Commission Reconciliation">${__("Reconciliation report")}</a></div></div>
			<div class="dsw-audit"></div><h4 class="dsw-h2">${__("Account mapping")}</h4><div class="dsw-grid">${map.map(card).join("")}</div>`);
		this.$main.find(".dsw-run").on("click", async () => {
			const $a = this.$main.find(".dsw-audit").html(`<div class="dsw-empty">${__("Auditing...")}</div>`);
			const r = await frappe.xcall(AU + "accounting_audit");
			$a.html(`<div class="dsw-card"><div class="dsw-ct">${__("Audit result")} ${r.issue_count ? this.chip(__("{0} issue(s)", [r.issue_count]), "bad") : this.chip(__("No issues found"), "ok")}</div>
				<div class="dsw-mut">${Object.entries(r.scanned).map(([k, v]) => `${frappe.unscrub(k)}: ${v}`).join(" &middot; ")}</div>${this.table([[__("Check"), (x) => this.esc(x.check)], [__("Record"), (x) => this.esc(x.doctype + " " + x.name)], [__("Detail"), (x) => this.esc(x.detail)]], r.issues, __("All scanned vouchers reconcile."))}</div>`);
		});
	}

	inject_css() {
		if ($("#dsw-css").length) return;
		$(`<style id="dsw-css">
		.dsw{display:flex;gap:18px;align-items:flex-start}.dsw-nav{flex:0 0 220px;position:sticky;top:70px;max-height:calc(100vh - 90px);overflow:auto;background:var(--card-bg);border:1px solid var(--border-color);border-radius:10px;padding:10px 0}
		.dsw-user{padding:6px 16px 10px;font-weight:600;border-bottom:1px solid var(--border-color);margin-bottom:6px}.dsw-gt{padding:8px 16px 2px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--text-muted)}
		.dsw-nav a{display:inline-block;width:calc(100% - 34px);padding:5px 16px;cursor:pointer;color:var(--text-color);font-size:13px}.dsw-nav a:hover{background:var(--control-bg)}.dsw-nav a.dsw-plus{width:24px;padding:3px 0;text-align:center;color:var(--primary);font-weight:700}
		.dsw-main{flex:1;min-width:0}.dsw-h{margin:0 0 4px;font-weight:600}.dsw-h2{margin:18px 0 8px}.dsw-sub{color:var(--text-muted);margin-bottom:12px;font-size:13px}.dsw-bar{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start;margin-bottom:8px}
		.dsw-acts{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.dsw-tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:12px;margin:12px 0}
		.dsw-tile{cursor:pointer;display:block;background:var(--card-bg);border:1px solid var(--border-color);border-radius:10px;padding:16px;color:var(--text-color)}.dsw-tile:hover{border-color:var(--primary);box-shadow:var(--shadow-sm)}.dsw-tile span{display:block;color:var(--text-muted);font-size:12px;margin-top:4px}
		.dsw-card{background:var(--card-bg);border:1px solid var(--border-color);border-radius:10px;padding:14px 16px;margin-bottom:12px}.dsw-ct{font-weight:600;margin-bottom:8px}.dsw-ct2{font-weight:600;margin:12px 0 6px;font-size:12px;color:var(--text-muted);text-transform:uppercase}
		.dsw-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px}.dsw-grid3{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px 14px}
		.dsw-kv{margin:5px 0}.dsw-kv label{display:block;font-size:11px;color:var(--text-muted);margin:0;text-transform:uppercase}.dsw-mut{color:var(--text-muted);font-size:12px}
		.dsw-chip{display:inline-block;padding:2px 9px;border-radius:12px;font-size:11px;font-weight:600;background:var(--control-bg);color:var(--text-color)}.dsw-chip.ok{background:var(--bg-green);color:var(--text-on-green)}.dsw-chip.bad{background:var(--bg-red);color:var(--text-on-red)}.dsw-chip.warn{background:var(--bg-orange);color:var(--text-on-orange)}.dsw-chip.info{background:var(--bg-blue);color:var(--text-on-blue)}
		.dsw-steps{list-style:none;display:flex;gap:4px;padding:0;margin:8px 0 14px;overflow-x:auto}.dsw-steps li{flex:1;min-width:100px;text-align:center;font-size:11px;color:var(--text-muted);position:relative;padding-top:18px}.dsw-steps li i{position:absolute;top:2px;left:50%;width:12px;height:12px;margin-left:-6px;border-radius:50%;background:var(--control-bg);border:2px solid var(--border-color)}
		.dsw-steps li.done i{background:var(--green-500,#29cd42);border-color:var(--green-500,#29cd42)}.dsw-steps li.current i,.dsw-steps li.next i{background:var(--primary);border-color:var(--primary)}.dsw-steps li.current span,.dsw-steps li.next span{color:var(--text-color);font-weight:600}.dsw-steps.small li{min-width:80px}
		.dsw-tabs{display:flex;gap:4px;border-bottom:1px solid var(--border-color);margin-bottom:12px;overflow-x:auto}.dsw-tabs a{cursor:pointer;padding:8px 14px;color:var(--text-muted);white-space:nowrap}.dsw-tabs a.on{color:var(--text-color);border-bottom:2px solid var(--primary);font-weight:600}
		.dsw-t{width:100%;font-size:12.5px;border-collapse:collapse}.dsw-t th{font-weight:600;text-align:left;color:var(--text-muted);padding:6px 8px;border-bottom:1px solid var(--border-color)}.dsw-t td{padding:7px 8px;border-bottom:1px solid var(--border-color);vertical-align:top}.dsw-scroll{overflow-x:auto}
		.dsw-empty{padding:26px 8px;text-align:center;color:var(--text-muted)}.dsw-note{padding:8px 12px;border-radius:8px;background:var(--control-bg);margin:8px 0;font-size:12.5px}.dsw-note.bad{background:var(--bg-red);color:var(--text-on-red)}.dsw-note.ok{background:var(--bg-green);color:var(--text-on-green)}
		.dsw-q{padding:6px 0;border-bottom:1px dashed var(--border-color);font-size:13px}.dsw-edit,.dsw-card [data-add],.dsw-card [data-rm]{cursor:pointer;font-size:12px;font-weight:400;margin-left:8px}.dsw-open{margin-top:14px;display:flex;gap:8px;align-items:center}.dsw-in{border:1px solid var(--border-color);border-radius:6px;padding:4px 8px;background:var(--control-bg);color:var(--text-color)}
		@media(max-width:900px){.dsw{flex-direction:column}.dsw-nav{position:static;flex:none;width:100%;max-height:none}}
		</style>`).appendTo(document.head);
	}
}
