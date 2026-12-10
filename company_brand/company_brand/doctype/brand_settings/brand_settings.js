// Copyright (c) 2026, hyalsa and contributors
// For license information, please see license.txt

frappe.ui.form.on("Brand Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Check health"), () => frm.events.check_health(frm));
		frm.events.check_health(frm, true);
	},

	check_health(frm, quiet) {
		const wrapper = frm.get_field("health_html")?.$wrapper;
		if (!wrapper) return;
		frappe
			.call({ method: "company_brand.health.run_checks", freeze: !quiet })
			.then(({ message }) => {
				const colors = { ok: "green", warn: "orange", error: "red", info: "gray" };
				const counts = { ok: 0, warn: 0, error: 0, info: 0 };
				let group = null;
				let html = "";
				for (const c of message || []) {
					counts[c.state] = (counts[c.state] || 0) + 1;
					if (c.group !== group) {
						group = c.group;
						html += `<div class="text-muted small mt-3 mb-1">${frappe.utils.escape_html(__(group))}</div>`;
					}
					html += `<div class="d-flex align-items-start mb-1" style="gap:8px">
						<span class="indicator-pill ${colors[c.state] || "gray"}">${__(c.state)}</span>
						<span><b>${frappe.utils.escape_html(c.label)}</b>
						${c.detail ? `<span class="text-muted"> · ${frappe.utils.escape_html(c.detail)}</span>` : ""}</span>
					</div>`;
				}
				const summary = counts.error
					? `<span class="indicator-pill red">${__("{0} problem(s)", [counts.error])}</span>`
					: counts.warn
					? `<span class="indicator-pill orange">${__("{0} warning(s)", [counts.warn])}</span>`
					: `<span class="indicator-pill green">${__("All good")}</span>`;
				wrapper.html(`<div>${summary}</div>${html}`);
			})
			.catch(() => wrapper.html(`<span class="text-muted">${__("Health check could not run.")}</span>`));
	},

	after_save() {
		// Names and logos come from the boot data, so reload to show the new brand.
		frappe.show_alert({ message: __("Brand updated. Reloading…"), indicator: "green" });
		setTimeout(() => window.location.reload(), 800);
	},
});
