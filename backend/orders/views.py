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
