"""إعدادات العينات: كم وحدة تُسحب منها العينة الواحدة لكل نوع تعبئة في كل مصنع."""

import json

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.translation import get_language

from plants.models import Plant

from .models import PackingType, SamplingRule


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _ctx(request, **extra):
    context = admin.site.each_context(request)
    context.update(extra)
    return context


@staff_member_required
def sampling_rules(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        plant = Plant.objects.filter(pk=payload.get("plant_id")).first()
        if plant is None:
            return JsonResponse({"status": "error", "message": _t("المصنع غير موجود", "Plant not found")}, status=404)

        saved = 0
        for row in payload.get("rows", []):
            packing = PackingType.objects.filter(pk=row.get("packing_type_id"), plant=plant).first()
            if packing is None:
                continue
            try:
                value = int(row.get("units_per_sample") or 1)
            except (TypeError, ValueError):
                value = 1
            if value < 1:
                value = 1
            SamplingRule.objects.update_or_create(
                plant=plant, packing_type=packing, defaults={"units_per_sample": value},
            )
            saved += 1
        return JsonResponse({"status": "ok", "saved": saved})

    plant_id = request.GET.get("plant")
    plants = list(Plant.objects.all().order_by("plant_name"))
    plant = next((p for p in plants if str(p.pk) == str(plant_id)), None) or (plants[0] if plants else None)

    rows = []
    if plant is not None:
        rules = {r.packing_type_id: r.units_per_sample for r in SamplingRule.objects.filter(plant=plant)}
        for packing in PackingType.objects.filter(plant=plant).order_by("id"):
            rows.append({
                "id": packing.pk,
                "name": packing.name,
                "units_per_sample": rules.get(packing.pk, 1),
            })

    context = _ctx(
        request,
        title=_t("قواعد سحب العينات", "Sampling rules"),
        plant=plant,
        plants=[{"id": p.pk, "name": p.plant_name} for p in plants],
        rows=rows,
    )
    return render(request, "factory/sampling_rules.html", context)
