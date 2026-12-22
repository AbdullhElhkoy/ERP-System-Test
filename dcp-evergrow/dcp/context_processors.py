"""قيم بتوصل لكل الصفحات: الثيم المختار."""


def theme(request):
    """الثيم اللي المستخدم اختاره — نهاري لو مفيش اختيار."""
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return {"theme": "light"}
    chosen = getattr(user, "theme", "") or "light"
    return {"theme": chosen if chosen in ("light", "dark") else "light"}
