"""Health of the brand app: hooks that never break the system, and a report
that shows whether each part actually ran.

Every hook of this app runs through `guard`. If it fails, the system carries
on exactly as if the app were not there (the page loads, the migrate
finishes), the error is written to the Error Log under "company_brand: ...",
and the failure is remembered so the health report can show it.

Open Brand Settings and press "Check health" to see the report.
"""

import functools
import time

import frappe

STATUS_KEY = "company_brand:health:{}"
# Hooks that run on every request only record a success this often (seconds),
# so the check costs nothing measurable.
SUCCESS_EVERY = 600
_last_ok: dict[str, float] = {}


def guard(name: str, fallback=None):
	"""Run a hook; on any error log it, remember it and return `fallback`."""

	def decorator(fn):
		@functools.wraps(fn)
		def wrapper(*args, **kwargs):
			try:
				result = fn(*args, **kwargs)
			except Exception:
				_record(name, ok=False)
				try:
					frappe.log_error(title=f"company_brand: {name} failed")
				except Exception:
					pass
				return fallback(*args, **kwargs) if callable(fallback) else fallback
			now = time.monotonic()
			if now - _last_ok.get(name, -SUCCESS_EVERY) >= SUCCESS_EVERY:
				_last_ok[name] = now
				_record(name, ok=True)
			return result

		return wrapper

	return decorator


def _record(name: str, ok: bool):
	try:
		status = {"ok": ok, "at": frappe.utils.now()}
		if not ok:
			status["error"] = frappe.get_traceback(with_context=False)[-1500:]
		frappe.cache.set_value(STATUS_KEY.format(name), status, expires_in_sec=30 * 24 * 3600)
	except Exception:
		pass


# ------------------------------------------------------------------
# Report
# ------------------------------------------------------------------
HOOKS = {
	"boot_session": "Desk app names and icons",
	"update_website_context": "Favicon and splash on website pages",
	"get_apps": "Apps screen (names and icons)",
	"after_request": "Frappe HR / CRM single-page apps",
	"after_migrate": "Re-apply brand after update",
	"language_change": "Brand strings for a new language",
}


@frappe.whitelist()
def run_checks():
	frappe.only_for("System Manager")
	checks = []

	def add(group, label, state, detail=""):
		checks.append({"group": group, "label": label, "state": state, "detail": detail})

	try:
		_run_checks(add)
	except Exception as e:
		# The report itself must not fail silently either.
		add("Report", "Health check stopped early", "error", f"{type(e).__name__}: {e}"[:300])
	return checks


def _run_checks(add):
	from company_brand.branding import get_brand, name_for

	brand = get_brand()
	add("Brand", "Brand enabled", "ok" if brand.enabled else "warn",
		"" if brand.enabled else "Brand Settings > Enable Brand is off.")

	# 1. Hooks registered, and not taken over by another app.
	def ours(hook, value):
		return value in (frappe.get_hooks(hook) or [])

	for hook, value in [
		("boot_session", "company_brand.branding.boot_session"),
		("update_website_context", "company_brand.branding.update_website_context"),
		("after_request", "company_brand.branding.after_request"),
		("app_include_css", "/assets/company_brand/css/nazim_theme.css"),
		("web_include_css", "/assets/company_brand/css/nazim_theme.css"),
	]:
		add("Hooks", hook, "ok" if ours(hook, value) else "error",
			"" if ours(hook, value) else f"{value} is not registered. Run bench migrate and restart.")

	overrides = frappe.get_hooks("override_whitelisted_methods") or {}
	target = overrides.get("frappe.apps.get_apps") or []
	target = target[-1] if isinstance(target, list) and target else target
	if target == "company_brand.branding.get_apps":
		add("Hooks", "Apps screen override", "ok")
	else:
		add("Hooks", "Apps screen override", "warn",
			f"Another app overrides frappe.apps.get_apps ({target or 'none'}). App names on the apps screen may not change.")

	# 2. Theme files present on disk (built assets).
	import os

	for rel in ("css/nazim_theme.css", "css/nazim_spa.css", "images/nazim-logo.webp", "images/nazim-erpnext.svg"):
		path = os.path.join(frappe.local.sites_path, "assets", "company_brand", rel)
		exists = os.path.exists(path)
		add("Files", rel, "ok" if exists else "error",
			"" if exists else "Missing from sites/assets. Run: bench build --app company_brand")

	# 3. Settings still carry the brand (someone may have changed them by hand).
	system_lang = frappe.db.get_single_value("System Settings", "language") or "en"
	for doctype, field, expected in [
		("Navbar Settings", "app_logo", brand.mark),
		("Website Settings", "app_name", name_for(system_lang, brand)),
		("System Settings", "app_name", name_for(system_lang, brand)),
	]:
		current = frappe.db.get_single_value(doctype, field)
		same = str(current or "") == str(expected or "")
		add("Settings", f"{doctype} > {field}", "ok" if same or not brand.enabled else "warn",
			"" if same else f"Now: {current or 'empty'} (brand: {expected}).")

	# 4. The name is actually replaced when the system translates.
	from frappe.translate import get_all_translations

	for lang in sorted({"en", "ar", system_lang}):
		if not frappe.db.exists("Language", lang):
			continue
		translated = get_all_translations(lang).get(brand.source_name)
		good = bool(translated) and brand.source_name not in translated
		add("Names", f"\"{brand.source_name}\" in {lang}", "ok" if good or not brand.enabled else "error",
			f"Shows as: {translated or brand.source_name}")

	# 5. Apps screen really returns the branded names.
	try:
		from company_brand.branding import get_apps

		titles = {a.get("name"): a.get("title") for a in get_apps()}
		erp = titles.get("erpnext")
		add("Names", "Apps screen ERP title", "ok" if erp and erp != brand.source_name else "warn", f"Title: {erp}")
	except Exception as e:
		add("Names", "Apps screen ERP title", "error", str(e)[:200])

	# 6. Last run of each hook.
	for name, what in HOOKS.items():
		status = frappe.cache.get_value(STATUS_KEY.format(name))
		if not status:
			add("Runs", what, "info", "No run recorded since the last cache clear (normal right after an update).")
		elif status.get("ok"):
			add("Runs", what, "ok", f"Last OK: {status.get('at')}")
		else:
			add("Runs", what, "error", f"Failed at {status.get('at')}: {(status.get('error') or '').strip().splitlines()[-1:]}")

	# 7. Errors logged by this app in the last 7 days.
	errors = frappe.get_all(
		"Error Log",
		filters={"method": ("like", "company_brand:%"), "creation": (">", frappe.utils.add_days(None, -7))},
		fields=["name", "method", "creation"],
		order_by="creation desc",
		limit=10,
	)
	if errors:
		for e in errors:
			add("Errors (7 days)", e.method, "error", f"{e.creation} · Error Log {e.name}")
	else:
		add("Errors (7 days)", "No errors logged", "ok")
