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
    # إدارة المستخدمين: الأدمن بس. القيمة بتتحسب هنا عشان القايمة تخفيها عن الكل غيره.
    can_users = bool(
        user is not None
        and user.is_authenticated
        and getattr(user, "can_manage_users", False)
    )
    return {
        "ui_lang": lang,
        "ui_dir": "rtl" if lang.startswith("ar") else "ltr",
        # حدود المواصفة: الأدمن والمدير ورئيس القسم.
        "can_edit_limits": is_head,
        "can_manage_users": can_users,
    }
