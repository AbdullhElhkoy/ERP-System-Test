"""تقارير التحميل والعملاء: الشحنات لكل مصنع، والانحراف عن الوزن المخطط، ومبيعات كل عميل."""

from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Sum
from django.shortcuts import render
from django.utils import timezone
from django.utils.translation import get_language

from plants.models import Plant

from .models import OrderBatchAllocation, SalesOrder, Shipment


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


@staff_member_required
def shipping_report(request):
    try:
        days = int(request.GET.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    since = timezone.now() - timezone.timedelta(days=days)

    shipments = Shipment.objects.filter(created_at__gte=since).select_related("order", "plant", "batch")
    locked = shipments.filter(status=Shipment.STATUS_LOCKED)
    breaches = [s for s in shipments if s.actual_tons is not None and not s.within_tolerance]

    by_plant = []
    for plant in Plant.objects.all().order_by("plant_name"):
        rows = shipments.filter(plant=plant)
        locked_rows = rows.filter(status=Shipment.STATUS_LOCKED)
        by_plant.append({
            "plant": plant.plant_name,
            "shipments": rows.count(),
            "locked": locked_rows.count(),
            "planned": rows.aggregate(t=Sum("planned_tons"))["t"] or Decimal("0"),
            "actual": locked_rows.aggregate(t=Sum("actual_tons"))["t"] or Decimal("0"),
            "breaches": sum(1 for s in rows if s.actual_tons is not None and not s.within_tolerance),
        })

    by_customer = []
    for order_row in (
        SalesOrder.objects.filter(created_at__gte=since)
        .values("customer_name")
        .annotate(orders=Count("id"), ordered=Sum("total_quantity"))
        .order_by("-ordered")
    ):
        name = order_row["customer_name"]
        orders = SalesOrder.objects.filter(customer_name=name, created_at__gte=since)
        allocated = (
            OrderBatchAllocation.objects.filter(order__in=orders).aggregate(t=Sum("quantity"))["t"]
            or Decimal("0")
        )
        shipped = (
            Shipment.objects.filter(order__in=orders, status=Shipment.STATUS_LOCKED)
            .aggregate(t=Sum("actual_tons"))["t"] or Decimal("0")
        )
        by_customer.append({
            "customer": name,
            "orders": order_row["orders"],
            "ordered": order_row["ordered"] or Decimal("0"),
            "allocated": allocated,
            "shipped": shipped,
        })

    recent = []
    for s in shipments.order_by("-created_at")[:50]:
        recent.append({
            "id": s.pk,
            "order": s.order.order_number,
            "plant": s.plant.plant_name,
            "truck": s.truck_number,
            "planned": s.planned_tons,
            "actual": s.actual_tons,
            "seal": s.seal_number,
            "status": s.get_status_display(),
            "breach": s.actual_tons is not None and not s.within_tolerance,
        })

    context = {
        **admin.site.each_context(request),
        "title": _t("تقارير التحميل والعملاء", "Loading and customer reports"),
        "days": days,
        "totals": {
            "shipments": shipments.count(),
            "locked": locked.count(),
            "tons": locked.aggregate(t=Sum("actual_tons"))["t"] or Decimal("0"),
            "breaches": len(breaches),
            "approved": sum(1 for s in breaches if s.weight_approved_at is not None),
        },
        "by_plant": by_plant,
        "by_customer": by_customer,
        "recent": recent,
    }
    return render(request, "orders/shipping_report.html", context)
