"""تقارير عدم المطابقة (NCR): فتح التقرير، متابعته، وقفله."""

import json
from decimal import Decimal, InvalidOperation

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from factory.models import QualityBatch

from .models import NonConformanceReport


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _ctx(request, **extra):
    ctx = {**admin.site.each_context(request)}
    ctx.update(extra)
    return ctx


@staff_member_required
def ncr_list(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        action = payload.get("action") or "open"

        if action == "close":
            ncr = NonConformanceReport.objects.filter(pk=payload.get("ncr_id")).first()
            if not ncr:
                return JsonResponse({"status": "error", "message": _t("التقرير غير موجود", "Report not found")}, status=404)
            if ncr.status == NonConformanceReport.STATUS_CLOSED:
                return JsonResponse({"status": "error", "message": _t("التقرير مقفول بالفعل", "Already closed")}, status=400)
            ncr.status = NonConformanceReport.STATUS_CLOSED
            ncr.closed_by = request.user
            ncr.closed_at = timezone.now()
            ncr.action_taken = (payload.get("action_taken") or ncr.action_taken or "").strip()
            ncr.save(update_fields=["status", "closed_by", "closed_at", "action_taken"])
            return JsonResponse({"status": "ok", "ncr": ncr.ncr_number})

        description = (payload.get("description") or "").strip()
        if not description:
            return JsonResponse({"status": "error", "message": _t("اكتب وصف الحالة", "Describe the case")}, status=400)

        batch = QualityBatch.objects.filter(pk=payload.get("batch_id")).first()
        quantity = None
        if payload.get("quantity_tons"):
            try:
                quantity = Decimal(str(payload.get("quantity_tons")))
            except (InvalidOperation, TypeError):
                return JsonResponse({"status": "error", "message": _t("الكمية غير صحيحة", "Invalid quantity")}, status=400)

        ncr = NonConformanceReport.objects.create(
            batch=batch,
            quantity_tons=quantity,
            description=description,
            root_cause=(payload.get("root_cause") or "").strip(),
            disposition=(payload.get("disposition") or "").strip(),
            opened_by=request.user,
        )
        from core.notify import notify_unassigned_stage, notify_stage_work

        notify_stage_work(
            "ncr",
            f"تقرير عدم مطابقة جديد {ncr.ncr_number}" + (f" على باتش {batch.batch_code}" if batch else ""),
            body=description[:200],
            obj=ncr,
            plant=getattr(batch, "plant", None),
            level="warning",
            kind="out_of_limit",
        )
        return JsonResponse({"status": "ok", "ncr": ncr.ncr_number})

    reports = NonConformanceReport.objects.select_related("batch", "order", "opened_by", "closed_by")[:200]
    context = _ctx(
        request,
        title=_t("تقارير عدم المطابقة", "Non-conformance reports"),
        reports=reports,
        batches=list(QualityBatch.objects.values("id", "batch_code")),
        dispositions=NonConformanceReport.DISPOSITION_CHOICES,
        open_count=sum(1 for r in reports if r.status == NonConformanceReport.STATUS_OPEN),
        closed_count=sum(1 for r in reports if r.status == NonConformanceReport.STATUS_CLOSED),
    )
    return render(request, "quality_control/ncr_list.html", context)


# ── قرار مراقبة الجودة على العينة ───────────────────────────────────────────

@staff_member_required
def quality_decisions(request):
    """العينات اللي جاهزة للقرار: نتائجها اتسجلت ومراقبة الجودة لسه ما قررتش."""
    from lab.models import Sample

    samples = (
        Sample.objects.filter(status__in=[Sample.STATUS_RESULTS_ENTERED, Sample.STATUS_READY_FOR_DECISION])
        .select_related("plant", "packing_type")
        .order_by("-created_at")[:200]
    )
    rows = [
        {
            "id": s.pk,
            "code": s.sample_code,
            "plant": s.plant.plant_name,
            "packing": s.packing_type.name if s.packing_type_id else "",
            "units": s.units_drawn or "",
            "status": s.get_status_display(),
        }
        for s in samples
    ]
    context = _ctx(
        request,
        title=_t("قرارات الجودة", "Quality decisions"),
        samples=rows,
    )
    return render(request, "quality_control/decisions.html", context)


@staff_member_required
def quality_decision(request, sample_id):
    """شاشة القرار: النتائج وحدودها، القرار المقترح من القواعد، والقرار النهائي بمبرره."""
    from lab.models import Sample, SampleTestResult

    from .models import QualityDecision
    from .services import (
        SeparationOfDuties, approve_decision, compute_suggested_decision, entered_results_by,
    )

    sample = Sample.objects.filter(pk=sample_id).select_related("plant", "packing_type").first()
    if sample is None:
        from django.shortcuts import redirect

        return redirect("quality_control:quality_decisions")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        decision = payload.get("final_decision")
        if decision not in dict(QualityDecision.DECISION_CHOICES):
            return JsonResponse({"status": "error", "message": _t("قرار غير معروف", "Unknown decision")}, status=400)
        reason = (payload.get("reason") or "").strip()
        if decision in (QualityDecision.DECISION_REJECT, QualityDecision.DECISION_HOLD) and not reason:
            return JsonResponse({"status": "error", "message": _t("الرفض أو الحجز لازم يكون مكتوب فيه السبب", "A rejection or hold needs a written reason")}, status=400)
        try:
            approve_decision(sample, request.user, decision, reason)
        except SeparationOfDuties:
            return JsonResponse(
                {"status": "error",
                 "message": _t("إنت اللي دخلت نتيجة التحليل دي — القاعدة إن اللي يدخل النتيجة ما يعتمدش القرار لوحده، لازم مستخدم تاني يعتمده",
                               "You entered this sample's results — the person who enters results cannot approve the decision alone; another user must approve it")},
                status=403,
            )
        except PermissionError:
            return JsonResponse({"status": "error", "message": _t("مش من صلاحيتك اعتماد القرار", "You cannot approve decisions")}, status=403)
        return JsonResponse({"status": "ok"})

    results = []
    for row in SampleTestResult.objects.filter(sample=sample):
        results.append({"test_name": row.test_name, "result": row.result})
    suggested, rule = compute_suggested_decision(sample)
    existing = getattr(sample, "quality_decision", None)
    sod_blocked = (not request.user.is_superuser) and entered_results_by(sample) == request.user

    context = _ctx(
        request,
        title=_t("قرار الجودة", "Quality decision"),
        sample=sample,
        lot=sample.source_object,
        results=results,
        suggested=suggested,
        suggested_rule=str(rule) if rule else "",
        existing=existing,
        sod_blocked=sod_blocked,
        decisions=list(QualityDecision.DECISION_CHOICES),
    )
    return render(request, "quality_control/decision.html", context)
