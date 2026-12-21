"""قيم الواجهة العامة: لغة العرض واتجاهها."""

from django.conf import settings
from django.utils import translation


def ui_language(request):
    lang = translation.get_language() or settings.LANGUAGE_CODE
    return {
        "ui_lang": lang,
        "ui_dir": "rtl" if lang.startswith("ar") else "ltr",
    }
