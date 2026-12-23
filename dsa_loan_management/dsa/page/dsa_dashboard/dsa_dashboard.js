// DSA role-based dashboards. Every number comes from the permission-aware server API (dashboards/api.py).
// The browser only renders; filters are re-validated on the server against the signed-in user's own scope.
frappe.pages["dsa-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("DSA Dashboard"), single_column: true });
	wrapper.dsa = new DSADashboard(page, wrapper);
};
frappe.pages["dsa-dashboard"].on_page_show = function (wrapper) {
	wrapper.dsa && wrapper.dsa.on_show();
};

class DSADashboard {
	constructor(page, wrapper) {
		this.page = page;
		this.wrapper = wrapper;
		this.state = { key: null, period: "This Financial Year", date_from: null, date_to: null, entity: null, unit: null };
		this.options = { entities: [], units: [] };
		this.dashboards = [];
		this.charts = [];
		this.inject_css();
		this.$body = $(`<div class="dsa-dash"></div>`).appendTo(this.page.main);
		this.page.set_primary_action(__("Refresh"), () => this.load(), "refresh");
		this.request = 0;
		this.ready = this.init().catch(() => {
			this.$body.html(`<div class="dsa-empty" role="alert">${__("Could not load dashboard access. Reload the page to retry.")}</div>`);
		});
	}

	async init() {
		this.$body.html(`<div class="dsa-empty">${__("Loading dashboards...")}</div>`);
		const [list, opts] = await Promise.all([frappe.xcall("dsa_loan_management.dashboards.api.get_dashboards"), frappe.xcall("dsa_loan_management.dashboards.api.get_filter_options").catch(() => ({ entities: [], units: [] }))]);
		this.dashboards = list.dashboards || [];
		this.options = opts;
		if (!this.dashboards.length) {
			this.$body.html(`<div class="dsa-empty">${frappe.utils.escape_html(list.message || __("No dashboard is available for your roles."))}</div>`);
			return;
		}
		this.build_filters();
		this.on_show();
	}

	on_show() {
		if (!this.dashboards.length) return;
		const route = frappe.get_route();
		const wanted = route[1];
		const keys = this.dashboards.map((d) => d.key);
		this.state.key = keys.includes(wanted) ? wanted : this.state.key && keys.includes(this.state.key) ? this.state.key : keys[0];
		if (this.f_dashboard) this.f_dashboard.set_value(this.state.key);
		this.load();
	}

	build_filters() {
		this.page.page_form.addClass("dsa-dash-filters");
		const add = (df) => this.page.add_field(df, this.page.page_form);
		this.f_dashboard = add({ fieldname: "dashboard", label: __("Dashboard"), fieldtype: "Select", options: this.dashboards.map((d) => d.key).join("\n"),
			default: this.dashboards[0].key, change: () => { this.state.key = this.f_dashboard.get_value(); frappe.set_route("dsa-dashboard", this.state.key); } });
		// show human titles in the select
		const titles = Object.fromEntries(this.dashboards.map((d) => [d.key, d.title]));
		this.f_dashboard.$input && this.f_dashboard.$input.find("option").each(function () { $(this).text(titles[$(this).val()] || $(this).text()); });
		this.f_period = add({ fieldname: "period", label: __("Period"), fieldtype: "Select", options: (this.options.presets || []).join("\n"), default: this.state.period,
			change: () => { this.state.period = this.f_period.get_value(); this.load(); } });
		this.f_from = add({ fieldname: "date_from", label: __("From"), fieldtype: "Date", change: () => { this.state.date_from = this.f_from.get_value() || null; this.load(); } });
		this.f_to = add({ fieldname: "date_to", label: __("To"), fieldtype: "Date", change: () => { this.state.date_to = this.f_to.get_value() || null; this.load(); } });
		if ((this.options.entities || []).length > 1) {
			this.f_entity = add({ fieldname: "entity", label: __("Entity"), fieldtype: "Select", options: ["", ...this.options.entities.map((e) => e.name)].join("\n"),
				change: () => { this.state.entity = this.f_entity.get_value() || null; this.state.unit = null; this.refresh_units(); this.load(); } });
			const nm = Object.fromEntries(this.options.entities.map((e) => [e.name, e.entity_name]));
			this.f_entity.$input && this.f_entity.$input.find("option").each(function () { if ($(this).val()) $(this).text(nm[$(this).val()]); });
		}
		if ((this.options.units || []).length > 1) {
			this.f_unit = add({ fieldname: "unit", label: __("Branch / Unit"), fieldtype: "Select", options: "",
				change: () => { this.state.unit = this.f_unit.get_value() || null; this.load(); } });
			this.refresh_units();
		}
	}

	refresh_units() {
		if (!this.f_unit) return;
		const units = this.options.units.filter((u) => !this.state.entity || u.entity === this.state.entity);
		this.f_unit.df.options = ["", ...units.map((u) => u.name)].join("\n");
		this.f_unit.refresh();
		const nm = Object.fromEntries(units.map((u) => [u.name, u.unit_name]));
		this.f_unit.$input && this.f_unit.$input.find("option").each(function () { if ($(this).val()) $(this).text(nm[$(this).val()]); });
		this.f_unit.set_value("");
	}

	async load() {
		if (!this.state.key) return;
		const request = ++this.request;
		this.$body.attr("aria-busy", "true").addClass("dsa-loading");
		try {
			const r = await frappe.xcall("dsa_loan_management.dashboards.api.get_dashboard", { key: this.state.key, filters: {
				period: this.state.period, date_from: this.state.date_from, date_to: this.state.date_to, entity: this.state.entity, unit: this.state.unit } });
			if (request === this.request) this.render(r);
		} catch (e) {
			if (request !== this.request) return;
			this.$body.html(`<div class="dsa-empty">${__("This dashboard could not be loaded.")}</div>`);
		} finally {
			if (request === this.request) this.$body.attr("aria-busy", "false").removeClass("dsa-loading");
		}
	}

	// ---------------------------------------------------------------- rendering
	fmt(v, fmt) {
		if (v === null || v === undefined) return "-";
		if (fmt === "currency") return format_currency(v, frappe.defaults.get_default("currency") || "INR");
		if (fmt === "percent") return `${Number(v).toFixed(1)}%`;
		if (fmt === "days") return `${Number(v).toFixed(1)} d`;
		if (fmt === "float") return Number(v).toFixed(1);
		return frappe.format(v, { fieldtype: "Int" }, { only_value: true }) || String(v);
	}

	esc(s) { return frappe.utils.escape_html(String(s ?? "")); }

	render(d) {
		this.charts = [];
		const h = [];
		const f = d.filters;
		const scopeText = f.date_from || f.date_to ? `${f.date_from || "..."} to ${f.date_to || "today"}` : f.period;
		h.push(`<div class="dsa-head dsa-${this.esc(d.color)}"><div><h3>${this.esc(d.title)}</h3><p>${this.esc(d.description)}</p></div>
			<div class="dsa-meta">${__("Period")}: <b>${this.esc(scopeText)}</b><br><span>${__("Updated")} ${this.esc((d.generated_at || "").slice(0, 16))}</span></div></div>`);
		if (this.dashboards.length > 1) {
			h.push(`<div class="dsa-tabs">${this.dashboards.map((x) => `<a class="${x.key === d.key ? "active" : ""}" data-key="${this.esc(x.key)}">${this.esc(x.title)}</a>`).join("")}</div>`);
		}
		(d.notes || []).forEach((n) => h.push(`<div class="dsa-note">${this.esc(n)}</div>`));
		h.push(`<div class="dsa-kpis">${d.kpis.map((k, i) => this.kpi_html(k, i)).join("")}</div>`);
		if (d.charts.length) h.push(`<div class="dsa-grid">${d.charts.map((c, i) => `<div class="dsa-card"><div class="dsa-card-t">${this.esc(c.title)}${c.hint ? `<small>${this.esc(c.hint)}</small>` : ""}</div>
			${c.denied ? this.denied() : c.error ? `<div class="dsa-empty">${this.esc(c.error)}</div>` : (c.labels || []).length ? `<div class="dsa-chart" id="dsa-chart-${i}"></div>` : `<div class="dsa-empty">${__("No data for the selected period")}</div>`}</div>`).join("")}</div>`);
		d.tables.forEach((t) => h.push(this.table_html(t)));
		if (d.lists.length) h.push(`<div class="dsa-grid">${d.lists.map((l) => this.list_html(l)).join("")}</div>`);
		if (d.links.length) h.push(`<div class="dsa-card"><div class="dsa-card-t">${__("Quick links")}</div><div class="dsa-links">${d.links.map((l, i) => `<a class="dsa-link" data-i="${i}">${this.esc(l.label)}</a>`).join("")}</div></div>`);
		this.$body.html(h.join(""));
		this.$body.find(".dsa-kpi.click, .dsa-tabs a, .dsa-link, .dsa-li")
			.attr({ tabindex: 0, role: "link" }).on("keydown", (event) => {
				if (event.key === "Enter") event.currentTarget.click();
			});
		this.bind(d);
		d.charts.forEach((c, i) => (c.labels || []).length && this.draw_chart(c, i));
	}

	denied() { return `<div class="dsa-empty">${__("You do not have access to this data")}</div>`; }

	kpi_html(k, i) {
		const clickable = k.route && k.route.doctype && !k.denied;
		const val = k.denied ? `<span class="dsa-na">${__("No access")}</span>` : k.error ? `<span class="dsa-na">-</span>` : this.fmt(k.value, k.fmt);
		return `<div class="dsa-kpi ${clickable ? "click" : ""}" data-i="${i}" title="${this.esc(k.hint || "")}"><div class="dsa-kpi-l">${this.esc(k.label)}${k.period ? ` <i class="dsa-pd" title="${__("Follows the selected period")}">&#9719;</i>` : ""}</div>
			<div class="dsa-kpi-v">${val}</div>${k.hint ? `<div class="dsa-kpi-h">${this.esc(k.hint)}</div>` : ""}</div>`;
	}

	table_html(t) {
		if (t.denied) return `<div class="dsa-card"><div class="dsa-card-t">${this.esc(t.title)}</div>${this.denied()}</div>`;
		if (!t.rows.length) return `<div class="dsa-card"><div class="dsa-card-t">${this.esc(t.title)}</div><div class="dsa-empty">${__("No data")}</div></div>`;
		const head = t.columns.map((c) => `<th class="${c[2] === "text" ? "" : "num"}">${this.esc(c[1])}</th>`).join("");
		const rows = t.rows.map((r) => `<tr>${t.columns.map((c) => `<td class="${c[2] === "text" ? "" : "num"}">${c[2] === "text" ? this.esc(r[c[0]]) : this.fmt(r[c[0]], c[2])}</td>`).join("")}</tr>`).join("");
		return `<div class="dsa-card"><div class="dsa-card-t">${this.esc(t.title)}</div><div class="dsa-scroll"><table class="dsa-table"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div></div>`;
	}

	list_html(l) {
		const body = l.denied ? this.denied() : !l.items.length ? `<div class="dsa-empty">${__("Nothing pending")}</div>`
			: l.items.map((it, i) => `<a class="dsa-li" data-list="${this.esc(l.key)}" data-i="${i}"><div><b>${this.esc(it.title)}</b><span>${this.esc(it.sub)}</span></div><em>${this.esc(it.badge)}</em></a>`).join("");
		return `<div class="dsa-card"><div class="dsa-card-t">${this.esc(l.title)}</div>${body}</div>`;
	}

	draw_chart(c, i) {
		const type = { donut: "donut", bar: "bar", line: "line" }[c.kind] || "bar";
		const colors = c.key === "lead_temperature" ? ["#dc3545", "#ed920a", "#1674d1", "#8895a7"] : ["#2490ef", "#29cd42", "#f5a623", "#ec5e5e", "#8e6be8", "#17b8a6", "#ff7aa2", "#6c7680", "#b5651d", "#4a90a4"];
		try {
			this.charts.push(new frappe.Chart(`#dsa-chart-${i}`, { type, height: 250, colors, truncateLegends: true,
				data: { labels: c.labels, datasets: c.datasets.map((s) => ({ name: s.name, values: s.values })) },
				axisOptions: { xIsSeries: type === "line" }, barOptions: { spaceRatio: 0.4 }, lineOptions: { regionFill: 1, hideDots: 0 } }));
		} catch (e) { $(`#dsa-chart-${i}`).html(`<div class="dsa-empty">${__("Chart unavailable")}</div>`); }
	}

	bind(d) {
		this.$body.find(".dsa-tabs a").on("click", (e) => frappe.set_route("dsa-dashboard", $(e.currentTarget).data("key")));
		this.$body.find(".dsa-kpi.click").on("click", (e) => {
			const k = d.kpis[$(e.currentTarget).data("i")];
			frappe.route_options = k.route.filters || {};
			frappe.set_route("List", k.route.doctype);
		});
		this.$body.find(".dsa-link").on("click", (e) => frappe.set_route(...d.links[$(e.currentTarget).data("i")].route));
		this.$body.find(".dsa-li").on("click", (e) => {
			const el = $(e.currentTarget);
			const l = d.lists.find((x) => x.key === el.data("list"));
			frappe.set_route(...l.items[el.data("i")].route);
		});
	}

	inject_css() {
		if ($("#dsa-dash-css").length) return;
		$(`<style id="dsa-dash-css">
		.page-form.dsa-dash-filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,185px),1fr));gap:8px;margin:8px 0}
		.dsa-dash-filters > .col-md-2{width:100%;max-width:none;padding:0;margin:0}
		.dsa-dash{padding:8px 0 28px;color:var(--text-color);font-variant-numeric:tabular-nums}
		.dsa-dash.dsa-loading{opacity:.7;cursor:progress;pointer-events:none}
		.dsa-dash .dsa-head{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:20px 22px;background:var(--card-bg);border:1px solid var(--border-color);border-left:4px solid var(--primary);border-radius:12px;margin-bottom:16px}
		.dsa-dash .dsa-head h3{font-size:20px;margin:0 0 5px;color:var(--text-color)}
		.dsa-dash .dsa-head p,.dsa-dash .dsa-meta{color:var(--text-muted);margin:0;font-size:13px}
		.dsa-dash .dsa-meta{text-align:right;white-space:nowrap}
		.dsa-dash .dsa-tabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}.dsa-dash .dsa-tabs a{cursor:pointer;padding:5px 12px;border-radius:16px;background:var(--control-bg);color:var(--text-color);font-size:12px}
		.dsa-dash .dsa-tabs a.active{background:var(--text-color);color:var(--card-bg)}.dsa-dash .dsa-note{padding:8px 12px;border-radius:8px;background:var(--bg-orange);color:var(--text-on-orange);margin-bottom:10px;font-size:12px}
		.dsa-dash .dsa-kpis{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,230px),1fr));gap:12px;margin-bottom:14px}
		.dsa-dash .dsa-kpi{background:var(--card-bg);border:1px solid var(--border-color);border-radius:10px;padding:14px 16px}.dsa-dash .dsa-kpi.click{cursor:pointer}.dsa-dash .dsa-kpi.click:hover{box-shadow:var(--shadow-sm);border-color:var(--primary)}
		.dsa-dash .dsa-kpi-l{font-size:12px;color:var(--text-muted);text-transform:uppercase;letter-spacing:.03em}.dsa-dash .dsa-kpi-v{font-size:clamp(20px,1.7vw,26px);overflow-wrap:anywhere;font-weight:600;margin-top:6px;color:var(--text-color)}
		.dsa-dash .dsa-kpi-h{font-size:11px;color:var(--text-muted);margin-top:4px}.dsa-dash .dsa-na{font-size:14px;color:var(--text-muted);font-weight:400}.dsa-dash .dsa-pd{font-style:normal;color:var(--primary)}
		.dsa-dash .dsa-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:12px;margin-bottom:14px}
		.dsa-dash .dsa-card{background:var(--card-bg);border:1px solid var(--border-color);border-radius:10px;padding:14px 16px;margin-bottom:12px;min-width:0}.dsa-dash .dsa-grid .dsa-card{margin-bottom:0}
		.dsa-dash .dsa-card-t{font-weight:600;margin-bottom:10px}.dsa-dash .dsa-card-t small{display:block;font-weight:400;color:var(--text-muted);font-size:11px}
		.dsa-dash .dsa-empty{padding:26px 8px;text-align:center;color:var(--text-muted)}.dsa-dash .dsa-scroll{overflow-x:auto}
		.dsa-dash .dsa-table{width:100%;font-size:12.5px;border-collapse:collapse}.dsa-dash .dsa-table th{font-weight:600;color:var(--text-muted);text-align:left;padding:6px 8px;border-bottom:1px solid var(--border-color)}
		.dsa-dash .dsa-table td{padding:7px 8px;border-bottom:1px solid var(--border-color)}.dsa-dash .dsa-table .num{text-align:right;white-space:nowrap}
		.dsa-dash .dsa-li{display:flex;justify-content:space-between;gap:10px;padding:8px 4px;border-bottom:1px solid var(--border-color);cursor:pointer;color:var(--text-color)}.dsa-dash .dsa-li:hover{background:var(--control-bg)}
		.dsa-dash .dsa-li span{display:block;font-size:11.5px;color:var(--text-muted)}.dsa-dash .dsa-li em{font-style:normal;font-size:11px;color:var(--text-muted);white-space:nowrap}
		.dsa-dash .dsa-links{display:flex;flex-wrap:wrap;gap:8px}.dsa-dash .dsa-link{cursor:pointer;padding:6px 14px;border-radius:16px;background:var(--control-bg);color:var(--text-color);font-size:12.5px}.dsa-dash .dsa-link:hover{background:var(--text-color);color:var(--card-bg)}
		.dsa-dash .dsa-kpi,.dsa-dash .dsa-card{box-shadow:var(--shadow-sm);min-width:0}
		.dsa-dash .dsa-kpi{min-height:124px}
		.dsa-dash .dsa-kpis{grid-auto-rows:1fr}
		.dsa-dash .dsa-chart{min-height:250px;overflow:hidden}
		.dsa-dash .dsa-table th,.dsa-dash .dsa-table tbody tr:hover,.dsa-dash .dsa-li em{background:var(--control-bg);color:var(--text-color)}
		.dsa-dash .dsa-li em{border-radius:12px;padding:4px 9px;align-self:center}
		.dsa-dash .dsa-li{align-items:center;overflow-wrap:anywhere}
		.dsa-dash .dsa-empty{border-radius:8px;background:var(--control-bg)}
		.dsa-dash [role="link"]:focus-visible{outline:2px solid var(--text-color);outline-offset:2px}
		@media(max-width:960px){.dsa-dash .dsa-head{flex-direction:column;align-items:flex-start}.dsa-dash .dsa-meta{text-align:left}.dsa-dash .dsa-kpi-v{font-size:22px}.dsa-dash .dsa-grid{grid-template-columns:1fr}}
		</style>`).appendTo(document.head);
	}
}
