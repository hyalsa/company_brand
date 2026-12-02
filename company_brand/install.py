"""Apply / remove the brand on a site.

Only official settings are written, and the previous value of each one is
kept so that disabling the brand or uninstalling the app restores it:

* Navbar Settings  > App Logo                 (desk + login logo)
* Website Settings > App Name                 (browser tab / splash name)
* System Settings  > Application Name
* System Settings  > Disable Standard Email Footer ("Sent via ERPNext")
* Translation records that show the brand name in place of "ERPNext"
"""

import json
import os

import frappe

from company_brand.branding import DEFAULTS, clear_brand_cache, get_brand, is_arabic, name_for

SETTINGS = "Brand Settings"


# ------------------------------------------------------------------
# Hook entry points
# ------------------------------------------------------------------
def after_install():
	ensure_brand_settings()
	apply_brand()


def after_migrate():
	# Runs after every `bench migrate` / `bench update`, so strings added by a
	# newer ERPNext / Frappe version get the brand name too.
	if not frappe.db.exists("DocType", SETTINGS):
		return
	ensure_brand_settings()
	apply_brand()


def before_uninstall():
	remove_brand()


# ------------------------------------------------------------------
# Apply / remove
# ------------------------------------------------------------------
def ensure_brand_settings():
	"""Fill empty Brand Settings fields with defaults (first install)."""
	values = {
		"brand_name": DEFAULTS.brand_name,
		"brand_name_ar": DEFAULTS.brand_name_ar,
		"source_name": DEFAULTS.source_name,
	}
	if frappe.db.get_single_value(SETTINGS, "brand_name") is None:
		values["enabled"] = 1
	for field, value in values.items():
		if not frappe.db.get_single_value(SETTINGS, field):
			frappe.db.set_single_value(SETTINGS, field, value)
	clear_brand_cache()


def apply_brand():
	clear_brand_cache()
	brand = get_brand()
	if not brand.enabled:
		remove_brand()
		return

	system_lang = frappe.db.get_single_value("System Settings", "language") or "en"
	label = name_for(system_lang, brand)

	_set_setting("Navbar Settings", "app_logo", brand.mark)
	_set_setting("Website Settings", "app_name", label)
	_set_setting("System Settings", "app_name", label)
	_set_setting("System Settings", "disable_standard_email_footer", 1, also_default=True)

	sync_translations(brand)
	_clear_caches()


def remove_brand():
	backup = _get_json("previous_settings")
	for key, entry in backup.items():
		doctype, field = key.split("|", 1)
		current = frappe.db.get_single_value(doctype, field)
		# Restore only if nobody changed the value after we set it.
		if str(current or "") == str(entry.get("ours") or ""):
			frappe.db.set_single_value(doctype, field, entry.get("previous"))
			if entry.get("default"):
				frappe.db.set_default(field, entry.get("previous"))
	_set_json("previous_settings", {})

	for name in _get_json("managed_translations", default=[]):
		if frappe.db.exists("Translation", name):
			frappe.delete_doc("Translation", name, ignore_permissions=True, force=True)
	_set_json("managed_translations", [])

	_clear_caches()


# ------------------------------------------------------------------
# Settings with backup
# ------------------------------------------------------------------
def _set_setting(doctype, field, value, also_default=False):
	backup = _get_json("previous_settings")
	key = f"{doctype}|{field}"
	current = frappe.db.get_single_value(doctype, field)

	if key not in backup:
		backup[key] = {"previous": current, "default": also_default}
	backup[key]["ours"] = value
	_set_json("previous_settings", backup)

	if str(current or "") != str(value):
		frappe.db.set_single_value(doctype, field, value)
	if also_default:
		frappe.db.set_default(field, value)


def _get_json(field, default=None):
	if not frappe.db.exists("DocType", SETTINGS):
		return {} if default is None else default
	raw = frappe.db.get_single_value(SETTINGS, field)
	try:
		return json.loads(raw) if raw else ({} if default is None else default)
	except ValueError:
		return {} if default is None else default


def _set_json(field, value):
	if frappe.db.exists("DocType", SETTINGS):
		frappe.db.set_single_value(SETTINGS, field, json.dumps(value, ensure_ascii=False))


# ------------------------------------------------------------------
# Translations: "ERPNext" -> brand name, in every language in use
# ------------------------------------------------------------------
def _languages_in_use():
	langs = {"en", "ar", frappe.db.get_single_value("System Settings", "language") or "en"}
	langs.update(l for l in frappe.get_all("User", pluck="language", distinct=True) if l)
	return sorted(l for l in langs if frappe.db.exists("Language", l))


def _source_messages(source_name):
	"""(msgid, context) pairs from every installed app's catalog that mention the source name."""
	from babel.messages.pofile import read_po

	found = set()
	for app in frappe.get_installed_apps():
		if app == "company_brand":
			continue
		pot = frappe.get_app_path(app, "locale", "main.pot")
		if not os.path.exists(pot):
			continue
		with open(pot, "rb") as f:
			catalog = read_po(f)
		for message in catalog:
			msgid = message.id
			if isinstance(msgid, tuple | list):  # plural forms
				msgid = msgid[0]
			if msgid and source_name in msgid:
				found.add((msgid, message.context or ""))
	# The bare name is always covered, even if no catalog lists it.
	found.add((source_name, ""))
	return found


def sync_translations(brand=None):
	from frappe.translate import get_translations_from_apps

	brand = brand or get_brand()
	source = brand.source_name
	messages = _source_messages(source)

	managed = set(_get_json("managed_translations", default=[]))
	keep = set()

	for lang in _languages_in_use():
		target_name = brand.brand_name_ar if is_arabic(lang) else brand.brand_name
		app_translations = get_translations_from_apps(lang)

		for msgid, context in messages:
			key = f"{msgid}:{context}" if context else msgid
			translated = app_translations.get(key) or app_translations.get(msgid)
			base = translated or msgid
			# A sentence with no translation in this language stays English,
			# so it gets the English brand name.
			name_here = target_name if (translated or msgid == source) else brand.brand_name
			if msgid == source:
				text = target_name
			elif source in base:
				text = base.replace(source, name_here)
			else:
				continue  # already translated without the old name

			name = _upsert_translation(lang, msgid, context, text, managed)
			if name:
				keep.add(name)

	for name in managed - keep:
		if frappe.db.exists("Translation", name):
			frappe.delete_doc("Translation", name, ignore_permissions=True, force=True)

	_set_json("managed_translations", sorted(keep))


def _upsert_translation(lang, source_text, context, text, managed):
	rows = frappe.get_all(
		"Translation",
		filters={"language": lang, "source_text": source_text},
		fields=["name", "translated_text", "context"],
	)
	existing = next((r for r in rows if (r.context or "") == (context or "")), None)

	if existing:
		if existing.name not in managed:
			return None  # a translation the user made: leave it alone
		if existing.translated_text != text:
			frappe.db.set_value("Translation", existing.name, "translated_text", text)
		return existing.name

	doc = frappe.get_doc(
		{
			"doctype": "Translation",
			"language": lang,
			"source_text": source_text,
			"context": context or None,
			"translated_text": text,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def _clear_caches():
	from frappe.translate import clear_cache as clear_translation_cache

	clear_brand_cache()
	clear_translation_cache()
	frappe.clear_cache()
