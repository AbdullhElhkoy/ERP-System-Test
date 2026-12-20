"""شاشة تصفير النظام: عرض العدّادات، وتأكيد مكتوب، وتنفيذ مرة واحدة للسوبر يوزر."""

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.utils.translation import get_language

from .models import ResetAudit
from .reset import CONFIRM_PHRASE, collect_counts, run_reset, total_rows


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


@staff_member_required
def system_reset(request):
    if not request.user.is_superuser:
        raise PermissionDenied(_t("التصفير للسوبر يوزر بس", "Only a superuser can reset the system"))

    error = ""
    if request.method == "POST":
        phrase = (request.POST.get("confirm") or "").strip()
        if phrase != CONFIRM_PHRASE:
            error = _t(
                f"عبارة التأكيد مش مطابقة. اكتب «{CONFIRM_PHRASE}» بالظبط.",
                f"The confirmation phrase does not match. Type “{CONFIRM_PHRASE}” exactly.",
            )
        else:
            plants = 0
            try:
                from plants.models import Plant

                plants = Plant.objects.count()
            except Exception:
                plants = 0
            before, removed, sequences = run_reset(request.user, phrase)
            ResetAudit.objects.create(
                run_by=request.user,
                run_by_label=(request.user.get_full_name() or request.user.username)[:150],
                plants_removed=plants,
                rows_removed=removed,
                detail=" · ".join(f"{r['ar']}: {r['total']}" for r in before),
            )
            return redirect("/settings/reset/?done=1")

    rows = collect_counts()
    context = {
        **admin.site.each_context(request),
        "title": _t("تصفير النظام", "Reset the system"),
        "rows": rows,
        "total": total_rows(rows),
        "phrase": CONFIRM_PHRASE,
        "error": error,
        "done": request.GET.get("done") == "1",
        "last_runs": ResetAudit.objects.all()[:5],
    }
    return render(request, "core/reset.html", context)
