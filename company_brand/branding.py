"""Runtime branding: app names and icons shown by desk, website, the apps API
and the single-page apps (Frappe HR mobile, CRM, Helpdesk ...).

Everything here reads Brand Settings (with safe built-in defaults) and only
changes labels and image URLs; no doctype logic or permission is involved.
"""

import re

import frappe

from company_brand.health import guard

ASSETS = "/assets/company_brand/images"

# Main system (ERPNext) defaults.
DEFAULTS = frappe._dict(
	enabled=1,
	brand_name="Nazim",
	brand_name_ar="ناظم",
	source_name="ERPNext",
	source_app="erpnext",
	mark=f"{ASSETS}/nazim-logo.webp",
	favicon=f"{ASSETS}/nazim-logo.webp",
	logo_en=f"{ASSETS}/nazim-logo.webp",
	logo_ar=f"{ASSETS}/nazim-logo.webp",
	# The ERP app's own tile (apps screen, dock, desktop): an icon, not the logo,
	# and a name that says it is the ERP.
	app_label="Nazim ERP",
	app_label_ar="ناظم ERP",
	app_icon=f"{ASSETS}/nazim-erpnext.svg",
)

# Other Frappe apps: default names, the product name to replace in UI text,
# the built-in icon, and the URL prefixes of their single-page app (if any).
KNOWN_APPS = {
	"hrms": {
		"brand_name": "Nazim HR",
		"brand_name_ar": "ناظم HR",
		"source_name": "Frappe HR",
		"icon": "nazim-hrms",
		"spa": ["/hrms"],
	},
	"crm": {
		"brand_name": "Nazim CRM",
		"brand_name_ar": "ناظم CRM",
		"source_name": "Frappe CRM",
		"icon": "nazim-crm",
		"spa": ["/crm"],
	},
	"helpdesk": {
		"brand_name": "Nazim Helpdesk",
		"brand_name_ar": "ناظم للدعم",
		"source_name": "Frappe Helpdesk",
		"icon": "nazim-helpdesk",
		"spa": ["/helpdesk"],
	},
	"insights": {
		"brand_name": "Nazim Insights",
		"brand_name_ar": "تحليلات ناظم",
		"source_name": "Frappe Insights",
		"icon": "nazim-insights",
		"spa": ["/insights"],
	},
	"lms": {
		"brand_name": "Nazim Learning",
		"brand_name_ar": "ناظم للتعلّم",
		"source_name": "Frappe LMS",
		"icon": "nazim-lms",
		"spa": ["/lms"],
	},
	"drive": {
		"brand_name": "Nazim Drive",
		"brand_name_ar": "ناظم للملفات",
		"source_name": "Frappe Drive",
		"icon": "nazim-drive",
		"spa": ["/drive"],
	},
}

CACHE_KEY = "company_brand:brand"


def default_icon(app: str, size: int | None = None) -> str:
	icon = KNOWN_APPS.get(app, {}).get("icon", "nazim-mark")
	return f"{ASSETS}/{icon}-{size}.png" if size else f"{ASSETS}/{icon}.svg"


def get_brand() -> frappe._dict:
	"""Brand values from Brand Settings, falling back to the shipped defaults.

	`brand.apps` maps app name -> {brand_name, brand_name_ar, source_name, mark, spa}
	and always contains the main system (erpnext).
	"""

	def _load():
		brand = frappe._dict(DEFAULTS)
		doc = None
		try:
			# Single doctype: it has no table of its own, so check the DocType record.
			if frappe.db.exists("DocType", "Brand Settings"):
				doc = frappe.get_single("Brand Settings")
		except Exception:
			doc = None

		if doc:
			brand.enabled = int(doc.enabled or 0)
			brand.brand_name = (doc.brand_name or "").strip() or DEFAULTS.brand_name
			brand.brand_name_ar = (doc.brand_name_ar or "").strip() or brand.brand_name
			brand.source_name = (doc.source_name or "").strip() or DEFAULTS.source_name
			brand.app_label = (doc.get("app_label") or "").strip() or DEFAULTS.app_label
			brand.app_label_ar = (doc.get("app_label_ar") or "").strip() or DEFAULTS.app_label_ar
			# The main Nazim logo is bundled and fixed; other app icons remain configurable.

		apps = {
			DEFAULTS.source_app: {
				"brand_name": brand.brand_name,
				"brand_name_ar": brand.brand_name_ar,
				"source_name": brand.source_name,
				# Tile name and icon differ from the system name and logo.
				"label": brand.app_label,
				"label_ar": brand.app_label_ar,
				"mark": brand.app_icon,
				"spa": [],
			}
		}
		for row in (doc.get("apps") if doc else None) or []:
			app = (row.app or "").strip()
			if not app or app == DEFAULTS.source_app:
				continue
			apps[app] = {
				"brand_name": (row.brand_name or "").strip() or app,
				"brand_name_ar": (row.brand_name_ar or "").strip() or (row.brand_name or app),
				"source_name": (row.source_name or "").strip(),
				"mark": row.logo or default_icon(app),
				"spa": KNOWN_APPS.get(app, {}).get("spa", []),
			}
		brand.apps = apps
		return brand

	return frappe._dict(frappe.cache.get_value(CACHE_KEY, generator=_load))


def clear_brand_cache():
	frappe.cache.delete_value(CACHE_KEY)


def is_arabic(lang: str | None) -> bool:
	return (lang or "").lower().startswith("ar")


def current_lang() -> str:
	return getattr(frappe.local, "lang", None) or "en"


def name_for(lang: str | None = None, brand: frappe._dict | None = None) -> str:
	"""Main system name (ناظم / Nazim) for a language."""
	brand = brand or get_brand()
	return brand.brand_name_ar if is_arabic(lang or current_lang()) else brand.brand_name


def app_label(entry: dict, lang: str | None = None) -> str:
	"""Name on the app's tile. The ERP has its own ("Nazim ERP"); other apps use their brand name."""
	if is_arabic(lang or current_lang()):
		return entry.get("label_ar") or entry["brand_name_ar"]
	return entry.get("label") or entry["brand_name"]


def installed_brand_apps(brand=None) -> dict:
	brand = brand or get_brand()
	installed = set(frappe.get_installed_apps())
	return {app: entry for app, entry in brand.apps.items() if app in installed}


def _match(app_name: str | None, title: str | None, brand) -> dict | None:
	if app_name in brand.apps:
		return brand.apps[app_name]
	if (title or "").strip() == brand.source_name:
		return brand.apps[DEFAULTS.source_app]
	return None


# ------------------------------------------------------------------
# Hooks
# ------------------------------------------------------------------
@guard("boot_session")
def boot_session(bootinfo):
	"""Rename the apps and swap their icons in the desk boot data.

	`app_data` feeds the apps screen, the dock's app tile and the app switcher.
	`desktop_icons` feeds the "Desktop Icons" layout (Desktop Settings).
	"""
	brand = get_brand()
	if not brand.enabled:
		return

	lang = bootinfo.get("lang")
	for app in bootinfo.get("app_data") or []:
		entry = _match(app.get("app_name"), app.get("app_title"), brand)
		if entry:
			app["app_title"] = app_label(entry, lang)
			app["app_logo_url"] = entry["mark"]

	_brand_desktop_icons(bootinfo, brand)

	# The bare product name labels the ERP's own tile and folder on the desk
	# (apps screen, "Desktop Icons" layout): show the ERP app name there.
	messages = bootinfo.get("__messages")
	if isinstance(messages, dict) and brand.source_name:
		messages[brand.source_name] = app_label(brand.apps[DEFAULTS.source_app], lang)

	bootinfo["company_brand"] = {
		"name": name_for(lang, brand),
		"mark": brand.mark,
		"logo": brand.logo_ar if is_arabic(lang) else brand.logo_en,
	}


def _brand_desktop_icons(bootinfo, brand):
	"""App folders in the "Desktop Icons" layout show our icon instead of the app's own.

	The tile draws the app's bundled icon when one is listed in `desktop_icon_urls`,
	otherwise `logo_url`; so the app's entry is dropped from that list and the
	icon set as `logo_url`. Labels are untouched (they are used as keys) and are
	renamed through the translations like everything else.
	"""
	icons = bootinfo.get("desktop_icons") or []
	urls = bootinfo.get("desktop_icon_urls") or {}
	for icon in icons:
		if icon.get("icon_type") != "App":
			continue
		entry = brand.apps.get(icon.get("app"))
		if not entry:
			continue
		icon["logo_url"] = entry["mark"]
		own = f"/{frappe.scrub(icon.get('label') or '')}.svg"
		for variant, paths in (urls.get(icon.get("app")) or {}).items():
			if isinstance(paths, list):
				urls[icon["app"]][variant] = [p for p in paths if not p.endswith(own)]


@guard("update_website_context")
def update_website_context(context):
	"""Use the fixed Nazim favicon and splash while branding is enabled."""
	brand = get_brand()
	if not brand.enabled:
		return

	context["favicon"] = brand.favicon
	context["splash_image"] = brand.mark


def _core_apps(*args, **kwargs):
	from frappe.apps import get_apps as core_get_apps

	return core_get_apps()


@frappe.whitelist()
@guard("get_apps", fallback=_core_apps)
def get_apps():
	"""Same as frappe.apps.get_apps, with the apps renamed and re-iconed."""
	from frappe.apps import get_apps as core_get_apps

	apps = core_get_apps()
	brand = get_brand()
	if not brand.enabled:
		return apps

	for app in apps:
		entry = _match(app.get("name"), app.get("title"), brand)
		if entry:
			app["title"] = app_label(entry)
			app["logo"] = entry["mark"]
	return apps


# ------------------------------------------------------------------
# Single-page apps (Frappe HR mobile, CRM, Helpdesk ...)
#
# Their HTML shell is a fixed file inside each app, so the browser-tab
# title, home-screen name and icons are swapped in the response, and the
# theme stylesheet is linked. The page body and scripts are not touched.
# ------------------------------------------------------------------
SPA_CSS = "/assets/company_brand/css/nazim_spa.css"
_TITLE_RE = re.compile(r"<title>.*?</title>", re.S | re.I)
_APPLE_TITLE_RE = re.compile(r'(<meta\s+name="apple-mobile-web-app-title"\s+content=")[^"]*(")', re.I)
_ICON_RE = re.compile(r'(<link\b[^>]*\brel="(?:icon|shortcut icon)"[^>]*\bhref=")[^"]*(")', re.I)
_TOUCH_ICON_RE = re.compile(r'(<link\b[^>]*\brel="apple-touch-icon"[^>]*\bhref=")[^"]*(")', re.I)


def _spa_app_for_path(path: str, brand) -> tuple[str, dict] | tuple[None, None]:
	for app, entry in installed_brand_apps(brand).items():
		for prefix in entry.get("spa") or []:
			if path == prefix or path.startswith(prefix + "/"):
				return app, entry
	return None, None


@guard("after_request")
def after_request(response, request):
	try:
		if request.method != "GET" or response.status_code != 200:
			return
		if not (response.mimetype or "").startswith("text/html") or response.direct_passthrough:
			return

		brand = get_brand()
		if not brand.enabled:
			return
		app, entry = _spa_app_for_path(request.path or "", brand)
		if not entry:
			return

		html = response.get_data(as_text=True)
		if "</head>" not in html or SPA_CSS in html:
			return

		label = app_label(entry)
		icon = entry["mark"] if entry["mark"].startswith(("/files/", "http")) else default_icon(app, 180)
		safe_label = frappe.utils.escape_html(label)

		html = _TITLE_RE.sub(f"<title>{safe_label}</title>", html, count=1)
		html = _APPLE_TITLE_RE.sub(rf"\g<1>{safe_label}\g<2>", html)
		html = _ICON_RE.sub(rf"\g<1>{icon}\g<2>", html)
		html = _TOUCH_ICON_RE.sub(rf"\g<1>{icon}\g<2>", html)
		html = html.replace("</head>", f'<link rel="stylesheet" href="{SPA_CSS}">\n</head>', 1)
		response.set_data(html)
	except Exception:
		# Branding must never break a page.
		frappe.log_error(title="company_brand: SPA branding skipped")
