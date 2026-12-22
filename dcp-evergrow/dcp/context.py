"""قيم الواجهة العامة: لغة العرض واتجاهها."""

from django.conf import settings
from django.utils import translation


def ui_language(request):
    lang = translation.get_language() or settings.LANGUAGE_CODE
    user = getattr(request, "user", None)
    is_head = bool(
        user is not None
        and user.is_authenticated
        and getattr(user, "can_manage", False)
    )
    return {
        "ui_lang": lang,
        "ui_dir": "rtl" if lang.startswith("ar") else "ltr",
        # حدود المواصفة: الأدمن والمدير ورئيس القسم.
        "can_edit_limits": is_head,
    }
