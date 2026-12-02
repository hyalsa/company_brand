# Copyright (c) 2026, hyalsa and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class BrandSettings(Document):
	def validate(self):
		for field in ("brand_name", "brand_name_ar", "source_name"):
			self.set(field, (self.get(field) or "").strip())
		if self.source_name and self.source_name in (self.brand_name, self.brand_name_ar):
			frappe.throw(frappe._("Brand name must be different from the name it replaces."))

	def on_update(self):
		from company_brand.install import apply_brand

		apply_brand()
