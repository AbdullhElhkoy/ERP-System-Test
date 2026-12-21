"""تنسيق الأرقام للعرض: من غير أي علامات لغة، وعدد عشري ثابت."""

from decimal import Decimal, InvalidOperation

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


@register.filter
def class_label(value):
    """التصنيف زي ما بيتكتب: G+Y مش GY."""
    from dcp.models import CLASS_LABELS

    if not value:
        return "—"
    return CLASS_LABELS.get(str(value), str(value))


@register.filter
def trimnum(value):
    """رقم من غير أصفار زيادة: 3.8 مش 3.8000، و1650 مش 1650.0000."""
    if value is None or value == "":
        return "—"
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    number = number.normalize()
    if number == number.to_integral_value():
        return str(number.quantize(Decimal(1)))
    return format(number, "f")


@register.filter
def colour_reason(bag):
    """سبب اللون على البجزة: من علامة COLOR (أبيض أو أحمر)."""
    from dcp.views import _colour_reason

    if bag is None:
        return ""
    return _colour_reason(bag)

@register.filter
def get_key(mapping, key):
    """قيمة من قاموس بمفتاح متغير — للقوالب اللي بتقرا حالة سطر."""
    if not mapping:
        return ""
    return mapping.get(key, "")
