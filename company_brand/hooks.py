app_name = "company_brand"
app_title = "Company Brand"
app_publisher = "hyalsa"
app_description = "Nazim (ناظم) brand identity and theme for Frappe / ERPNext / HRMS / CRM"
app_email = "admin@example.com"
app_license = "mit"

# This app only changes how the system looks and what it is called.
# It does not touch any doctype logic, permissions, print formats or core files.

# ------------------------------------------------------------------
# Theme (CSS only re-colours design tokens; nothing is hidden)
# ------------------------------------------------------------------
app_include_css = ["/assets/company_brand/css/nazim_theme.css"]
web_include_css = ["/assets/company_brand/css/nazim_theme.css"]

# ------------------------------------------------------------------
# Favicon and splash for desk and website pages.
# `website_context` keeps the last installed app's value, so these
# replace the ERPNext ones without editing ERPNext.
# Website Settings (favicon / splash image) still wins if set by the user.
# ------------------------------------------------------------------
website_context = {
	"favicon": "/assets/company_brand/images/nazim-favicon.svg",
	"splash_image": "/assets/company_brand/images/nazim-mark.svg",
}
update_website_context = ["company_brand.branding.update_website_context"]

# ------------------------------------------------------------------
# Desk: app names and icons on the apps screen, dock and app switcher
# ------------------------------------------------------------------
boot_session = "company_brand.branding.boot_session"

# Single-page apps (Frappe HR mobile at /hrms, CRM at /crm, Helpdesk ...):
# swap tab title / home-screen name / icons in their HTML shell and link the theme.
after_request = ["company_brand.branding.after_request"]

override_whitelisted_methods = {
	"frappe.apps.get_apps": "company_brand.branding.get_apps",
}

# Brand strings for a language are created the first time someone uses it.
doc_events = {
	"User": {"on_update": "company_brand.install.on_language_change"},
	"System Settings": {"on_update": "company_brand.install.on_language_change"},
}

# ------------------------------------------------------------------
# Install / migrate / uninstall
# ------------------------------------------------------------------
after_install = "company_brand.install.after_install"
after_migrate = "company_brand.install.after_migrate"
before_uninstall = "company_brand.install.before_uninstall"
