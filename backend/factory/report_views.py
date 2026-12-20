"""تقارير الإنتاج: اللوطات والأطنان والتعبئة لكل مصنع، والورديات."""

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from plants.models import Plant

from .models import PackingRecord, ProductionBatch, QualityBatch, Ton


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


@staff_member_required
def production_report(request):
    try:
        days = int(request.GET.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    since = timezone.now() - timezone.timedelta(days=days)

    rows = []
    for plant in Plant.objects.all().order_by("plant_name"):
        lots = ProductionBatch.objects.filter(plant=plant, received_at__gte=since)
        packed = PackingRecord.objects.filter(batch__plant=plant, packed_at__gte=since)
        tons = Ton.objects.filter(plant=plant, production_date__gte=since.date())
        batches = QualityBatch.objects.filter(plant=plant, created_at__gte=since)
        rows.append({
            "plant": plant.plant_name,
            "lots": lots.count(),
            "received_tons": lots.aggregate(t=Sum("quantity_tons"))["t"] or 0,
            "tons_recorded": tons.count(),
            "tons_weight": tons.aggregate(t=Sum("weight"))["t"] or 0,
            "packed_tons": packed.aggregate(t=Sum("weight_tons"))["t"] or 0,
            "bags": packed.aggregate(t=Sum("bags"))["t"] or 0,
            "batches": batches.count(),
        })

    shifts = []
    for shift_name in (
        ProductionBatch.objects.filter(received_at__gte=since)
        .exclude(shift__isnull=True)
        .values_list("shift__shift_type_name", flat=True)
        .distinct()
    ):
        lots = ProductionBatch.objects.filter(received_at__gte=since, shift__shift_type_name=shift_name)
        shifts.append({
            "shift": shift_name,
            "lots": lots.count(),
            "tons": lots.aggregate(t=Sum("quantity_tons"))["t"] or 0,
        })

    context = {
        **admin.site.each_context(request),
        "title": _t("تقارير الإنتاج", "Production reports"),
        "rows": rows,
        "shifts": shifts,
        "days": days,
    }
    return render(request, "factory/report.html", context)
