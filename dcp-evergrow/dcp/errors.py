"""صفحات الأخطاء: بدل صفحة Django الجافة، صفحة عربي واضحة وفيها زرار تحديث."""

from django.shortcuts import redirect, render

LOGIN_PATH = "/login/"


def csrf_failure(request, reason=""):
    """فشل التحقق من CSRF.

    أغلب الحالات: الصفحة بقت قديمة أو المتصفح مش بيحفظ الكوكيز. لو العملية
    كانت تسجيل دخول، بنرجّعه لصفحة الدخول بصفحة جديدة بدل ما يتقفل في وشه،
    ولو رجعت تفشل تاني بنوريه الصفحة اللي بتشرح يعمل إيه.
    """
    referer = request.META.get("HTTP_REFERER") or ""
    if request.method == "POST" and request.path == LOGIN_PATH and "expired=1" not in referer:
        return redirect(LOGIN_PATH + "?expired=1")
    return render(request, "dcp/403.html", {"reason": reason}, status=403)


def permission_denied(request, exception=None):
    return render(request, "dcp/403.html", {"reason": ""}, status=403)


def not_found(request, exception=None):
    return render(request, "dcp/404.html", status=404)


def server_error(request):
    return render(request, "dcp/500.html", status=500)
