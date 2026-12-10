# Copyright (c) 2026, hyalsa and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class BrandSettings(Document):
	def validate(self):
		from company_brand.branding import DEFAULTS

		self.logo = DEFAULTS.mark
		self.favicon = DEFAULTS.favicon
		for field in ("brand_name", "brand_name_ar", "source_name", "app_label", "app_label_ar"):
			self.set(field, (self.get(field) or "").strip())
		if self.source_name and self.source_name in (self.brand_name, self.brand_name_ar):
			frappe.throw(frappe._("Brand name must be different from the name it replaces."))

		seen = set()
		for row in self.apps:
			row.app = (row.app or "").strip()
			if row.app in seen:
				frappe.throw(frappe._("Row {0}: app {1} is listed twice.").format(row.idx, row.app))
			seen.add(row.app)

	def on_update(self):
		if self.flags.skip_apply:
			return
		from company_brand.install import apply_brand

		apply_brand()
