"""شاشة سحب العينات: كل لوط، عيناته المطلوبة، وعدد الوحدات التي سُحبت منها كل عينة."""

import json

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.contenttypes.models import ContentType
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from factory.models import PackingType, ProductionBatch
from factory.sampling import required_samples
from plants.models import Plant

from .models import Sample


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _ctx(request, **extra):
    context = admin.site.each_context(request)
    context.update(extra)
    return context


def _drawn_count(batch):
    ct = ContentType.objects.get_for_model(ProductionBatch)
    return Sample.objects.filter(content_type=ct, object_id=batch.pk).count()


def _lot_row(batch):
    total, breakdown = required_samples(batch)
    return {
        "id": batch.pk,
        "material": batch.material.material_name,
        "quantity": str(batch.quantity_tons),
        "received_at": timezone.localtime(batch.received_at).strftime("%Y-%m-%d %H:%M"),
        "shift": batch.shift.shift_type_name if batch.shift_id else "",
        "required": total,
        "override": batch.required_samples_override,
        "drawn": _drawn_count(batch),
        "breakdown": breakdown,
    }


@staff_member_required
def lab_sampling(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        batch = ProductionBatch.objects.filter(pk=payload.get("batch_id")).first()
        if batch is None:
            return JsonResponse({"status": "error", "message": _t("اللوط غير موجود", "Lot not found")}, status=404)

        action = payload.get("action")

        if action == "override":
            raw = payload.get("required_samples")
            if raw in (None, ""):
                batch.required_samples_override = None
            else:
                try:
                    value = int(raw)
                except (TypeError, ValueError):
                    return JsonResponse({"status": "error", "message": _t("العدد غير صحيح", "Invalid number")}, status=400)
                if value < 0:
                    return JsonResponse({"status": "error", "message": _t("العدد غير صحيح", "Invalid number")}, status=400)
                batch.required_samples_override = value
            batch.save(update_fields=["required_samples_override"])
            return JsonResponse({"status": "ok"})

        if action == "sample":
            packing = PackingType.objects.filter(pk=payload.get("packing_type_id")).first()
            if packing is None:
                return JsonResponse({"status": "error", "message": _t("اختر نوع التعبئة", "Pick the packing type")}, status=400)
            try:
                units = int(payload.get("units_drawn") or 1)
            except (TypeError, ValueError):
                return JsonResponse({"status": "error", "message": _t("عدد الوحدات غير صحيح", "Invalid unit count")}, status=400)
            if units < 1:
                units = 1

            ct = ContentType.objects.get_for_model(ProductionBatch)
            count = Sample.objects.filter(content_type=ct, object_id=batch.pk).count()
            sample = Sample.objects.create(
                sample_code=f"SMP-{batch.pk:05d}-{count + 1:03d}",
                source_type="final_product",
                content_type=ct,
                object_id=batch.pk,
                plant=batch.plant,
                status=Sample.STATUS_COLLECTED,
                collected_at=timezone.now(),
                collected_by=request.user if request.user.is_authenticated else None,
                packing_type=packing,
                units_drawn=units,
                notes=(payload.get("notes") or "").strip(),
            )
            return JsonResponse({"status": "ok", "sample_code": sample.sample_code})

        return JsonResponse({"status": "error", "message": _t("إجراء غير معروف", "Unknown action")}, status=400)

    plant_id = request.GET.get("plant")
    plants = list(Plant.objects.all().order_by("plant_name"))
    plant = next((p for p in plants if str(p.pk) == str(plant_id)), None) or (plants[0] if plants else None)

    lots = []
    packings = []
    if plant is not None:
        batches = (
            ProductionBatch.objects.filter(plant=plant)
            .select_related("material", "shift").order_by("-received_at")[:100]
        )
        lots = [_lot_row(b) for b in batches]
        packings = [{"id": p.pk, "name": p.name} for p in PackingType.objects.filter(plant=plant).order_by("id")]

    context = _ctx(
        request,
        title=_t("سحب العينات", "Sampling"),
        plant=plant,
        plants=[{"id": p.pk, "name": p.plant_name} for p in plants],
        lots=lots,
        packings=packings,
    )
    return render(request, "lab/sampling.html", context)
