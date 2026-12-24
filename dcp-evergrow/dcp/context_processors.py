"""قيم بتوصل لكل الصفحات: الثيم المختار."""


def theme(request):
    """الثيم اللي المستخدم اختاره — نهاري لو مفيش اختيار."""
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {"theme": "light"}
    chosen = getattr(user, "theme", "") or "light"
    return {"theme": chosen if chosen in ("light", "dark") else "light"}


def sales_notices(request):
    """إشعارات إخطارات المبيعات اللي المستخدم لسه ما قفلها.

    الإشعار بيظهر لكل المستخدمين، وبيفضل ظاهر لحد ما كل واحد يدوس «تم».
    """
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {}
    from dcp.models import SalesNotice

    notices = list(
        SalesNotice.objects.exclude(seen_by__user=user)
        .select_related("actor")
        .order_by("-created_at")[:15]
    )
    if not notices:
        return {}
    return {
        "sales_notices": notices,
        "sales_notice_ids": ",".join(str(notice.pk) for notice in notices),
    }


def chat_unread(request):
    """عداد الشات في الهيدر: رسايل لسه ما اتقريتش في الغرف اللي المستخدم شايفها."""
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {}
    from dcp.models import ChatRoom
    from dcp.views import _chat_rooms

    try:
        total = sum(row["unread"] for row in _chat_rooms(user))
    except Exception:
        total = 0
    return {"chat_unread": total}


def nav(request):
    """شريط التنقل: المسار والأسماء اللي بتتعرض في كل الصفحات."""
    from dcp import nav as navmod

    return {
        "nav_crumbs": navmod.crumbs(request),
        "nav_title": navmod.title(request),
        "nav_up": navmod.up_url(request),
    }
