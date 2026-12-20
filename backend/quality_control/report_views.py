"""تقارير الجودة: العينات وقراراتها وتقارير عدم المطابقة لكل مصنع."""

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from lab.models import Sample
from plants.models import Plant

from .models import NonConformanceReport, QualityDecision


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


@staff_member_required
def quality_report(request):
    try:
        days = int(request.GET.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    since = timezone.now() - timezone.timedelta(days=days)

    rows = []
    for plant in Plant.objects.all().order_by("plant_name"):
        samples = Sample.objects.filter(plant=plant, created_at__gte=since)
        decisions = QualityDecision.objects.filter(sample__plant=plant, sample__created_at__gte=since)
        ncrs = NonConformanceReport.objects.filter(batch__plant=plant, opened_at__gte=since)
        rows.append({
            "plant": plant.plant_name,
            "samples": samples.count(),
            "decided": decisions.count(),
            "conform": decisions.filter(final_decision=QualityDecision.DECISION_CONFORM).count(),
            "deduction": decisions.filter(final_decision=QualityDecision.DECISION_CONFORM_WITH_DEDUCTION).count(),
            "reject": decisions.filter(final_decision=QualityDecision.DECISION_REJECT).count(),
            "hold": decisions.filter(final_decision=QualityDecision.DECISION_HOLD).count(),
            "ncr_open": ncrs.filter(closed_at__isnull=True).count(),
            "ncr_closed": ncrs.filter(closed_at__isnull=False).count(),
        })

    totals = {
        "samples": sum(r["samples"] for r in rows),
        "decided": sum(r["decided"] for r in rows),
        "reject": sum(r["reject"] for r in rows),
        "hold": sum(r["hold"] for r in rows),
        "ncr_open": sum(r["ncr_open"] for r in rows),
    }

    context = {
        **admin.site.each_context(request),
        "title": _t("تقارير الجودة", "Quality reports"),
        "rows": rows,
        "totals": totals,
        "days": days,
    }
    return render(request, "quality_control/report.html", context)
