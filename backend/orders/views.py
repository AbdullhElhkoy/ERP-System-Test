"""تخصيص الباتشات المعتمدة للطلبيات — نقطة الالتقاء بين مسار الإنتاج ومسار البيع."""

import json
from decimal import Decimal, InvalidOperation

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.translation import get_language

from core.notify import notify
from core.models import Notification
from factory.models import QualityBatch

from .models import OrderBatchAllocation, SalesOrder

OPEN_ORDER_STATUSES = [
    SalesOrder.STATUS_CONFIRMED,
    SalesOrder.STATUS_STOCK_RESERVED,
    SalesOrder.STATUS_PARTIAL_DELIVERY,
]
SHIPPED_STATUSES = [SalesOrder.STATUS_FULL_DELIVERY, SalesOrder.STATUS_CLOSED]

# أسماء قصيرة بالعربي لاختيارات الطلبية — النص الإنجليزي الطويل كان بيتقص جوه القائمة
GRADE_POLICY_AR = {
    "any": "أي درجة داخل نفس التصنيف",
    "fixed": "درجة محددة",
    "open_at_packing": "تُحدَّد عند التعبئة",
}
BATCH_SOURCE_AR = {
    "production": "إنتاج المصنع",
    "warehouse": "من المخزن",
}


def _labeled_choices(choices, arabic_map):
    """(value, label) بالعربي لو الواجهة عربية، وبالإنجليزي الأصلي غير كده."""
    from django.utils.translation import get_language

    if get_language() != "ar":
        return list(choices)
    return [(value, arabic_map.get(value, label)) for value, label in choices]


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _ctx(request, **extra):
    ctx = {**admin.site.each_context(request)}
    ctx.update(extra)
    return ctx


@staff_member_required
def batch_allocation(request):
    if request.method == "POST":
        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        action = payload.get("action") or "allocate"
        if action == "release":
            return _release(payload)
        return _allocate(request, payload)

    orders = SalesOrder.objects.filter(status__in=OPEN_ORDER_STATUSES).order_by("-created_at")
    order_rows = []
    for order in orders:
        allocations = list(
            order.batch_allocations.select_related("batch", "batch__plant").order_by("allocated_at")
        )
        allocated = sum((a.quantity for a in allocations), Decimal("0"))
        order_rows.append({
            "id": order.pk,
            "number": order.order_number,
            "customer": order.customer_name,
            "status": order.get_status_display(),
            "total": order.total_quantity,
            "allocated": allocated,
            "remaining": order.total_quantity - allocated,
            "allocations": [
                {
                    "id": a.pk,
                    "batch": a.batch.batch_code,
                    "plant": a.batch.plant.plant_name,
                    "quantity": a.quantity,
                }
                for a in allocations
            ],
        })

    batches = []
    for batch in QualityBatch.objects.filter(status=QualityBatch.STATUS_APPROVED).select_related("plant", "product"):
        available = batch.available_tons
        if available <= 0:
            continue
        batches.append({
            "id": batch.pk,
            "code": batch.batch_code,
            "plant": batch.plant.plant_name,
            "product": batch.product.product_name if batch.product_id else "—",
            "available": available,
            "tons": batch.quantity_tons,
        })

    context = _ctx(
        request,
        title=_t("تخصيص الباتشات للطلبيات", "Batch allocation"),
        orders=order_rows,
        batches=batches,
        open_count=len(order_rows),
        waiting_orders=sum(1 for r in order_rows if r["remaining"] > 0),
        free_tons=sum((b["available"] for b in batches), Decimal("0")),
    )
    return render(request, "orders/batch_allocation.html", context)


def _allocate(request, payload):
    order = SalesOrder.objects.filter(pk=payload.get("order_id")).first()
    if not order:
        return JsonResponse({"status": "error", "message": _t("الطلبية غير موجودة", "Order not found")}, status=404)
    if order.status in SHIPPED_STATUSES:
        return JsonResponse(
            {"status": "error", "message": _t("الطلبية اتشحنت — مينفعش يتغيّر تخصيصها", "The order has shipped")},
            status=400,
        )

    batch = QualityBatch.objects.filter(pk=payload.get("batch_id")).select_related("plant").first()
    if not batch:
        return JsonResponse({"status": "error", "message": _t("الباتش غير موجود", "Batch not found")}, status=404)
    if batch.status != QualityBatch.STATUS_APPROVED:
        return JsonResponse(
            {"status": "error", "message": _t("الباتش مش معتمد — مينفعش يتخصّص", "The batch is not approved")}, status=400,
        )

    try:
        quantity = Decimal(str(payload.get("quantity") or "0"))
    except (InvalidOperation, TypeError):
        return JsonResponse({"status": "error", "message": _t("الكمية غير صحيحة", "Invalid quantity")}, status=400)
    if quantity <= 0:
        return JsonResponse({"status": "error", "message": _t("الكمية لازم تكون أكبر من صفر", "Quantity must be positive")}, status=400)

    if OrderBatchAllocation.objects.filter(order=order, batch=batch).exists():
        return JsonResponse(
            {"status": "error", "message": _t("الباتش ده متخصّص للطلبية دي بالفعل", "Already allocated to this order")},
            status=400,
        )

    available = batch.available_tons
    if quantity > available:
        return JsonResponse(
            {"status": "error",
             "message": _t(f"المتاح من الباتش {available} طن بس", f"Only {available} t available in this batch")},
            status=400,
        )

    already = order.batch_allocations.aggregate(s=Sum("quantity"))["s"] or Decimal("0")
    remaining = order.total_quantity - already
    if quantity > remaining:
        return JsonResponse(
            {"status": "error",
             "message": _t(f"الباقي من الطلبية {remaining} طن بس", f"Only {remaining} t left on the order")},
            status=400,
        )

    allocation = OrderBatchAllocation.objects.create(
        order=order, batch=batch, quantity=quantity, allocated_by=request.user,
        notes=(payload.get("notes") or "").strip(),
    )
    from core.notify import notify_stage_work

    notify_stage_work(
        "allocation",
        f"اتخصّص باتش {batch.batch_code} لطلبية {order.order_number} — {quantity} طن",
        body=f"المتاح من الباتش بقى {batch.available_tons} طن.",
        obj=batch,
        plant=batch.plant,
        kind=Notification.KIND_ALLOCATION,
    )
    return JsonResponse({"status": "ok", "allocation_id": allocation.pk})


def _release(payload):
    allocation = OrderBatchAllocation.objects.filter(pk=payload.get("allocation_id")).select_related("order").first()
    if not allocation:
        return JsonResponse({"status": "error", "message": _t("التخصيص غير موجود", "Allocation not found")}, status=404)
    if allocation.order.status in SHIPPED_STATUSES:
        return JsonResponse(
            {"status": "error", "message": _t("الطلبية اتشحنت — مينفعش يفك التخصيص", "The order has shipped")}, status=400,
        )
    allocation.delete()
    return JsonResponse({"status": "ok"})


# ── التحميل: الوزن الفعلي والسيل الأمني وقفل الشحنة ─────────────────────────

def _shipments():
    from .models import Shipment

    return (
        Shipment.objects.select_related("order", "batch", "plant", "allocation",
                                        "loaded_by", "locked_by", "weight_approved_by")
        .order_by("-created_at")
    )


def _shipment_row(shipment):
    from .models import Shipment

    diff = shipment.difference_tons
    pct = shipment.difference_percent
    return {
        "id": shipment.pk,
        "order": shipment.order.order_number,
        "batch": shipment.batch.batch_code,
        "plant": shipment.plant.plant_name,
        "plant_id": shipment.plant_id,
        "truck": shipment.truck_number,
        "driver": shipment.driver_name,
        "planned": str(shipment.planned_tons),
        "actual": str(shipment.actual_tons) if shipment.actual_tons is not None else "",
        "difference": str(diff) if diff is not None else "",
        "percent": f"{pct:.2f}" if pct is not None else "",
        "tolerance": str(shipment.tolerance_percent) if shipment.tolerance_percent is not None else "",
        "seal": shipment.seal_number,
        "seal_intact": shipment.seal_intact,
        "status": shipment.status,
        "status_label": shipment.get_status_display(),
        "within": shipment.within_tolerance,
        "needs_approval": shipment.needs_approval,
        "approved_by": (
            shipment.weight_approved_by.get_full_name() or shipment.weight_approved_by.username
            if shipment.weight_approved_by_id else ""
        ),
        "approval_note": shipment.weight_approval_note,
        "can_lock": shipment.can_lock,
        "prepared": shipment.is_prepared,
        "note_url": f"/orders/shipments/{shipment.pk}/note/",
        "batch_id": shipment.batch_id,
    }


@staff_member_required
def shipment_loading(request):
    """التحميل: الشحنة تتجهز من التخصيص، تتحمّل بوزن الميزان ورقم السيل، وتتقفل بمستنداتها."""
    from .models import OrderBatchAllocation, Shipment, ShipmentTolerance

    can_load = request.user.is_superuser or request.user.has_perm("orders.load_shipment")
    can_approve = request.user.is_superuser or request.user.has_perm("orders.approve_weight_difference")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        action = payload.get("action")

        if action == "create":
            allocation = OrderBatchAllocation.objects.filter(
                pk=payload.get("allocation_id")
            ).select_related("order", "batch").first()
            if allocation is None:
                return JsonResponse({"status": "error", "message": _t("التخصيص غير موجود", "Allocation not found")}, status=404)
            try:
                planned = Decimal(str(payload.get("planned_tons") or allocation.quantity))
            except (InvalidOperation, TypeError):
                return JsonResponse({"status": "error", "message": _t("الوزن المخطط غير صحيح", "Invalid planned weight")}, status=400)
            shipment = Shipment.objects.create(
                order=allocation.order,
                allocation=allocation,
                batch=allocation.batch,
                plant=allocation.batch.plant,
                planned_tons=planned,
                truck_number=(payload.get("truck_number") or "").strip()[:30],
                driver_name=(payload.get("driver_name") or "").strip()[:100],
                tolerance_percent=ShipmentTolerance.for_plant(allocation.batch.plant),
                notes=(payload.get("notes") or "").strip(),
                created_by=request.user,
            )
            from core.notify import notify_stage_work

            notify_stage_work(
                "loading",
                f"شحنة جديدة للتحميل: {shipment.order.order_number} — {shipment.batch.batch_code} "
                f"({shipment.planned_tons} طن)",
                body=f"{shipment.plant.plant_name}",
                obj=shipment,
                plant=shipment.plant,
            )
            return JsonResponse({"status": "ok", "shipment_id": shipment.pk})

        shipment = Shipment.objects.filter(pk=payload.get("shipment_id")).first()
        if shipment is None:
            return JsonResponse({"status": "error", "message": _t("الشحنة غير موجودة", "Shipment not found")}, status=404)

        if action == "load":
            if not can_load:
                return JsonResponse({"status": "error", "message": _t("مش من صلاحيتك تسجّل التحميل", "You cannot record loading")}, status=403)
            if shipment.status == Shipment.STATUS_LOCKED:
                return JsonResponse({"status": "error", "message": _t("الشحنة مقفولة خلاص", "Shipment already locked")}, status=400)
            if not shipment.is_prepared:
                return JsonResponse(
                    {"status": "error",
                     "message": _t("التحضير لسه ما خلّصش — طابق العبوات والعدد الأول",
                                   "Preparation is not done — match the packages and count first")},
                    status=400,
                )
            try:
                actual = Decimal(str(payload.get("actual_tons")))
            except (InvalidOperation, TypeError):
                return JsonResponse({"status": "error", "message": _t("وزن الميزان غير صحيح", "Invalid scale weight")}, status=400)
            seal = (payload.get("seal_number") or "").strip()
            if not seal:
                return JsonResponse({"status": "error", "message": _t("رقم السيل الأمني مطلوب", "Security seal number is required")}, status=400)
            shipment.record_loading(
                request.user,
                actual_tons=actual,
                seal_number=seal,
                seal_intact=bool(payload.get("seal_intact", True)),
                truck_number=(payload.get("truck_number") or "").strip(),
                driver_name=(payload.get("driver_name") or "").strip(),
                notes=(payload.get("notes") or "").strip(),
            )
            if shipment.needs_approval:
                from core.notify import notify_stage_work

                notify_stage_work(
                    "weight_approval",
                    f"فرق وزن خارج السماحية: {shipment.order.order_number} — "
                    f"مخطط {shipment.planned_tons} طن، فعلي {shipment.actual_tons} طن "
                    f"({shipment.difference_percent:.2f}% والسماحية {shipment.tolerance_percent}%)",
                    body=f"الشحنة {shipment.truck_number or shipment.pk} محتاجة اعتماد قبل القفل.",
                    obj=shipment,
                    plant=shipment.plant,
                    level="warning",
                )
            return JsonResponse({"status": "ok", "needs_approval": shipment.needs_approval,
                                 "within_tolerance": shipment.within_tolerance})

        if action == "approve":
            if not can_approve:
                return JsonResponse({"status": "error", "message": _t("مش من صلاحيتك اعتماد فرق الوزن", "You cannot approve a weight difference")}, status=403)
            note = (payload.get("note") or "").strip()
            if not note:
                return JsonResponse({"status": "error", "message": _t("اكتب سبب اعتماد الفرق", "Write why the difference is approved")}, status=400)
            shipment.approve_weight(request.user, note)
            return JsonResponse({"status": "ok"})

        if action == "lock":
            if not can_load:
                return JsonResponse({"status": "error", "message": _t("مش من صلاحيتك قفل الشحنة", "You cannot lock the shipment")}, status=403)
            if shipment.needs_approval:
                return JsonResponse({"status": "error", "message": _t("الوزن خارج السماحية ولازم اعتماد الأول", "Weight is outside tolerance and needs approval first")}, status=400)
            if not shipment.seal_number:
                return JsonResponse({"status": "error", "message": _t("رقم السيل الأمني مطلوب قبل القفل", "Security seal number is required before locking")}, status=400)
            try:
                shipment.lock(request.user)
            except ValueError as exc:
                return JsonResponse({"status": "error", "message": str(exc)}, status=400)
            from core.notify import notify_stage_work

            notify_stage_work(
                "allocation",
                f"الشحنة اتقفلت وصدرت مستنداتها: {shipment.order.order_number} — "
                f"{shipment.actual_tons} طن، سيل {shipment.seal_number}",
                body=f"{shipment.plant.plant_name}",
                obj=shipment,
                plant=shipment.plant,
                url=f"/orders/shipments/{shipment.pk}/note/",
            )
            return JsonResponse({"status": "ok"})

        return JsonResponse({"status": "error", "message": _t("إجراء غير معروف", "Unknown action")}, status=400)

    allocations = (
        OrderBatchAllocation.objects.select_related("order", "batch", "batch__plant")
        .order_by("-allocated_at")[:200]
    )
    from .models import Shipment

    context = _ctx(
        request,
        title=_t("التحميل", "Loading"),
        shipments=[
            dict(
                _shipment_row(s),
                action_state=(
                    "prep" if s.status == Shipment.STATUS_PREPARED and not s.is_prepared and can_load
                    else "load" if s.status == Shipment.STATUS_PREPARED and can_load
                    else "approve" if s.needs_approval and can_approve
                    else "lock" if s.can_lock and can_load
                    else "none"
                ),
                prep_url=f"/orders/preparation/?focus={s.pk}",
            )
            for s in _shipments()[:200]
        ],
        allocations=[
            {
                "id": a.pk,
                "order": a.order.order_number,
                "batch": a.batch.batch_code,
                "plant": a.batch.plant.plant_name,
                "quantity": str(a.quantity),
            }
            for a in allocations
        ],
        can_load=can_load,
        can_approve=can_approve,
        default_tolerance=str(ShipmentTolerance.for_plant(None)),
        statuses=[(k, v) for k, v in Shipment.STATUS_CHOICES],
    )
    return render(request, "orders/shipment_loading.html", context)


@staff_member_required
def shipment_note(request, shipment_id):
    """إذن تحميل مطبوع: الطلبية والباتش والوزن المخطط والفعلي والسيل الأمني وسطر التوقيعات."""
    from django.shortcuts import get_object_or_404

    from .models import Shipment
    from plants.scoping import company_lookup

    shipment = get_object_or_404(
        Shipment.objects.select_related("order", "batch", "plant", "weight_approved_by", "loaded_by", "locked_by"),
        pk=shipment_id,
        **company_lookup(request),
    )
    context = _ctx(
        request,
        title=_t("إذن تحميل", "Loading note"),
        shipment=shipment,
        print_title=_t("إذن تحميل وشحن", "Loading and shipping note"),
        print_form_code="EV-WH-LD-01",
        print_doc_no=f"#{shipment.pk}",
    )
    return render(request, "orders/shipment_note.html", context)


# ── التحضير: مطابقة العبوات والعدد قبل التحميل ──────────────────────────────

@staff_member_required
def shipment_preparation(request):
    """التحضير: تجميع الكميات وفق أمر التخصيص ومطابقة العبوات والعدد قبل التحميل."""
    from .models import Shipment

    can_prepare = request.user.is_superuser or request.user.has_perm("orders.prepare_shipment")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)
        if not can_prepare:
            return JsonResponse({"status": "error", "message": _t("مش من صلاحيتك تسجّل التحضير", "You cannot record preparation")}, status=403)

        shipment = Shipment.objects.filter(pk=payload.get("shipment_id")).first()
        if shipment is None:
            return JsonResponse({"status": "error", "message": _t("الشحنة غير موجودة", "Shipment not found")}, status=404)
        if shipment.status != Shipment.STATUS_PREPARED:
            return JsonResponse({"status": "error", "message": _t("الشحنة عدّت مرحلة التحضير", "Shipment already past preparation")}, status=400)

        try:
            expected = int(payload.get("packages_expected") or 0)
            counted = int(payload.get("packages_counted") or 0)
        except (TypeError, ValueError):
            return JsonResponse({"status": "error", "message": _t("أعداد العبوات غير صحيحة", "Invalid package counts")}, status=400)
        if expected <= 0:
            return JsonResponse({"status": "error", "message": _t("اكتب عدد العبوات المطلوب", "Enter the expected package count")}, status=400)
        if expected != counted:
            return JsonResponse(
                {"status": "error",
                 "message": _t(f"العدد مش مطابق: مطلوب {expected} ومعدود {counted} — ما ينفعش التحميل قبل المطابقة",
                               f"Counts do not match: expected {expected}, counted {counted} — loading waits for a match")},
                status=400,
            )

        shipment.prepare(
            request.user,
            packages_expected=expected,
            packages_counted=counted,
            notes=(payload.get("notes") or "").strip(),
        )
        from core.notify import notify_stage_work

        notify_stage_work(
            "loading",
            f"الشحنة اتحضّرت: {shipment.order.order_number} — {shipment.packages_counted} عبوة مطابقة، "
            f"جاهزة للتحميل",
            body=f"{shipment.plant.plant_name} — {shipment.batch.batch_code}",
            obj=shipment,
            plant=shipment.plant,
        )
        return JsonResponse({"status": "ok"})

    rows = []
    for shipment in _shipments()[:200]:
        rows.append({
            **_shipment_row(shipment),
            "prepared": shipment.is_prepared,
            "prepared_by": (
                shipment.prepared_by.get_full_name() or shipment.prepared_by.username
                if shipment.prepared_by_id else ""
            ),
            "prepared_at": shipment.prepared_at.strftime("%Y-%m-%d %H:%M") if shipment.prepared_at else "",
            "packages_expected": shipment.packages_expected or "",
            "packages_counted": shipment.packages_counted or "",
            "preparation_notes": shipment.preparation_notes,
            "packages_match": shipment.packages_match,
        })
    context = _ctx(
        request,
        title=_t("التحضير", "Order preparation"),
        shipments=rows,
        can_prepare=can_prepare,
    )
    return render(request, "orders/shipment_preparation.html", context)


# ── المستندات: مستندات الشحنة بعد القفل ─────────────────────────────────────

@staff_member_required
def shipment_documents(request):
    """المستندات: كل شحنة مقفولة بمستنداتها الثلاثة جاهزة للطبع."""
    from .models import Shipment

    shipments = [
        s for s in _shipments()[:200] if s.status == Shipment.STATUS_LOCKED
    ]
    context = _ctx(
        request,
        title=_t("المستندات", "Documents"),
        shipments=[_shipment_row(s) for s in shipments],
    )
    return render(request, "orders/shipment_documents.html", context)


@staff_member_required
def shipment_packing_list(request, shipment_id):
    """قائمة تعبئة الشحنة: الباتش والتعبئة والعبوات والوزن والسيل."""
    from django.shortcuts import get_object_or_404

    from .models import Shipment
    from plants.scoping import company_lookup

    shipment = get_object_or_404(
        Shipment.objects.select_related("order", "batch", "plant", "batch__packing_type"),
        pk=shipment_id,
        **company_lookup(request),
    )
    context = _ctx(
        request,
        title=_t("قائمة تعبئة", "Packing list"),
        shipment=shipment,
        print_title=_t("قائمة تعبئة الشحنة", "Shipment packing list"),
        print_form_code="EV-WH-PL-01",
        print_doc_no=f"#{shipment.pk}",
    )
    return render(request, "orders/shipment_packing_list.html", context)


# ── الطلبيات: شاشة تشغيلية للطلبيات المحلية والتصدير ────────────────────────

def _order_row(order):
    from .models import OrderBatchAllocation, Shipment

    allocated = (
        OrderBatchAllocation.objects.filter(order=order).aggregate(t=Sum("quantity"))["t"] or Decimal("0")
    )
    shipped = (
        Shipment.objects.filter(order=order, status=Shipment.STATUS_LOCKED)
        .aggregate(t=Sum("actual_tons"))["t"] or Decimal("0")
    )
    return {
        "id": order.pk,
        "number": order.order_number,
        "customer": order.customer_name,
        "status": order.status,
        "status_label": order.get_status_display(),
        "total": order.total_quantity,
        "allocated": allocated,
        "remaining": order.total_quantity - allocated,
        "shipped": shipped,
        "is_export": order.is_export,
        "destination": order.export_destination,
        "created_at": order.created_at.strftime("%Y-%m-%d"),
    }


def _orders_page(request, export_only):
    from django.db.models import Sum as _Sum

    from .models import SalesOrder

    orders = SalesOrder.objects.filter(is_export=export_only).order_by("-created_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": _t("بيانات غير صحيحة", "Invalid data")}, status=400)

        action = payload.get("action")

        if action == "create":
            from factory.models import PackingType
            from finished_products.models import Product
            from plants.models import Plant
            from shared_definitions.models import QualityGrade

            number = (payload.get("order_number") or "").strip()
            customer = (payload.get("customer_name") or "").strip()
            if not number or not customer:
                return JsonResponse({"status": "error", "message": _t("رقم الطلبية واسم العميل مطلوبين", "Order number and customer are required")}, status=400)
            if SalesOrder.objects.filter(order_number=number).exists():
                return JsonResponse({"status": "error", "message": _t("رقم الطلبية مستخدم", "Order number already used")}, status=400)
            classification = QualityGrade.objects.filter(pk=payload.get("classification_id")).first()
            if classification is None:
                return JsonResponse({"status": "error", "message": _t("اختر تصنيف الجودة", "Pick the quality classification")}, status=400)
            try:
                total = Decimal(str(payload.get("total_quantity")))
            except (InvalidOperation, TypeError):
                return JsonResponse({"status": "error", "message": _t("الكمية غير صحيحة", "Invalid quantity")}, status=400)

            order = SalesOrder.objects.create(
                company=getattr(request, "company", None),
                order_number=number[:50],
                customer_name=customer[:150],
                status=SalesOrder.STATUS_DRAFT,
                product_classification=classification,
                grade_policy=payload.get("grade_policy") or SalesOrder.GRADE_POLICY_ANY,
                batch_source=payload.get("batch_source") or SalesOrder.BATCH_SOURCE_PRODUCTION,
                total_quantity=total,
                is_export=export_only,
                export_destination=(payload.get("destination") or "").strip()[:100],
            )

            product = Product.objects.filter(pk=payload.get("product_id")).first()
            plant = Plant.objects.filter(pk=payload.get("plant_id")).first()
            packing = PackingType.objects.filter(pk=payload.get("packing_type_id")).first()
            line_qty = payload.get("line_quantity") or total
            if product and plant and packing:
                from .models import SalesOrderLine

                SalesOrderLine.objects.create(
                    order=order,
                    product=product,
                    plant=plant,
                    packaging_type=packing,
                    quantity=Decimal(str(line_qty)),
                    unit_price=Decimal(str(payload.get("unit_price") or "0")),
                )
            return JsonResponse({"status": "ok", "order_id": order.pk})

        order = SalesOrder.objects.filter(pk=payload.get("order_id")).first()
        if order is None:
            return JsonResponse({"status": "error", "message": _t("الطلبية غير موجودة", "Order not found")}, status=404)
        if action == "confirm":
            order.status = SalesOrder.STATUS_CONFIRMED
            order.save(update_fields=["status"])
            return JsonResponse({"status": "ok"})
        if action == "close":
            order.status = SalesOrder.STATUS_CLOSED
            order.save(update_fields=["status"])
            return JsonResponse({"status": "ok"})
        return JsonResponse({"status": "error", "message": _t("إجراء غير معروف", "Unknown action")}, status=400)

    from factory.models import PackingType
    from finished_products.models import Product
    from plants.models import Plant
    from shared_definitions.models import QualityGrade

    context = _ctx(
        request,
        title=_t("طلبيات التصدير", "Export orders") if export_only else _t("طلبيات البيع", "Sales orders"),
        orders=[_order_row(o) for o in orders[:200]],
        export_only=export_only,
        classifications=[{"id": g.pk, "name": str(g)} for g in QualityGrade.objects.all()[:200]],
        products=[{"id": p.pk, "name": p.product_name} for p in Product.objects.all()[:200]],
        plants=[{"id": p.pk, "name": p.plant_name} for p in Plant.objects.all()],
        packings=[{"id": p.pk, "name": p.name} for p in PackingType.objects.all()[:200]],
        grade_policies=_labeled_choices(SalesOrder.GRADE_POLICY_CHOICES, GRADE_POLICY_AR),
        batch_sources=_labeled_choices(SalesOrder.BATCH_SOURCE_CHOICES, BATCH_SOURCE_AR),
    )
    return render(request, "orders/sales_orders.html", context)


@staff_member_required
def sales_orders(request):
    """طلبيات البيع المحلية: إنشاء، تأكيد، ومتابعة التخصيص والشحن."""
    return _orders_page(request, export_only=False)


@staff_member_required
def export_orders(request):
    """طلبيات التصدير: نفس الدورة بمستنداتها وميناء الوصول."""
    return _orders_page(request, export_only=True)
