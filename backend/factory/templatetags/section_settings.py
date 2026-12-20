"""Where the settings gear in a page header points.

Every section has its own settings: the warehouse sections have their own
settings hubs, and a section whose screens live in the admin uses that app's
own index. Nothing falls back to a global page, so a page whose section has
no settings simply shows no gear.
"""

from django import template
from django.urls import reverse

register = template.Library()

# A section of the warehouse has its own settings hub.
WAREHOUSE_SECTIONS = (
    ("/warehousing/raw-materials/", "warehousing:warehousing_settings"),
    ("/warehousing/spare-parts/", "warehousing:spare_parts_settings"),
    ("/warehousing/packaging-materials/", "warehousing:packaging_settings"),
    ("/warehousing/final-product/", "warehousing:final_products_settings"),
)

# Sections whose screens live under /<prefix>/, with the admin app that holds
# their definitions.
ADMIN_SECTIONS = (
    ("/factory/", "factory"),
    ("/hr/", "hr"),
    ("/it/", "it"),
)


def _admin_apps():
    from django.contrib import admin

    return {model._meta.app_label for model in admin.site._registry}


@register.simple_tag(takes_context=True)
def section_settings_url(context):
    request = context.get("request")
    if request is None:
        return ""
    path = request.path

    def _self_aware(url):
        # A page that is the settings hub already does not need a gear to itself.
        if url and url.rstrip("/") == path.rstrip("/"):
            return ""
        return url

    for prefix, url_name in WAREHOUSE_SECTIONS:
        if path.startswith(prefix):
            try:
                return _self_aware(reverse(url_name))
            except Exception:
                return ""

    for prefix, app_label in ADMIN_SECTIONS:
        if path.startswith(prefix):
            if app_label in _admin_apps():
                return reverse("admin:app_list", kwargs={"app_label": app_label})
            return ""

    if path.startswith("/admin/"):
        rest = path[len("/admin/"):].strip("/").split("/")
        app_label = rest[0] if rest else ""
        if app_label and app_label in _admin_apps():
            if len(rest) <= 1:
                return ""
            return reverse("admin:app_list", kwargs={"app_label": app_label})
        return ""

    return ""
