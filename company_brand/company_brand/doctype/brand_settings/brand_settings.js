// Copyright (c) 2026, hyalsa and contributors
// For license information, please see license.txt

frappe.ui.form.on("Brand Settings", {
	after_save() {
		// Names and logos come from the boot data, so reload to show the new brand.
		frappe.show_alert({ message: __("Brand updated. Reloading…"), indicator: "green" });
		setTimeout(() => window.location.reload(), 800);
	},
});
