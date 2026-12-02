"""Runtime branding: app name and logo shown by desk, website and the apps API.

Everything here reads Brand Settings (with safe built-in defaults) and only
changes labels and image URLs that Frappe already exposes for branding.
"""

import frappe

ASSETS = "/assets/company_brand/images"

DEFAULTS = frappe._dict(
	enabled=1,
	brand_name="Nazim",
	brand_name_ar="ناظم",
	source_name="ERPNext",
	source_app="erpnext",
	mark=f"{ASSETS}/nazim-mark.svg",
	favicon=f"{ASSETS}/nazim-favicon.svg",
	logo_en=f"{ASSETS}/nazim-logo-en.svg",
	logo_ar=f"{ASSETS}/nazim-logo-ar.svg",
)

CACHE_KEY = "company_brand:brand"


def get_brand() -> frappe._dict:
	"""Brand values from Brand Settings, falling back to the shipped defaults."""

	def _load():
		brand = frappe._dict(DEFAULTS)
		try:
			# Single doctype: it has no table of its own, so check the DocType record.
			if not frappe.db.exists("DocType", "Brand Settings"):
				return brand
			doc = frappe.get_single("Brand Settings")
		except Exception:
			return brand

		brand.enabled = int(doc.enabled or 0)
		brand.brand_name = (doc.brand_name or "").strip() or DEFAULTS.brand_name
		brand.brand_name_ar = (doc.brand_name_ar or "").strip() or brand.brand_name
		brand.source_name = (doc.source_name or "").strip() or DEFAULTS.source_name
		if doc.logo:
			brand.mark = doc.logo
		if doc.favicon:
			brand.favicon = doc.favicon
		elif doc.logo:
			brand.favicon = doc.logo
		return brand

	return frappe._dict(frappe.cache.get_value(CACHE_KEY, generator=_load))


def clear_brand_cache():
	frappe.cache.delete_value(CACHE_KEY)


def is_arabic(lang: str | None) -> bool:
	return (lang or "").lower().startswith("ar")


def name_for(lang: str | None = None, brand: frappe._dict | None = None) -> str:
	brand = brand or get_brand()
	lang = lang or getattr(frappe.local, "lang", None) or "en"
	return brand.brand_name_ar if is_arabic(lang) else brand.brand_name


def _is_rebranded_app(app_name: str | None, title: str | None, brand) -> bool:
	return app_name == brand.source_app or (title or "").strip() == brand.source_name


# ------------------------------------------------------------------
# Hooks
# ------------------------------------------------------------------
def boot_session(bootinfo):
	"""Rename the source app (ERPNext) and swap its logo in the desk boot data.

	`app_data` feeds the apps screen, the dock's app tile and the app switcher.
	"""
	brand = get_brand()
	if not brand.enabled:
		return

	label = name_for(bootinfo.get("lang"), brand)

	for app in bootinfo.get("app_data") or []:
		if _is_rebranded_app(app.get("app_name"), app.get("app_title"), brand):
			app["app_title"] = label
			app["app_logo_url"] = brand.mark

	bootinfo["company_brand"] = {
		"name": label,
		"mark": brand.mark,
		"logo": brand.logo_ar if is_arabic(bootinfo.get("lang")) else brand.logo_en,
	}


def update_website_context(context):
	"""Favicon and splash for website / login / desk pages, unless set in Website Settings."""
	brand = get_brand()
	if not brand.enabled:
		return

	settings = frappe.get_cached_doc("Website Settings")
	if not (settings.favicon and settings.favicon != "attach_files:"):
		context["favicon"] = brand.favicon
	if not settings.splash_image:
		context["splash_image"] = brand.mark


@frappe.whitelist()
def get_apps():
	"""Same as frappe.apps.get_apps, with the source app renamed and re-logoed."""
	from frappe.apps import get_apps as core_get_apps

	apps = core_get_apps()
	brand = get_brand()
	if not brand.enabled:
		return apps

	label = name_for(brand=brand)
	for app in apps:
		if _is_rebranded_app(app.get("name"), app.get("title"), brand):
			app["title"] = label
			app["logo"] = brand.mark
	return apps
