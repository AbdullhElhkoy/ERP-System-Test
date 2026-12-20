"""باتشات الجودة: اللوط بعد اعتماد الجودة، والمتاح منه بعد التخصيص للطلبيات."""

import json
from decimal import Decimal, InvalidOperation

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from core.notify import notify, notify_stage, notify_stage_work
from finished_products.models import Product

from .models import (
    Grade, PackingType, ProductionBatch, QualityBatch, Ton, TonGradeAssignment,
)


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _ctx(request, **extra):
    ctx = {**admin.site.each_context(request)}
    ctx.update(extra)
    return ctx


@staff_member_required
def quality_batches(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        if payload.get("action") == "approve":
            return _approve(request, payload)
        return JsonResponse({"status": "error", "message": _t("إجراء غير معروف", "Unknown action")}, status=400)

    batches = (
        QualityBatch.objects.select_related("plant", "product", "grade", "packing_type", "production_batch")
        .order_by("-created_at")
    )
    rows = []
    for b in batches:
        rows.append({
            "id": b.pk,
            "code": b.batch_code,
            "plant": b.plant.plant_name,
            "product": b.product.product_name if b.product_id else "—",
            "grade": str(b.grade) if b.grade_id else "—",
            "packing": b.packing_type.name if b.packing_type_id else "—",
            "tons": b.quantity_tons,
            "allocated": b.allocated_tons,
            "available": b.available_tons,
            "status": b.get_status_display(),
            "approved_at": b.approved_at,
            "allocated_flag": b.is_allocated,
        })

    lots = (
        ProductionBatch.objects.filter(status=ProductionBatch.STATUS_PACKED, quality_batch__isnull=True)
        .select_related("plant", "material", "shift")
        .order_by("-received_at")
    )
    from django.contrib.contenttypes.models import ContentType

    from lab.models import Sample

    from .sampling import required_samples

    lot_ct = ContentType.objects.get_for_model(ProductionBatch)
    lot_rows = []
    for lot in lots:
        samples = list(
            Sample.objects.filter(content_type=lot_ct, object_id=lot.pk)
            .select_related("quality_decision", "packing_type")
        )
        decision = next(
            (s.quality_decision for s in samples if getattr(s, "quality_decision", None) is not None), None
        )
        required, _breakdown = required_samples(lot)
        lot_rows.append({
            "id": lot.pk,
            "plant": lot.plant.plant_name,
            "plant_id": lot.plant_id,
            "material": lot.material.material_name,
            "tons": lot.quantity_tons,
            "received_at": lot.received_at,
            "shift": lot.shift.shift_type_name if lot.shift_id else "",
            "samples": len(samples),
            "required": required,
            "decision": decision.get_final_decision_display() if decision else "",
            "decision_code": decision.final_decision if decision else "",
            "decided_by": (
                decision.decided_by.get_full_name() or decision.decided_by.username
                if decision and decision.decided_by_id else ""
            ),
        })

    context = _ctx(
        request,
        title=_t("باتشات الجودة", "Quality batches"),
        rows=rows,
        lots=lot_rows,
        products=list(Product.objects.filter(is_active=True).values("id", "product_name")),
        grades=list(Grade.objects.values("id", "code")),
        packing_types=list(PackingType.objects.values("id", "name")),
        approved_total=sum((r["tons"] for r in rows if r["status"] == _t("معتمد", "معتمد")), Decimal("0")),
        free_total=sum((r["available"] for r in rows), Decimal("0")),
        allocated_total=sum((r["allocated"] for r in rows), Decimal("0")),
    )
    return render(request, "factory/quality_batches.html", context)


def _approve(request, payload):
    lot = (
        ProductionBatch.objects.filter(pk=payload.get("production_batch_id"))
        .select_related("plant", "material")
        .first()
    )
    if not lot:
        return JsonResponse({"status": "error", "message": _t("اللوط غير موجود", "Lot not found")}, status=404)
    if lot.status != ProductionBatch.STATUS_PACKED:
        return JsonResponse(
            {"status": "error", "message": _t("اللوط لسه ما اتعبيش — الباتش بيتعمل بعد التعبئة", "The lot is not packed yet")},
            status=400,
        )
    if QualityBatch.objects.filter(production_batch=lot).exists():
        return JsonResponse(
            {"status": "error", "message": _t("اللوط ده اتعمله باتش خلاص", "This lot already has a batch")}, status=400,
        )

    try:
        quantity = Decimal(str(payload.get("quantity_tons") or lot.quantity_tons or "0"))
    except (InvalidOperation, TypeError):
        return JsonResponse({"status": "error", "message": _t("الكمية غير صحيحة", "Invalid quantity")}, status=400)
    if quantity <= 0:
        return JsonResponse({"status": "error", "message": _t("الكمية لازم تكون أكبر من صفر", "Quantity must be positive")}, status=400)

    from django.contrib.contenttypes.models import ContentType

    from lab.models import Sample

    from .models import QualityBatch as _QB

    lot_ct = ContentType.objects.get_for_model(ProductionBatch)
    lot_samples = list(
        Sample.objects.filter(content_type=lot_ct, object_id=lot.pk).select_related("quality_decision")
    )
    sample_decisions = [s.quality_decision.final_decision for s in lot_samples if getattr(s, "quality_decision", None)]
    decisions = [d for d in sample_decisions if d]

    # القاعدة الذهبية: اللي دخل نتيجة التحليل ما يعتمدش الباتش لوحده
    if not request.user.is_superuser:
        from quality_control.services import results_entered_by_user

        entered = results_entered_by_user(lot_samples, request.user)
        if entered is not None:
            return JsonResponse(
                {"status": "error",
                 "message": _t("إنت اللي دخلت نتيجة عينة اللوط دي — القاعدة إن اللي يدخل النتيجة ما يعتمدش الباتش لوحده، لازم مستخدم تاني يعتمده",
                               "You entered this lot's sample results — the person who enters results cannot approve the batch alone; another user must approve it")},
                status=403,
            )

    status = payload.get("status") or QualityBatch.STATUS_APPROVED
    if status == _QB.STATUS_APPROVED:
        if not decisions:
            return JsonResponse(
                {"status": "error",
                 "message": _t("مفيش قرار جودة على عينة اللوط — سجّل قرار مراقبة الجودة الأول",
                               "The lot has no quality decision yet — record the QC decision first")},
                status=400,
            )
        if any(d in ("reject", "hold") for d in decisions):
            return JsonResponse(
                {"status": "error",
                 "message": _t("قرار الجودة على اللوط رفض أو حجز — ما ينفعش يعتمد كباتش، افتح تقرير عدم مطابقة",
                               "The lot's decision is reject or hold — it cannot be approved; open an NCR")},
                status=400,
            )
    if status not in dict(QualityBatch.STATUS_CHOICES):
        return JsonResponse({"status": "error", "message": _t("حالة غير معروفة", "Unknown status")}, status=400)

    product = Product.objects.filter(pk=payload.get("product_id")).first()
    grade = Grade.objects.filter(pk=payload.get("grade_id")).first()
    packing = PackingType.objects.filter(pk=payload.get("packing_type_id")).first()

    # الباتش بيورث درجة اللوط وتعبئته لو المستخدم ما اختارش — البيانات موجودة في اللوط نفسه
    if packing is None:
        record = lot.packing_records.select_related("packing_type").order_by("-packed_at").first()
        packing = record.packing_type if record and record.packing_type_id else None
    if grade is None:
        ton = Ton.objects.filter(plant=lot.plant, output_reading__batch=lot).order_by("-created_at").first()
        if ton:
            assignment = (
                TonGradeAssignment.objects.filter(ton=ton).select_related("primary_grade").first()
            )
            grade = assignment.primary_grade if assignment and assignment.primary_grade_id else None

    try:
        with transaction.atomic():
            batch = QualityBatch.objects.create(
                batch_code=f"QB-{lot.plant_id:02d}-{lot.pk:05d}",
                production_batch=lot,
                plant=lot.plant,
                product=product,
                grade=grade,
                packing_type=packing,
                quantity_tons=quantity,
                status=status,
                approved_at=timezone.now() if status == QualityBatch.STATUS_APPROVED else None,
                approved_by=request.user,
                notes=(payload.get("notes") or "").strip(),
            )
    except IntegrityError:
        return JsonResponse({"status": "error", "message": _t("اللوط ده اتعمله باتش خلاص", "This lot already has a batch")}, status=400)

    notify_stage_work(
        "allocation",
        f"باتش جودة جديد {batch.batch_code} — {batch.quantity_tons} طن من اللوط {lot.pk}",
        body="الباتش معتمد وجاهز للتخصيص لطلبية." if batch.status == QualityBatch.STATUS_APPROVED else "الباتش موقوف.",
        obj=batch,
        plant=batch.plant,
    )
    return JsonResponse({"status": "ok", "batch_code": batch.batch_code, "batch_id": batch.pk})


@staff_member_required
def quality_batch_coa(request, batch_id):
    """شهادة تحليل (COA) للباتش: بياناته، والطلبيات اللي اتخصّص لها، ونتائج تحليل لوطه."""
    from django.shortcuts import get_object_or_404, render

    from lab.models import Sample

    batch = get_object_or_404(
        QualityBatch.objects.select_related("plant", "product", "grade", "packing_type", "production_batch"),
        pk=batch_id,
    )
    sample = (
        Sample.objects.filter(content_type__model="productionbatch", object_id=batch.production_batch_id)
        .select_related("quality_decision")
        .order_by("-created_at")
        .first()
    )
    results = sample.test_results.all().order_by("test_name") if sample else []
    decision = getattr(sample, "quality_decision", None) if sample else None

    context = _ctx(
        request,
        title=_t("شهادة تحليل", "Certificate of analysis"),
        batch=batch,
        sample=sample,
        results=results,
        decision=decision,
        allocations=batch.order_allocations.select_related("order").all(),
        print_title=_t("شهادة تحليل كيميائي", "Certificate of analysis"),
        print_form_code="EV-QC-COA-01",
        print_doc_no=batch.batch_code,
    )
    return render(request, "factory/coa.html", context)
