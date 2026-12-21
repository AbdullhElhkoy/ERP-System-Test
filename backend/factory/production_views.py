"""قسم الإنتاج: المصنع يستلم الخام المصروف له، يسجّل التفاعل، ثم المنتج النهائي، ثم التعبئة."""

import json
from decimal import Decimal
from functools import wraps

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import user_passes_test
from django.db import transaction
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language, gettext_lazy as _

from core.notify import notify_next, notify_stage_work
from employees.models import ShiftType
from plants.models import Plant
from warehousing.raw_materials.models import InventoryTransaction

from .models import (
    ProductionBatch, PackingRecord, ProcessStage, ProcessReading, ProcessAnalysisResult,
    Tank, TestDefinition, OutputPoint, OutputReading, Ton, TonGradeAssignment,
    Grade, PackingType, PackingLocation,
)
from .plant_material import plant_material_movements, plant_material_rows, plant_material_total
from .shift_resolver import shift_for_user

STAGE_PERMS = {
    "plant_receipt": "factory.plant_receipt",
    "reaction": "factory.record_reaction",
    "product": "factory.record_product",
    "packing": "factory.record_packing",
}

CHAIN_WAIT = {
    ProductionBatch.STATUS_RECEIVED: ("في انتظار قراءة التفاعل", "waiting for the reaction reading"),
    ProductionBatch.STATUS_REACTED: ("في انتظار تسجيل المنتج النهائي", "waiting for the finished product"),
    ProductionBatch.STATUS_PRODUCED: ("في انتظار التعبئة", "waiting for packing"),
    ProductionBatch.STATUS_PACKED: ("اتعبأت", "packed"),
}


def _pick(pair):
    return pair[0] if get_language() == "ar" else pair[1]


def _allowed(user, key):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.has_perm(STAGE_PERMS[key])


def stage_required(key):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/admin/login/?next={request.path}")
            if not _allowed(request.user, key):
                return render(request, "factory/production_no_access.html", status=403)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def _title(text):
    if get_language() == "ar":
        return text
    from factory.templatetags.cfx_i18n import PROD_EN
    return PROD_EN.get(text, text)


def _admin_context(request, **extra):
    ctx = {**admin.site.each_context(request)}
    ctx.update(extra)
    return ctx


def chain_turn(batch):
    """المرحلة اللي دورها الآن، واللي تحته الشحنة بتستناه."""
    if batch.status == ProductionBatch.STATUS_RECEIVED:
        return "reaction", CHAIN_WAIT[ProductionBatch.STATUS_RECEIVED]
    if batch.status == ProductionBatch.STATUS_REACTED:
        return "product", CHAIN_WAIT[ProductionBatch.STATUS_REACTED]
    if batch.status == ProductionBatch.STATUS_PRODUCED:
        return "packing", CHAIN_WAIT[ProductionBatch.STATUS_PRODUCED]
    return None, CHAIN_WAIT[ProductionBatch.STATUS_PACKED]


def batch_row(batch, stage_key):
    turn, label = chain_turn(batch)
    return {
        "id": batch.pk,
        "material": batch.material.material_name,
        "quantity": str(batch.quantity_tons),
        "received_at": timezone.localtime(batch.received_at).strftime("%Y-%m-%d %H:%M"),
        "shift": batch.shift.shift_type_name if batch.shift_id else "—",
        "locked": turn != stage_key,
        "wait": _pick(label) if turn != stage_key else "",
    }


def _current_plant(request):
    plant_id = request.GET.get("plant") or request.session.get("production_plant_id")
    plant = Plant.objects.filter(pk=plant_id).first() if plant_id else None
    if not plant:
        plant = (
            Plant.objects.filter(production_batches__isnull=False).distinct().first()
            or Plant.objects.first()
        )
    if plant:
        request.session["production_plant_id"] = plant.pk
    return plant


@staff_member_required
def production_hub(request):
    plant = _current_plant(request)
    batches = ProductionBatch.objects.filter(plant=plant) if plant else ProductionBatch.objects.none()
    issues_without_batch = InventoryTransaction.objects.filter(
        movement_type=InventoryTransaction.MOVEMENT_OUT, plant=plant, production_batches__isnull=True
    ) if plant else InventoryTransaction.objects.none()

    stages = [
        {
            "key": "plant_receipt",
            "title": "استلام المصنع",
            "owner": "أمين مخزن المصنع",
            "desc": "يستلم الخام الذي صرفه المخزن للمصنع ويفتح به دفعة إنتاج.",
            "stats": [
                ("جاهز للاستلام", issues_without_batch.count()),
                ("دفعات مفتوحة", batches.exclude(status=ProductionBatch.STATUS_PACKED).count()),
            ],
            "links": [("استلام الخام", reverse("factory:plant_receipt"))],
        },
        {
            "key": "reaction",
            "title": "التفاعل",
            "owner": "التشغيل",
            "desc": "يسجّل قراءة التفاعل على التنك مع نتائج الاختبارات.",
            "stats": [
                ("جاهز للقراءة", batches.filter(status=ProductionBatch.STATUS_RECEIVED).count()),
                ("في انتظار الاستلام", issues_without_batch.count()),
            ],
            "links": [("قراءة التفاعل", reverse("factory:reaction_entry"))],
        },
        {
            "key": "product",
            "title": "المنتج النهائي",
            "owner": "التشغيل",
            "desc": "يسجّل المنتج النهائي من السيلو بالوزن والدرجة الموحّدة.",
            "stats": [
                ("جاهز للتسجيل", batches.filter(status=ProductionBatch.STATUS_REACTED).count()),
                ("في انتظار التفاعل", batches.filter(status=ProductionBatch.STATUS_RECEIVED).count()),
            ],
            "links": [("تسجيل المنتج النهائي", reverse("factory:product_entry"))],
        },
        {
            "key": "packing",
            "title": "التعبئة",
            "owner": "التعبئة",
            "desc": "يعبّئ المنتج ويسجّل نوع التعبئة ومكانها وعدد الشكاير والوزن.",
            "stats": [
                ("جاهز للتعبئة", batches.filter(status=ProductionBatch.STATUS_PRODUCED).count()),
                ("في انتظار المنتج", batches.filter(status=ProductionBatch.STATUS_REACTED).count()),
            ],
            "links": [
                ("تسجيل التعبئة", reverse("factory:packing_entry")),
                ("بيانات الإنتاج", reverse("factory:production_data")),
            ],
        },
    ]

    if get_language() != "ar":
        from factory.templatetags.cfx_i18n import PROD_EN
        for stage in stages:
            stage["title"] = PROD_EN.get(stage["title"], stage["title"])
            stage["owner"] = PROD_EN.get(stage["owner"], stage["owner"])
            stage["desc"] = PROD_EN.get(stage["desc"], stage["desc"])
            stage["stats"] = [(PROD_EN.get(label, label), value) for label, value in stage["stats"]]
            stage["links"] = [(PROD_EN.get(label, label), url) for label, url in stage["links"]]

    context = _admin_context(
        request,
        title=_title("الإنتاج"),
        plant=plant,
        stages=stages,
        data_url=reverse("factory:production_data"),
        hub_url=reverse("factory:production_hub"),
        available_tons=f"{batches.filter(status=ProductionBatch.STATUS_RECEIVED).aggregate(t=Sum('quantity_tons'))['t'] or 0:,.3f}",
        material_rows=plant_material_rows(plant),
        material_total=plant_material_total(plant),
        material_movements=plant_material_movements(plant),
    )
    return render(request, "factory/production_hub.html", context)


@stage_required("plant_receipt")
@staff_member_required
def plant_receipt(request):
    plant = _current_plant(request)
    issues = InventoryTransaction.objects.filter(
        movement_type=InventoryTransaction.MOVEMENT_OUT, plant=plant
    ).select_related("material", "storage").order_by("-transaction_date")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        issue = issues.filter(pk=payload.get("issue_id"), production_batches__isnull=True).first()
        if not issue:
            return JsonResponse({"status": "error", "message": "الصرف ده اتستلم قبل كده أو مش للمصنع ده"}, status=400)

        try:
            quantity = Decimal(str(payload.get("quantity_tons") or issue.quantity_tons))
        except Exception:
            return JsonResponse({"status": "error", "message": "الكمية غير صحيحة"}, status=400)
        if quantity <= 0:
            return JsonResponse({"status": "error", "message": "الكمية لازم تكون أكبر من صفر"}, status=400)

        shift = ShiftType.objects.filter(pk=payload.get("shift_id")).first()
        if shift is None:
            shift, _letter = shift_for_user(request.user)

        batch = ProductionBatch.objects.create(
            plant=plant,
            material=issue.material,
            issue=issue,
            quantity_tons=quantity,
            shift=shift,
            received_at=timezone.now(),
            received_by=(payload.get("received_by") or str(request.user))[:100],
            notes=(payload.get("notes") or "").strip(),
        )
        notify_next(
            batch,
            title=f"استلم المصنع {quantity} طن {issue.material} — في انتظار قراءة التفاعل",
            body=f"اللوط {batch.pk} في {plant.plant_name}",
            plant=plant,
        )
        return JsonResponse({"status": "ok"})

    batches = ProductionBatch.objects.filter(plant=plant).select_related("material").order_by("-received_at")
    context = _admin_context(
        request,
        title=_title("استلام المصنع"),
        plant=plant,
        issues_json=[
            {
                "id": i.pk,
                "material": i.material.material_name,
                "quantity": str(i.quantity_tons),
                "date": timezone.localtime(i.transaction_date).strftime("%Y-%m-%d %H:%M"),
            }
            for i in issues
        ],
        chain_rows=[batch_row(b, "plant_receipt") for b in batches],
        shifts_json=[
            {"id": st.shift_type_id, "name": st.shift_type_name}
            for st in ShiftType.objects.all()
        ],
        default_shift_id=(shift_for_user(request.user)[0].pk if shift_for_user(request.user)[0] else ""),
        material_rows=plant_material_rows(plant),
        material_total=plant_material_total(plant),
        hub_url=reverse("factory:production_hub"),
    )
    return render(request, "factory/plant_receipt.html", context)


@stage_required("reaction")
@staff_member_required
def reaction_entry(request):
    plant = _current_plant(request)
    batches = ProductionBatch.objects.filter(plant=plant).select_related("material").order_by("-received_at")
    stages = ProcessStage.objects.filter(plant=plant, is_active=True)
    tanks = Tank.objects.filter(plant=plant)

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        batch = batches.filter(pk=payload.get("batch_id"), status=ProductionBatch.STATUS_RECEIVED).first()
        if not batch:
            return JsonResponse({"status": "error", "message": "الدفعة دي مش جاهزة للتفاعل — إما لسه ما استلمتش أو اتسجل تفاعلها"}, status=400)
        stage = stages.filter(pk=payload.get("stage_id")).first()
        if not stage:
            return JsonResponse({"status": "error", "message": "لازم تختار مرحلة التفاعل"}, status=400)

        with transaction.atomic():
            reading = ProcessReading.objects.create(
                plant=plant,
                stage=stage,
                tank=Tank.objects.filter(pk=payload.get("tank_id"), plant=plant).first(),
                batch=batch,
                sampled_at=timezone.now(),
                notes=(payload.get("notes") or "").strip(),
            )
            for test_id, value in (payload.get("results") or {}).items():
                if value in ("", None):
                    continue
                test = TestDefinition.objects.filter(pk=test_id, plant=plant).first()
                if not test:
                    continue
                try:
                    ProcessAnalysisResult.objects.create(reading=reading, test=test, result=Decimal(str(value)))
                except Exception:
                    continue
            batch.status = ProductionBatch.STATUS_REACTED
            batch.save(update_fields=["status"])
        notify_next(
            batch,
            title=f"اتسجلت قراءة تفاعل للوط {batch.pk} — في انتظار المنتج النهائي",
            body=f"في {plant.plant_name}",
            plant=plant,
        )
        return JsonResponse({"status": "ok"})

    context = _admin_context(
        request,
        title=_title("قراءة التفاعل"),
        plant=plant,
        batches_json=[batch_row(b, "reaction") for b in batches],
        stages_json=list(stages.values("id", "name")),
        tanks_json=list(tanks.values("id", "name")),
        tests_json=list(
            TestDefinition.objects.filter(plant=plant, scopes__contains=[TestDefinition.SCOPE_REACTION]).values("id", "name", "unit")
        ),
        hub_url=reverse("factory:production_hub"),
    )
    return render(request, "factory/reaction_entry.html", context)


@stage_required("product")
@staff_member_required
def product_entry(request):
    plant = _current_plant(request)
    batches = ProductionBatch.objects.filter(plant=plant).select_related("material").order_by("-received_at")
    grades = Grade.objects.filter(plant=plant, is_active=True)

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        batch = batches.filter(pk=payload.get("batch_id"), status=ProductionBatch.STATUS_REACTED).first()
        if not batch:
            return JsonResponse({"status": "error", "message": "الدفعة دي مش جاهزة لتسجيل المنتج — لازم يكون فيه قراءة تفاعل الأول"}, status=400)
        try:
            weight = Decimal(str(payload.get("weight_tons") or "0"))
        except Exception:
            return JsonResponse({"status": "error", "message": "الوزن غير صحيح"}, status=400)
        if weight <= 0:
            return JsonResponse({"status": "error", "message": "الوزن لازم يكون أكبر من صفر"}, status=400)

        grade = grades.filter(pk=payload.get("grade_id")).first()
        if not grade:
            return JsonResponse({"status": "error", "message": "لازم تختار الدرجة الموحّدة"}, status=400)

        point = OutputPoint.objects.filter(plant=plant, pk=payload.get("output_point_id")).first()
        if not point:
            point, _ = OutputPoint.objects.get_or_create(plant=plant, code="FP", defaults={"name": "المنتج النهائي"})

        with transaction.atomic():
            reading = OutputReading.objects.create(
                plant=plant,
                output_point=point,
                batch=batch,
                sampled_at=timezone.now(),
                notes=(payload.get("notes") or "").strip(),
            )
            ton = Ton.objects.create(
                plant=plant,
                output_reading=reading,
                weight=weight,
                production_date=timezone.localdate(),
                status=Ton.STATUS_GRADED,
            )
            TonGradeAssignment.objects.create(ton=ton, primary_grade=grade, assigned_by=request.user)
            batch.status = ProductionBatch.STATUS_PRODUCED
            batch.save(update_fields=["status"])
        notify_next(
            batch,
            title=f"اتسجل المنتج النهائي للوط {batch.pk} ({weight} طن) — في انتظار التعبئة",
            body=f"في {plant.plant_name}",
            plant=plant,
        )
        return JsonResponse({"status": "ok", "ton_code": ton.code})

    context = _admin_context(
        request,
        title=_title("تسجيل المنتج النهائي"),
        plant=plant,
        batches_json=[batch_row(b, "product") for b in batches],
        grades_json=list(grades.values("id", "code")),
        points_json=list(OutputPoint.objects.filter(plant=plant).values("id", "code", "name")),
        hub_url=reverse("factory:production_hub"),
    )
    return render(request, "factory/product_entry.html", context)


@stage_required("packing")
@staff_member_required
def packing_entry(request):
    plant = _current_plant(request)
    batches = ProductionBatch.objects.filter(plant=plant).select_related("material").order_by("-received_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        batch = batches.filter(pk=payload.get("batch_id"), status=ProductionBatch.STATUS_PRODUCED).first()
        if not batch:
            return JsonResponse({"status": "error", "message": "الدفعة دي مش جاهزة للتعبئة — لازم يتسجل منتجها النهائي الأول"}, status=400)

        try:
            weight = Decimal(str(payload.get("weight_tons") or "0"))
        except Exception:
            return JsonResponse({"status": "error", "message": "الوزن غير صحيح"}, status=400)
        if weight <= 0:
            return JsonResponse({"status": "error", "message": "الوزن لازم يكون أكبر من صفر"}, status=400)

        packing_type = PackingType.objects.filter(pk=payload.get("packing_type_id"), plant=plant).first()
        if not packing_type:
            return JsonResponse({"status": "error", "message": "لازم تختار نوع التعبئة"}, status=400)

        ton = Ton.objects.filter(plant=plant, output_reading__batch=batch).order_by("-created_at").first()
        PackingRecord.objects.create(
            batch=batch,
            ton=ton,
            packing_type=packing_type,
            packing_location=PackingLocation.objects.filter(pk=payload.get("packing_location_id"), plant=plant).first(),
            bags=payload.get("bags") or None,
            weight_tons=weight,
            packed_at=timezone.now(),
            packed_by=(payload.get("packed_by") or str(request.user))[:100],
            notes=(payload.get("notes") or "").strip(),
        )
        batch.status = ProductionBatch.STATUS_PACKED
        batch.save(update_fields=["status"])
        notify_stage_work(
            "quality_batch",
            f"اللوط {batch.pk} اتعبيأ ({weight} طن {packing_type.name}) — جاهز لاعتماد الجودة كباتش",
            body=f"في {plant.plant_name}",
            obj=batch,
            plant=plant,
        )
        return JsonResponse({"status": "ok"})

    context = _admin_context(
        request,
        title=_title("تسجيل التعبئة"),
        plant=plant,
        batches_json=[batch_row(b, "packing") for b in batches],
        packing_types_json=list(PackingType.objects.filter(plant=plant).values("id", "name")),
        packing_locations_json=list(PackingLocation.objects.filter(plant=plant).values("id", "name")),
        hub_url=reverse("factory:production_hub"),
    )
    return render(request, "factory/packing_entry.html", context)


@staff_member_required
def production_data(request):
    plant = _current_plant(request)
    batches = (
        ProductionBatch.objects.filter(plant=plant)
        .select_related("material")
        .prefetch_related("reaction_readings", "output_readings__tons", "packing_records")
        .order_by("-received_at")
    )
    rows = []
    for b in batches:
        ton = Ton.objects.filter(plant=plant, output_reading__batch=b).order_by("-created_at").first()
        grade = (
            TonGradeAssignment.objects.filter(ton=ton).select_related("primary_grade").first() if ton else None
        )
        packing = b.packing_records.order_by("-packed_at").first()
        rows.append(
            {
                "batch": b,
                "readings": b.reaction_readings.count(),
                "ton": ton,
                "grade": grade.primary_grade if grade else None,
                "packing": packing,
                "wait": _pick(chain_turn(b)[1]),
            }
        )

    produced = sum((r["ton"].weight for r in rows if r["ton"]), Decimal("0"))
    packed = sum((r["packing"].weight_tons for r in rows if r["packing"]), Decimal("0"))
    by_grade = {}
    for r in rows:
        if r["grade"]:
            key = r["grade"].code
            by_grade[key] = by_grade.get(key, Decimal("0")) + (r["ton"].weight if r["ton"] else Decimal("0"))
    by_packing = {}
    for r in rows:
        if r["packing"] and r["packing"].packing_type:
            key = r["packing"].packing_type.name
            by_packing[key] = by_packing.get(key, Decimal("0")) + r["packing"].weight_tons

    context = _admin_context(
        request,
        title=_title("بيانات الإنتاج"),
        plant=plant,
        rows=rows,
        produced_tons=produced,
        packed_tons=packed,
        by_grade=by_grade,
        by_packing=by_packing,
        batch_count=len(rows),
        hub_url=reverse("factory:production_hub"),
    )
    return render(request, "factory/production_data.html", context)


@staff_member_required
def production_lot(request, batch_id):
    """كارت اللوط: كل حاجة عن اللوط في شاشة واحدة — الوردية، القراءات، الأطنان،
    التعبئة، العينات وقرارها، باتش الجودة وتخصيصه، والشحنات."""
    from django.shortcuts import get_object_or_404
    from django.contrib.contenttypes.models import ContentType

    from lab.models import Sample
    from orders.models import Shipment

    from plants.scoping import company_lookup

    batch = get_object_or_404(
        ProductionBatch.objects.select_related("plant", "material", "shift", "issue"),
        pk=batch_id,
        **company_lookup(request),
    )

    readings = (
        ProcessReading.objects.filter(batch=batch)
        .select_related("stage", "tank", "shift").order_by("sampled_at")
    )
    tons = (
        Ton.objects.filter(output_reading__batch=batch)
        .select_related("production_shift").order_by("production_date")
    )
    packing = (
        PackingRecord.objects.filter(batch=batch)
        .select_related("packing_type", "packing_location").order_by("-packed_at")
    )
    ct = ContentType.objects.get_for_model(ProductionBatch)
    samples = (
        Sample.objects.filter(content_type=ct, object_id=batch.pk)
        .select_related("packing_type", "quality_decision").order_by("-created_at")
    )
    quality_batch = getattr(batch, "quality_batch", None)
    allocations = quality_batch.order_allocations.select_related("order") if quality_batch else []
    shipments = (
        Shipment.objects.filter(batch=quality_batch).select_related("order")
        if quality_batch else Shipment.objects.none()
    )

    from .sampling import required_samples

    required, breakdown = required_samples(batch)

    context = _admin_context(
        request,
        title=_title("كارت اللوط"),
        batch=batch,
        readings=readings,
        tons=tons,
        packing=packing,
        samples=samples,
        quality_batch=quality_batch,
        allocations=allocations,
        shipments=shipments,
        required_samples=required,
        sample_breakdown=breakdown,
        drawn=samples.count(),
        photos_url=f"/photos/?kind=lot&id={batch.pk}",
        messages_url=f"/messages/?kind=lot&id={batch.pk}",
        hub_url=reverse("factory:production_hub"),
        plant=batch.plant,
    )
    return render(request, "factory/production_lot.html", context)
