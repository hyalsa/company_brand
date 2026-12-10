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

from company_brand.health import guard
from company_brand.branding import (
	DEFAULTS,
	KNOWN_APPS,
	app_label,
	clear_brand_cache,
	default_icon,
	get_brand,
	installed_brand_apps,
	is_arabic,
	name_for,
)

SETTINGS = "Brand Settings"


# ------------------------------------------------------------------
# Hook entry points
# ------------------------------------------------------------------
def after_install():
	ensure_brand_settings()
	apply_brand()


@guard("after_migrate")
def after_migrate():
	# Runs after every `bench migrate` / `bench update`, so strings added by a
	# newer ERPNext / Frappe version get the brand name too.
	if not frappe.db.exists("DocType", SETTINGS):
		return
	ensure_brand_settings()
	apply_brand()


def before_uninstall():
	remove_brand()


@guard("language_change")
def on_language_change(doc, method=None):
	"""A user (or the system) switched to a language that has no brand strings yet."""
	if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_uninstall:
		return
	lang = doc.get("language")
	if not lang or not doc.has_value_changed("language"):
		return
	try:
		if not get_brand().enabled:
			return
		managed = _get_json("managed_translations", default=[])
		if managed and frappe.db.exists("Translation", {"language": lang, "name": ("in", managed)}):
			return
		frappe.enqueue("company_brand.install.sync_translations", queue="short", enqueue_after_commit=True)
	except Exception:
		# Never block saving a user or the system settings because of branding.
		frappe.log_error(title="company_brand: language sync skipped")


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
	seed_app_rows()
	clear_brand_cache()


def seed_app_rows():
	"""Add a default row for each known Frappe app that is installed.

	Each app is added once only, so a row the user deleted is not added back.
	"""
	installed = set(frappe.get_installed_apps())
	seeded = set(_get_json("seeded_apps", default=[]))
	todo = [app for app in KNOWN_APPS if app in installed and app not in seeded]
	if not todo:
		return

	doc = frappe.get_single(SETTINGS)
	existing = {(row.app or "").strip() for row in doc.apps}
	for app in todo:
		if app not in existing:
			defaults = KNOWN_APPS[app]
			doc.append(
				"apps",
				{
					"app": app,
					"brand_name": defaults["brand_name"],
					"brand_name_ar": defaults["brand_name_ar"],
					"source_name": defaults["source_name"],
				},
			)
		seeded.add(app)

	doc.seeded_apps = json.dumps(sorted(seeded))
	doc.flags.skip_apply = True  # the caller applies the brand afterwards
	doc.flags.ignore_permissions = True
	doc.save()


def apply_brand():
	clear_brand_cache()
	brand = get_brand()
	if not brand.enabled:
		remove_brand()
		return

	system_lang = frappe.db.get_single_value("System Settings", "language") or "en"
	label = name_for(system_lang, brand)

	wanted = [
		("Navbar Settings", "app_logo", brand.mark, False),
		("Website Settings", "favicon", brand.favicon, False),
		("Website Settings", "splash_image", brand.mark, False),
		("Website Settings", "app_name", label, False),
		("System Settings", "app_name", label, False),
		("System Settings", "disable_standard_email_footer", 1, True),
	]

	# Frappe CRM has its own official branding settings.
	crm = installed_brand_apps(brand).get("crm")
	if crm and frappe.db.exists("DocType", "FCRM Settings"):
		crm_icon = crm["mark"] if crm["mark"].startswith(("/files/", "http")) else default_icon("crm")
		crm_favicon = default_icon("crm", 180) if crm_icon.endswith(".svg") else crm_icon
		wanted += [
			("FCRM Settings", "brand_name", app_label(crm, system_lang), False),
			("FCRM Settings", "brand_logo", crm_icon, False),
			("FCRM Settings", "favicon", crm_favicon, False),
		]

	for doctype, field, value, also_default in wanted:
		fixed_logo = (doctype, field) in {
			("Navbar Settings", "app_logo"),
			("Website Settings", "favicon"),
			("Website Settings", "splash_image"),
		}
		_set_setting(doctype, field, value, also_default, force=fixed_logo)

	# Settings the brand no longer manages (e.g. the CRM row was removed): put them back.
	backup = _get_json("previous_settings")
	keep = {f"{doctype}|{field}" for doctype, field, _value, _default in wanted}
	for key in [k for k in backup if k not in keep]:
		_restore_setting(key, backup.pop(key))
	_set_json("previous_settings", backup)

	sync_translations(brand)
	_clear_caches()


def remove_brand():
	for key, entry in _get_json("previous_settings").items():
		_restore_setting(key, entry)
	_set_json("previous_settings", {})

	for name in _get_json("managed_translations", default=[]):
		if frappe.db.exists("Translation", name):
			frappe.delete_doc("Translation", name, ignore_permissions=True, force=True)
	_set_json("managed_translations", [])

	_clear_caches()


def _restore_setting(key, entry):
	doctype, field = key.split("|", 1)
	if not frappe.db.exists("DocType", doctype):
		return
	current = frappe.db.get_single_value(doctype, field)
	# Restore only if nobody changed the value after the brand set it.
	if str(current or "") == str(entry.get("ours") or ""):
		frappe.db.set_single_value(doctype, field, entry.get("previous"))
		if entry.get("default"):
			frappe.db.set_default(field, entry.get("previous"))


# ------------------------------------------------------------------
# Settings with backup
# ------------------------------------------------------------------
def _set_setting(doctype, field, value, also_default=False, force=False):
	if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).has_field(field):
		return
	backup = _get_json("previous_settings")
	key = f"{doctype}|{field}"
	current = frappe.db.get_single_value(doctype, field)
	entry = backup.get(key)

	# Someone changed this setting by hand after the brand set it: their value stays.
	if entry and str(current or "") != str(entry.get("ours") or ""):
		if not force:
			return
		# Keep a later manual value for restoration when branding is disabled.
		entry["previous"] = current

	if not entry:
		entry = backup[key] = {"previous": current, "default": also_default}
	entry["ours"] = value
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
# Translations: "ERPNext" / "Frappe HR" ... -> brand names, in every language in use
# ------------------------------------------------------------------
def _languages_in_use():
	langs = {"en", "ar", frappe.db.get_single_value("System Settings", "language") or "en"}
	langs.update(l for l in frappe.get_all("User", pluck="language", distinct=True) if l)
	return sorted(l for l in langs if frappe.db.exists("Language", l))


def _replacements(brand):
	"""(source, english, arabic) for every installed app that has text to replace.

	Longest source first, so "Frappe HR" is handled before any shorter name.
	"""
	pairs = []
	for entry in installed_brand_apps(brand).values():
		if entry.get("source_name"):
			pairs.append((entry["source_name"], entry["brand_name"], entry["brand_name_ar"]))
	return sorted(pairs, key=lambda p: len(p[0]), reverse=True)


def _source_messages(sources):
	"""(msgid, context) pairs from every installed app's catalog that mention any source name."""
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
			if msgid and any(source in msgid for source in sources):
				found.add((msgid, message.context or ""))
	# Labels that live in shipped records rather than in code (onboarding titles,
	# workspace names ...). They are shown through the translator too.
	for doctype, fields in DB_LABELS.items():
		if not frappe.db.exists("DocType", doctype):
			continue
		meta_fields = {df.fieldname for df in frappe.get_meta(doctype).fields}
		for field in (f for f in fields if f in meta_fields):
			for value in frappe.get_all(doctype, pluck=field, distinct=True):
				if value and any(source in value for source in sources):
					found.add((value, ""))

	# The bare names are always covered, even if no catalog lists them.
	found.update((source, "") for source in sources)
	return found


DB_LABELS = {
	"Module Onboarding": ["title", "subtitle", "success_message"],
	"Onboarding Step": ["title", "description"],
	"Workspace": ["title", "label"],
	"Workspace Sidebar": ["title"],
}


def _rebrand_text(text, replacements, arabic):
	"""Replace each source name once, without touching names already inserted."""
	tokens = {}
	for i, (source, english, arabic_name) in enumerate(replacements):
		if source in text:
			token = f"\x00{i}\x00"
			text = text.replace(source, token)
			tokens[token] = arabic_name if arabic else english
	for token, value in tokens.items():
		text = text.replace(token, value)
	return text


def sync_translations(brand=None):
	from frappe.translate import get_translations_from_apps

	brand = brand or get_brand()
	replacements = _replacements(brand)
	sources = [source for source, _en, _ar in replacements]
	messages = _source_messages(sources) if sources else set()

	managed = set(_get_json("managed_translations", default=[]))
	keep = set()

	for lang in _languages_in_use():
		arabic = is_arabic(lang)
		app_translations = get_translations_from_apps(lang)

		for msgid, context in messages:
			key = f"{msgid}:{context}" if context else msgid
			translated = app_translations.get(key) or app_translations.get(msgid)
			if msgid in sources:
				# The bare product name: always the brand name of this language.
				text = _rebrand_text(msgid, replacements, arabic)
			elif translated:
				text = _rebrand_text(translated, replacements, arabic)
			else:
				# No translation in this language: the sentence stays English,
				# so it gets the English brand name.
				text = _rebrand_text(msgid, replacements, False)

			if text == (translated or msgid):
				continue  # already translated without the old names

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
