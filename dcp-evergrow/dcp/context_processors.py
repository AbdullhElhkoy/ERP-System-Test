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
