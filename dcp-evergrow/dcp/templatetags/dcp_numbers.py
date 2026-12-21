"""تنسيق الأرقام للعرض: من غير أي علامات لغة، وعدد عشري ثابت."""

from django import template

register = template.Library()


@register.filter
def fixed(value, digits=4):
    """رقم بعدد عشري ثابت، زي 2.5000، من غير فواصل عربية."""
    if value is None or value == "":
        return "—"
    try:
        places = int(digits)
    except (TypeError, ValueError):
        places = 4
    try:
        return f"{float(value):.{places}f}"
    except (TypeError, ValueError):
        return str(value)
