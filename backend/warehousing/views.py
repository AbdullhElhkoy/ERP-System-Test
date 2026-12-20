import json
from decimal import Decimal
from functools import wraps

from django.contrib import admin, messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language, gettext_lazy as _

from plants.models import Plant

from warehousing.raw_materials.models import (
    Material,
    Supplier,
    MaterialStorage,
    RawMaterialDelivery,
    InventoryTransaction,
    RawMaterialSample,
    RawMaterialAnalysis,
    MaterialTest,
    MaterialSpecification,
)
from warehousing.spare_parts.models import SparePartItem, SparePartStockBalance
from warehousing.packaging.models import PackagingMaterial, PackagingStockBalance
from finished_products.models import Product as FinishedProduct, StockBalance as FinishedStockBalance
from core.notify import notify_next, notify_stage_work
from .services import (
    save_delivery_rows,
    save_delivery_edits,
    delivery_row_data,
)
from warehousing.raw_materials.services import record_inventory_movement, issue_inventory, adjust_inventory


def _admin_context(request, **extra):
    context = admin.site.each_context(request)
    context.update(extra)
    return context


@staff_member_required
def warehousing_hub(request):
    """Main Warehousing hub — 4 sections: Raw Materials, Spare Parts, Final Products, Packaging."""
    context = _admin_context(
        request,
        title=_("Warehousing"),
        raw_materials_url=reverse("warehousing:raw_materials_hub"),
        spare_parts_url=reverse("warehousing:spare_parts"),
        final_products_url=reverse("warehousing:final_product"),
        packaging_url=reverse("warehousing:packaging_materials"),
    )
    return render(request, "warehousing/warehousing_hub.html", context)


def _warehouse_stock():
    """Stock is held by the warehouse: balance per material + storage, no plant."""
    storages = (
        MaterialStorage.objects.filter(is_active=True)
        .select_related("material")
        .order_by("material__material_name", "storage_name")
    )
    rows = []
    totals = {}
    for storage in storages:
        balance = storage.current_balance
        rows.append(
            {
                "material": storage.material.material_name,
                "storage": storage.storage_name,
                "balance": balance,
            }
        )
        key = storage.material.material_name
        totals[key] = totals.get(key, Decimal("0")) + balance
    return rows, sorted(totals.items())


def stage_required(key):
    """المرحلة تحتاج صلاحية دورها؛ من لا يملكها لا يدخل شاشتها."""
    def decorator(view):
        @wraps(view)
        def _wrapped(request, *args, **kwargs):
            if _stage_allowed(request.user, key):
                return view(request, *args, **kwargs)
            messages.error(request, "لا تملك صلاحية هذه المرحلة.")
            return redirect("warehousing:raw_materials_hub")
        return _wrapped
    return decorator

STAGE_PERMISSIONS = {
    "security": "raw_materials.add_rawmaterialdelivery",
    "weighbridge": "raw_materials.add_weighbridgeticket",
    "lab": "raw_materials.add_rawmaterialsample",
    "qc": "raw_materials.change_rawmaterialdelivery",
    "storage": "raw_materials.receive_stock",
    "plant": "raw_materials.issue_stock",
}


def _stage_allowed(user, key):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    perm = STAGE_PERMISSIONS.get(key)
    return bool(perm and user.has_perm(perm))


# --- سلسلة الشحنة: كل مرحلة شايفة كل العربيات اللي في الطريق، بس بتعمل بس اللي دورها ---
CHAIN_WAIT_LABELS = {
    RawMaterialDelivery.STATUS_ARRIVED: ("في انتظار استلام المخزن وكتابة بياناتها", "waiting for the store to receive it and write its details"),
    RawMaterialDelivery.STATUS_WRITTEN: ("في انتظار عينة", "waiting for a sample"),
    RawMaterialDelivery.STATUS_SAMPLED: ("في انتظار قرار مراقبة الجودة", "waiting for the Quality Control decision"),
    RawMaterialDelivery.STATUS_WEIGHED: ("في انتظار الاستلام", "waiting for receipt at the store"),
}
REJECTED_LABEL = ("مرفوضة — انتهت عند مراقبة الجودة", "rejected — stopped at Quality Control")
WAITING_FOR_WEIGHING = ("في انتظار الوزن", "waiting for weighing")


def _pick(pair):
    return pair[0] if get_language() == "ar" else pair[1]


def chain_turn(delivery):
    """المرحلة اللي دورها الآن في الشحنة دي (أو None لو خلصت أو اترفضت)، واللي تحتها اسمها."""
    if delivery.status == RawMaterialDelivery.STATUS_ARRIVED:
        return "store_intake", CHAIN_WAIT_LABELS[RawMaterialDelivery.STATUS_ARRIVED]
    if delivery.status == RawMaterialDelivery.STATUS_WRITTEN:
        return "lab", CHAIN_WAIT_LABELS[RawMaterialDelivery.STATUS_WRITTEN]
    if delivery.status == RawMaterialDelivery.STATUS_SAMPLED:
        return "qc", CHAIN_WAIT_LABELS[RawMaterialDelivery.STATUS_SAMPLED]
    if delivery.status == RawMaterialDelivery.STATUS_DECIDED:
        if delivery.decision == RawMaterialDelivery.DECISION_REJECTED:
            return None, REJECTED_LABEL
        return "weighbridge", WAITING_FOR_WEIGHING
    if delivery.status == RawMaterialDelivery.STATUS_WEIGHED:
        return "storage", CHAIN_WAIT_LABELS[RawMaterialDelivery.STATUS_WEIGHED]
    return None, ("", "")


def chain_row(delivery, stage_key):
    turn, label = chain_turn(delivery)
    return {
        "id": delivery.pk,
        "vehicle_number": delivery.vehicle_number,
        "driver_name": delivery.driver_name,
        "material_id": delivery.material_id,
        "material__material_name": delivery.material.material_name,
        "supplier__supplier_name": getattr(delivery.supplier, "supplier_name", "") if delivery.supplier_id else "",
        "weight_tons": str(delivery.weight_tons or ""),
        "material_form": delivery.material_form,
        "packing": delivery.packing,
        "locked": turn != stage_key,
        "wait": _pick(label) if turn != stage_key else "",
    }


# النصوص الإنجليزية للوحة المواد الخام (الشاشة عربية في الوضع العربي، وإنجليزي في الوضع الإنجليزي)
HUB_EN = {
    "الأمن العام": "Security",
    "المعمل": "Laboratory",
    "مراقبة الجودة": "Quality Control",
    "الميزان": "Weighbridge",
    "الاستلام والتخزين": "Receipt and storage",
    "الصرف للمصنع": "Issue to the plant",
    "إدارة المخازن — الميزان": "Warehouse management — weighbridge",
    "أمين المخزن": "Storekeeper",
    "يسجّل وصول الشاحنة ويبلغ المعمل بأخذ العينة.": "Records the truck's arrival and tells the lab to draw the sample.",
    "يسحب العينة ويحلّلها ويسجّل نتائجها.": "Draws the sample, analyses it and records the results.",
    "تقرّر بناءً على التحليل: قبول كامل، أو خصم بنسبة، أو رفض.": "Decides on the analysis: full acceptance, a percentage deduction, or rejection.",
    "يوزن الشحنة بعد قبولها من المعمل ومراقبة الجودة، ويسجّل قسيمة الميزان: الوزن محمّل وفارغ والصافي.": "Weighs the shipment after the lab and Quality Control accept it, and records the weighbridge ticket: loaded, empty and net weight.",
    "يستلم المقبول ويزنه ويضيفه إلى المخزون.": "Receives the accepted shipment, weighs it and adds it to stock.",
    "يبلّغ بوصول شاحنة وبما تحمله على وجه التقريب — البيانات التفصيلية يكتبها المخزن.": "Reports that a truck arrived and roughly what it carries — the store writes the details.",
    "لحظتان لنفس الشحنة: يستلمها ويكتب بياناتها، ثم يستلمها بعد الوزن ويضيفها إلى المخزون.": "Two moments for the same shipment: the store receives it and writes its details, then receives it again after weighing and adds it to stock.",
    "في انتظار المخزن": "Waiting for the store",
    "في انتظار كتابة بياناتها": "Waiting for its details",
    "جاهزة للاستلام بعد الوزن": "Ready for receipt after weighing",
    "استلام وكتابة البيانات": "Receive and write the details",
    "الاستلام بعد الوزن": "Receipt after weighing",
    "يصرف من المخزون إلى المصنع؛ الصرف هو الذي يحمل اسم المصنع.": "Issues from stock to the plant; the issue is what carries the plant's name.",
    "شاحنات اليوم": "Trucks today",
    "إجمالي الشاحنات": "Total trucks",
    "جاهز لسحب العينة": "Ready to sample",
    "في انتظار مرحلة قبلها": "Waiting for an earlier stage",
    "عينات مسجلة": "Samples recorded",
    "جاهز للقرار": "Ready for the decision",
    "في انتظار العينة": "Waiting for the sample",
    "مرفوضة": "Rejected",
    "جاهز للوزن": "Ready to weigh",
    "في انتظار القرار": "Waiting for the decision",
    "قسائم اليوم": "Tickets today",
    "جاهز للاستلام": "Ready for receipt",
    "في انتظار الوزن": "Waiting for weighing",
    "أطنان متاحة": "Tons available",
    "صرف هذا الأسبوع": "Issued this week",
    "أطنان مصروفة": "Tons issued",
    "تسجيل وصول شاحنة": "Record a truck arrival",
    "بيانات الاستلام": "Receipt data",
    "سحب وتحليل": "Sample and analyse",
    "تحليل ثاني": "Second analysis",
    "بيانات الاستلام والقرار": "Receipt and decision data",
    "التحاليل الفيزيائية": "Physical tests",
    "شاشة الميزان": "Weighbridge screen",
    "الوزن والاستلام": "Weighing and receipt",
    "المخزون والحركة": "Stock and movement",
    "صرف إلى مصنع": "Issue to a plant",
}

@staff_member_required
def raw_materials_hub(request):
    """المواد الخام: العملية كما تجري — الأمن العام، المعمل والجودة، الاستلام والتخزين، الصرف."""
    from django.db.models import Sum

    today = timezone.localdate()
    week_start = today - timezone.timedelta(days=6)

    from warehousing.raw_materials.models import WeighbridgeTicket

    weigh_tickets = WeighbridgeTicket.objects.all()
    deliveries = RawMaterialDelivery.objects.all()
    samples = RawMaterialSample.objects.all()
    pending_samples = samples.filter(analyses__isnull=True).count()
    issued = InventoryTransaction.objects.filter(movement_type=InventoryTransaction.MOVEMENT_OUT)

    stock_rows, stock_totals = _warehouse_stock()
    available_tons = sum((total for _, total in stock_totals), Decimal("0"))

    stages = [
        {
            "key": "security",
            "title": "الأمن العام",
            "owner": "الأمن العام",
            "desc": "يبلّغ بوصول شاحنة وبما تحمله على وجه التقريب — البيانات التفصيلية يكتبها المخزن.",
            "stats": [
                ("شاحنات اليوم", deliveries.filter(arrived_at__date=today).count()),
                ("في انتظار المخزن", deliveries.filter(status=RawMaterialDelivery.STATUS_ARRIVED).count()),
            ],
            "links": [
                ("تسجيل وصول شاحنة", reverse("warehousing:delivery_entry")),
                ("بيانات الاستلام", reverse("warehousing:deliveries_data")),
            ],
        },
        {
            "key": "lab",
            "title": "المعمل",
            "owner": "المعمل",
            "desc": "يسحب العينة ويحلّلها ويسجّل نتائجها.",
            "stats": [
                ("جاهز لسحب العينة", deliveries.filter(status=RawMaterialDelivery.STATUS_WRITTEN).count()),
                ("في انتظار مرحلة قبلها", deliveries.filter(status__in=[
                    RawMaterialDelivery.STATUS_ARRIVED,
                    RawMaterialDelivery.STATUS_SAMPLED,
                    RawMaterialDelivery.STATUS_DECIDED,
                ]).count()),
                ("عينات مسجلة", samples.count()),
            ],
            "links": [
                ("سحب وتحليل", reverse("warehousing:analysis1_entry")),
                ("تحليل ثاني", reverse("warehousing:analysis2_entry")),
            ],
        },
        {
            "key": "qc",
            "title": "مراقبة الجودة",
            "owner": "مراقبة الجودة",
            "desc": "تقرّر بناءً على التحليل: قبول كامل، أو خصم بنسبة، أو رفض.",
            "stats": [
                ("جاهز للقرار", deliveries.filter(status=RawMaterialDelivery.STATUS_SAMPLED).count()),
                ("في انتظار العينة", deliveries.filter(status__in=[
                    RawMaterialDelivery.STATUS_ARRIVED,
                    RawMaterialDelivery.STATUS_WRITTEN,
                ]).count()),
                ("مرفوضة", deliveries.filter(decision=RawMaterialDelivery.DECISION_REJECTED).count()),
            ],
            "links": [
                ("بيانات الاستلام والقرار", reverse("warehousing:deliveries_data")),
                ("التحاليل الفيزيائية", "/admin/quality_control/productphysicaltest/data/"),
            ],
        },
        {
            "key": "weighbridge",
            "title": "الميزان",
            "owner": "إدارة المخازن — الميزان",
            "desc": "يوزن الشحنة بعد قبولها من المعمل ومراقبة الجودة، ويسجّل قسيمة الميزان: الوزن محمّل وفارغ والصافي.",
            "stats": [
                ("جاهز للوزن", deliveries.filter(
                    status=RawMaterialDelivery.STATUS_DECIDED,
                    decision__in=[
                        RawMaterialDelivery.DECISION_ACCEPTED,
                        RawMaterialDelivery.DECISION_ACCEPTED_WITH_DEDUCTION,
                    ],
                    weighbridge_tickets__isnull=True,
                ).count()),
                ("في انتظار القرار", deliveries.filter(status__in=[
                    RawMaterialDelivery.STATUS_ARRIVED,
                    RawMaterialDelivery.STATUS_WRITTEN,
                    RawMaterialDelivery.STATUS_SAMPLED,
                ]).count()),
                ("قسائم اليوم", weigh_tickets.filter(weighed_at__date=today).count()),
            ],
            "links": [
                ("شاشة الميزان", reverse("warehousing:weighbridge_data")),
            ],
        },
        {
            "key": "storage",
            "title": "الاستلام والتخزين",
            "owner": "أمين المخزن",
            "desc": "لحظتان لنفس الشحنة: يستلمها ويكتب بياناتها، ثم يستلمها بعد الوزن ويضيفها إلى المخزون.",
            "stats": [
                ("في انتظار كتابة بياناتها", deliveries.filter(status=RawMaterialDelivery.STATUS_ARRIVED).count()),
                ("جاهزة للاستلام بعد الوزن", deliveries.filter(
                    status=RawMaterialDelivery.STATUS_WEIGHED,
                    inventory_transactions__isnull=True,
                ).distinct().count()),
                ("أطنان متاحة", f"{available_tons:,.3f}"),
            ],
            "links": [
                ("استلام وكتابة البيانات", reverse("warehousing:store_intake")),
                ("الاستلام بعد الوزن", reverse("warehousing:weighing_entry")),
                ("المخزون والحركة", reverse("warehousing:raw_materials_stock")),
            ],
        },
        {
            "key": "plant",
            "title": "الصرف للمصنع",
            "owner": "أمين المخزن",
            "desc": "يصرف من المخزون إلى المصنع؛ الصرف هو الذي يحمل اسم المصنع.",
            "stats": [
                ("صرف هذا الأسبوع", issued.filter(transaction_date__date__gte=week_start).count()),
                ("أطنان مصروفة", f"{(issued.filter(transaction_date__date__gte=week_start).aggregate(t=Sum('quantity_tons'))['t'] or 0):,.3f}"),
            ],
            "links": [
                ("صرف إلى مصنع", reverse("warehousing:issue_entry")),
            ],
        },
    ]

    for stage in stages:
        stage["allowed"] = _stage_allowed(request.user, stage["key"])
        stage["links"] = [{"title": title, "url": url} for title, url in stage["links"]]

    is_overseer = request.user.is_superuser or request.user.groups.filter(name="مشرف المخازن").exists()
    if get_language() != "ar":
        for stage in stages:
            stage["title"] = HUB_EN.get(stage["title"], stage["title"])
            stage["owner"] = HUB_EN.get(stage["owner"], stage["owner"])
            stage["desc"] = HUB_EN.get(stage["desc"], stage["desc"])
            stage["stats"] = [(HUB_EN.get(label, label), value) for label, value in stage["stats"]]
            stage["links"] = [
                {"title": HUB_EN.get(link["title"], link["title"]), "url": link["url"]}
                for link in stage["links"]
            ]

    stages_shown = stages if is_overseer else [s for s in stages if s["allowed"]]

    context = _admin_context(
        request,
        title="المواد الخام",
        stages=stages,
        stages_shown=stages_shown,
        is_overseer=is_overseer,
        stock_rows=stock_rows,
        stock_totals=stock_totals,
        available_tons=available_tons,
        stock_url=reverse("warehousing:raw_materials_stock"),
        suppliers_url=reverse("warehousing:suppliers_quality"),
        analysis_url=reverse("analytics:stock_issues"),
        settings_url=reverse("warehousing:warehousing_settings"),
    )
    return render(request, "warehousing/raw_materials_hub.html", context)


@stage_required("storage")
@staff_member_required
def store_intake(request):
    """الاستلام وكتابة البيانات — المخزن يستلم الشحنة ويكتب المورد والسيارة والوزن والشكل والتعبئة."""
    from warehousing.raw_materials.models import MaterialForm, PackingType

    deliveries = (
        RawMaterialDelivery.objects.filter(
            status__in=[
                RawMaterialDelivery.STATUS_ARRIVED,
                RawMaterialDelivery.STATUS_WRITTEN,
                RawMaterialDelivery.STATUS_SAMPLED,
                RawMaterialDelivery.STATUS_DECIDED,
                RawMaterialDelivery.STATUS_WEIGHED,
            ]
        )
        .select_related("material", "supplier", "storage")
        .order_by("-arrived_at")
    )

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        delivery = RawMaterialDelivery.objects.filter(pk=payload.get("delivery_id")).first()
        if not delivery:
            return JsonResponse({"status": "error", "message": "الشحنة غير موجودة"}, status=404)
        if delivery.status != RawMaterialDelivery.STATUS_ARRIVED:
            return JsonResponse(
                {"status": "error", "message": "الشحنة دي اتكتبت خلاص أو عدّت مرحلة الاستلام"},
                status=400,
            )

        supplier = Supplier.objects.filter(pk=payload.get("supplier_id")).first()
        if not supplier:
            return JsonResponse({"status": "error", "message": "لازم تختار المورد"}, status=400)

        vehicle = (payload.get("vehicle_number") or "").strip()
        if not vehicle:
            return JsonResponse({"status": "error", "message": "لازم رقم السيارة"}, status=400)

        form_name = (payload.get("material_form") or "").strip()
        if form_name and not MaterialForm.objects.filter(
            material=delivery.material, name=form_name, is_active=True
        ).exists():
            return JsonResponse({"status": "error", "message": "الشكل ده مش مسجل للخامة دي"}, status=400)

        delivery.supplier = supplier
        delivery.vehicle_number = vehicle[:30]
        delivery.material_form = form_name[:60]
        delivery.packing = (payload.get("packing") or "").strip()[:80]
        notes = (payload.get("notes") or "").strip()
        if notes:
            delivery.notes = (delivery.notes + "\n" + notes).strip() if delivery.notes else notes
        delivery.status = RawMaterialDelivery.STATUS_WRITTEN
        delivery.save(update_fields=["supplier", "vehicle_number", "material_form", "packing", "notes", "status"])
        notify_next(
            delivery,
            title=f"شحنة {delivery.vehicle_number} استُلمت وكُتبت بياناتها — في انتظار العينة",
            body=f"{delivery.material.material_name} من {delivery.supplier}",
        )
        return JsonResponse({"status": "ok"})

    forms = {}
    for f in MaterialForm.objects.filter(is_active=True):
        forms.setdefault(str(f.material_id), []).append(f.name)

    context = _admin_context(
        request,
        title="الاستلام وكتابة البيانات",
        deliveries_json=[chain_row(d, "store_intake") for d in deliveries],
        chain_rows=[chain_row(d, "store_intake") for d in deliveries],
        suppliers_json=list(Supplier.objects.filter(is_active=True).values("id", "supplier_name")),
        forms_json=forms,
        packing_json=list(PackingType.objects.values("id", "name")),
        hub_url=reverse("warehousing:raw_materials_hub"),
        ready_count=sum(1 for d in deliveries if d.status == RawMaterialDelivery.STATUS_ARRIVED),
        waiting_count=sum(1 for d in deliveries if d.status != RawMaterialDelivery.STATUS_ARRIVED),
    )
    return render(request, "warehousing/store_intake.html", context)


@stage_required("weighbridge")
@staff_member_required
def weighbridge_data(request):
    """الميزان: تسجيل قسيمة وزن لكل شحنة داخلة أو خارجة، وورقة بيانات بكل القسائم."""
    from warehousing.raw_materials.models import WeighbridgeTicket

    eligible = RawMaterialDelivery.objects.filter(
        status=RawMaterialDelivery.STATUS_DECIDED,
        decision__in=[
            RawMaterialDelivery.DECISION_ACCEPTED,
            RawMaterialDelivery.DECISION_ACCEPTED_WITH_DEDUCTION,
        ],
        weighbridge_tickets__isnull=True,
    ).select_related("material").order_by("-arrived_at")

    # كل عربية في الطريق ظاهرة للميزان، والوزن متاح لما الدور بس. المرفوضة مش بتوصل هنا خالص.
    chain_deliveries = RawMaterialDelivery.objects.filter(
        status__in=[
            RawMaterialDelivery.STATUS_ARRIVED,
            RawMaterialDelivery.STATUS_WRITTEN,
            RawMaterialDelivery.STATUS_SAMPLED,
            RawMaterialDelivery.STATUS_DECIDED,
        ],
        weighbridge_tickets__isnull=True,
    ).exclude(decision=RawMaterialDelivery.DECISION_REJECTED).select_related("material", "supplier").order_by("-arrived_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        direction = payload.get("direction") or WeighbridgeTicket.DIRECTION_IN
        delivery = None
        if direction == WeighbridgeTicket.DIRECTION_IN:
            delivery = eligible.filter(pk=payload.get("delivery_id")).first()
            if not delivery:
                return JsonResponse(
                    {"status": "error", "message": "الشحنة غير مقبولة أو لم يُقرَّر فيها بعد، أو لها قسيمة بالفعل"},
                    status=400,
                )
            material = delivery.material
        else:
            material = Material.objects.filter(pk=payload.get("material_id")).first()
            if not material:
                return JsonResponse({"status": "error", "message": "لازم تختار الخامة"}, status=400)
        try:
            loaded = Decimal(str(payload.get("loaded_weight") or "0"))
            empty = Decimal(str(payload.get("empty_weight") or "0"))
        except Exception:
            return JsonResponse({"status": "error", "message": "أرقام الوزن غير صحيحة"}, status=400)
        if loaded <= 0 or loaded < empty:
            return JsonResponse({"status": "error", "message": "الوزن المحمّل لازم يكون أكبر من الفارغ"}, status=400)

        ticket = WeighbridgeTicket.objects.create(
            direction=direction,
            delivery=delivery,
            material=material,
            vehicle_number=((delivery.vehicle_number if delivery else payload.get("vehicle_number")) or "")[:30],
            loaded_weight=loaded,
            empty_weight=empty,
            weighed_at=timezone.now(),
            weighed_by=(payload.get("weighed_by") or str(request.user))[:100],
            notes=payload.get("notes") or "",
        )
        if delivery is not None:
            # وزن الميزان هو وزن الشحنة — مفيش وزن معلن في المنظومة
            delivery.status = RawMaterialDelivery.STATUS_WEIGHED
            delivery.weight_tons = ticket.net_weight
            delivery.save(update_fields=["status", "weight_tons"])
            notify_next(
                delivery,
                title=f"قسيمة ميزان للشحنة {delivery.vehicle_number} — صافي {ticket.net_weight} طن — في انتظار الاستلام",
                body=f"{delivery.material.material_name}",
            )
        return JsonResponse({"status": "ok"})

    tickets = WeighbridgeTicket.objects.select_related("material").order_by("-weighed_at")[:300]
    today = timezone.localdate()
    in_tons = sum((t.net_weight for t in tickets if t.direction == WeighbridgeTicket.DIRECTION_IN), Decimal("0"))
    out_tons = sum((t.net_weight for t in tickets if t.direction == WeighbridgeTicket.DIRECTION_OUT), Decimal("0"))
    context = _admin_context(
        request,
        title="الميزان",
        tickets=tickets,
        ticket_count=len(tickets),
        today_count=sum(1 for t in tickets if t.weighed_at and timezone.localtime(t.weighed_at).date() == today),
        in_tons=in_tons,
        out_tons=out_tons,
        materials=Material.objects.filter(is_active=True).order_by("material_name"),
        eligible_deliveries=eligible,
        chain_deliveries=[chain_row(d, "weighbridge") for d in chain_deliveries],
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/weighbridge_data.html", context)


@stage_required("storage")
@staff_member_required
def raw_materials_stock(request):
    """المخزون: كل كمية — ما دخل، وما تحرك، وما هو متاح الآن."""
    storages = (
        MaterialStorage.objects.filter(is_active=True)
        .select_related("material")
        .order_by("material__material_name", "storage_name")
    )

    movements = InventoryTransaction.objects.select_related("material", "storage", "plant").all()
    by_storage = {}
    for tx in movements:
        entry = by_storage.setdefault(tx.storage_id, {"in": Decimal("0"), "out": Decimal("0"), "adjustment": Decimal("0")})
        entry[tx.movement_type] = entry.get(tx.movement_type, Decimal("0")) + tx.quantity_tons

    stock_rows = []
    material_totals = {}
    for storage in storages:
        sums = by_storage.get(storage.pk, {"in": Decimal("0"), "out": Decimal("0"), "adjustment": Decimal("0")})
        available = sums["in"] - sums["out"] + sums["adjustment"]
        stock_rows.append({
            "material": storage.material.material_name,
            "storage": storage.storage_name,
            "in": sums["in"],
            "out": sums["out"],
            "adjustment": sums["adjustment"],
            "available": available,
        })
        material_totals[storage.material.material_name] = (
            material_totals.get(storage.material.material_name, Decimal("0")) + available
        )

    movement_rows = []
    for tx in movements.order_by("-transaction_date")[:40]:
        movement_rows.append({
            "when": tx.transaction_date,
            "material": tx.material.material_name,
            "storage": tx.storage.storage_name,
            "type": tx.get_movement_type_display(),
            "quantity": tx.quantity_tons,
            "plant": tx.plant.plant_name if tx.plant_id else "",
            "notes": tx.notes,
        })

    context = _admin_context(
        request,
        title="المخزون",
        stock_rows=stock_rows,
        material_totals=sorted(material_totals.items()),
        movement_rows=movement_rows,
        total_available=sum(material_totals.values(), Decimal("0")),
        hub_url=reverse("warehousing:raw_materials_hub"),
        issue_url=reverse("warehousing:issue_entry"),
    )
    return render(request, "warehousing/raw_materials_stock.html", context)


@stage_required("lab")
@staff_member_required
def suppliers_quality(request):
    """الموردون حسب جودة الخامة: المرفوض، والمقبول بخصم، والمقبول بدون خصم."""
    rows = {}
    for delivery in RawMaterialDelivery.objects.select_related("material", "supplier"):
        key = (delivery.supplier.supplier_name, delivery.material.material_name)
        entry = rows.setdefault(key, {
            "supplier": delivery.supplier.supplier_name,
            "material": delivery.material.material_name,
            "clean_tons": Decimal("0"),
            "deduction_tons": Decimal("0"),
            "rejected_tons": Decimal("0"),
            "clean_count": 0,
            "deduction_count": 0,
            "rejected_count": 0,
            "total_tons": Decimal("0"),
        })
        tons = delivery.weight_tons or Decimal("0")
        entry["total_tons"] += tons
        if delivery.decision == RawMaterialDelivery.DECISION_REJECTED:
            entry["rejected_tons"] += tons
            entry["rejected_count"] += 1
        elif delivery.decision == RawMaterialDelivery.DECISION_ACCEPTED_WITH_DEDUCTION:
            effective = tons
            if delivery.deduction_percentage:
                effective = tons * (1 - delivery.deduction_percentage / Decimal("100"))
            entry["deduction_tons"] += effective
            entry["deduction_count"] += 1
        else:
            entry["clean_tons"] += tons
            entry["clean_count"] += 1

    quality_rows = sorted(rows.values(), key=lambda r: (r["supplier"], r["material"]))
    totals = {
        "clean": sum((r["clean_tons"] for r in quality_rows), Decimal("0")),
        "deduction": sum((r["deduction_tons"] for r in quality_rows), Decimal("0")),
        "rejected": sum((r["rejected_tons"] for r in quality_rows), Decimal("0")),
    }

    context = _admin_context(
        request,
        title="الموردون حسب الجودة",
        quality_rows=quality_rows,
        totals=totals,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/supplier_quality.html", context)


@staff_member_required
def warehousing_settings(request):
    """Settings page — grouped admin links for managing materials, suppliers, tests, etc."""

    def _link(model, title):
        return {"url": reverse(f"admin:raw_materials_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title="Warehousing Settings",
        hub_url=reverse("warehousing:raw_materials_hub"),
        materials_groups=[
            _link("material", "المواد"),
            _link("supplier", "الموردون"),
        ],
        forms_groups=[
            _link("materialform", "أشكال الخامات"),
        ],
        tests_groups=[
            _link("materialtest", "اختبارات الخامات"),
            _link("materialspecification", "مواصفات الخامات"),
        ],
        storage_groups=[
            _link("materialstorage", "المخازن"),
            _link("inventorytransaction", "حركات المخزون"),
            _link("rawmateriallot", "لوطات الخامات"),
            _link("rawmaterialsample", "عينات الخامات"),
            _link("rawmaterialanalysis", "تحليلات الخامات"),
        ],
        company_groups=[],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def material_forms_settings(request):
    """أشكال الخامات وأنواع التعبئة — القوائم التي يختار منها المخزن، يضيفها ويعدّلها من هنا."""
    from warehousing.raw_materials.models import MaterialForm, PackingType

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        action = payload.get("action")
        if action in ("add_form", "rename_form", "delete_form"):
            name = (payload.get("name") or "").strip()
            if action == "add_form":
                material = Material.objects.filter(pk=payload.get("material_id")).first()
                if not material:
                    return JsonResponse({"status": "error", "message": "الخامة غير موجودة"}, status=404)
                if not name:
                    return JsonResponse({"status": "error", "message": "اكتب اسم الشكل"}, status=400)
                if MaterialForm.objects.filter(material=material, name=name).exists():
                    return JsonResponse({"status": "error", "message": "الشكل ده موجود للخامة دي بالفعل"}, status=400)
                MaterialForm.objects.create(material=material, name=name[:60])
                return JsonResponse({"status": "ok"})
            form = MaterialForm.objects.filter(pk=payload.get("form_id")).first()
            if not form:
                return JsonResponse({"status": "error", "message": "الشكل غير موجود"}, status=404)
            if action == "delete_form":
                form.delete()
                return JsonResponse({"status": "ok"})
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب الاسم الجديد"}, status=400)
            form.name = name[:60]
            form.save(update_fields=["name"])
            return JsonResponse({"status": "ok"})

        if action in ("add_packing", "rename_packing", "delete_packing"):
            name = (payload.get("name") or "").strip()
            if action == "add_packing":
                if not name:
                    return JsonResponse({"status": "error", "message": "اكتب نوع التعبئة"}, status=400)
                if PackingType.objects.filter(name=name).exists():
                    return JsonResponse({"status": "error", "message": "النوع ده موجود بالفعل"}, status=400)
                PackingType.objects.create(name=name[:80])
                return JsonResponse({"status": "ok"})
            packing = PackingType.objects.filter(pk=payload.get("packing_id")).first()
            if not packing:
                return JsonResponse({"status": "error", "message": "النوع غير موجود"}, status=404)
            if action == "delete_packing":
                packing.delete()
                return JsonResponse({"status": "ok"})
            if not name:
                return JsonResponse({"status": "error", "message": "اكتب الاسم الجديد"}, status=400)
            packing.name = name[:80]
            packing.save(update_fields=["name"])
            return JsonResponse({"status": "ok"})

        return JsonResponse({"status": "error", "message": "إجراء غير معروف"}, status=400)

    forms = {}
    for f in MaterialForm.objects.select_related("material").order_by("name"):
        forms.setdefault(f.material_id, []).append({"id": f.pk, "name": f.name})
    materials = [
        {"id": m.pk, "name": m.material_name, "forms": forms.get(m.pk, [])}
        for m in Material.objects.filter(is_active=True).order_by("material_name")
    ]
    context = _admin_context(
        request,
        title="أشكال الخامات والتعبئة",
        materials_json=materials,
        packing_json=list(PackingType.objects.values("id", "name")),
        hub_url=reverse("warehousing:raw_materials_hub"),
        settings_url=reverse("warehousing:warehousing_settings"),
    )
    return render(request, "warehousing/material_forms_settings.html", context)


@staff_member_required
def coming_soon(request, section_name):
    context = _admin_context(
        request,
        title=section_name,
        section_name=section_name,
    )
    return render(request, "warehousing/coming_soon.html", context)


@stage_required("security")
@staff_member_required
def delivery_entry(request):
    """Delivery entry sheet — receipts are warehouse-level, no plant involved."""
    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "Invalid data"}, status=400)
        saved = 0
        errors = []
        for row in payload.get("rows", []):
            material = Material.objects.filter(pk=row.get("material_id")).first()
            if not material:
                errors.append("لازم تختار الخامة")
                continue
            date_str = (row.get("arrived_date") or "").strip()
            time_str = (row.get("arrived_time") or "").strip() or "00:00"
            try:
                arrived_at = timezone.make_aware(
                    timezone.datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
                )
            except Exception:
                arrived_at = timezone.now()
            delivery = RawMaterialDelivery.objects.create(
                material=material,
                driver_name=(row.get("driver_name") or "").strip()[:100],
                arrived_at=arrived_at,
                notes=(row.get("notes") or "").strip(),
                user=request.user,
                status=RawMaterialDelivery.STATUS_ARRIVED,
            )
            # الإشعار بيروح لمرحلة الاستلام في المخزن، برابط الشحنة نفسها
            notify_next(
                delivery,
                title=f"شاحنة وصلت — {delivery.material.material_name}"
                      + (f" ({delivery.driver_name})" if delivery.driver_name else "")
                      + " — في انتظار الاستلام وكتابة البيانات",
                body=(delivery.notes or "")[:200],
            )
            saved += 1
        if errors:
            return JsonResponse({"status": "error", "message": "; ".join(errors)}, status=400)
        return JsonResponse({"status": "ok", "rows_saved": saved})

    materials = Material.objects.filter(is_active=True).order_by("material_name")
    suppliers = Supplier.objects.filter(is_active=True).order_by("supplier_name")
    storages = MaterialStorage.objects.filter(is_active=True)

    context = _admin_context(
        request,
        title="تسجيل وصول شاحنة",
        materials=materials,
        suppliers=suppliers,
        storages=storages,
        materials_json=list(materials.values("id", "material_name")),
        suppliers_json=list(suppliers.values("id", "supplier_name")),
        storages_json=list(storages.values("id", "material_id", "storage_name")),
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/delivery_entry.html", context)


@staff_member_required
def deliveries_data(request):
    """List of previous deliveries — warehouse-level (same layout as Factory data page)."""
    deliveries = (
        RawMaterialDelivery.objects.select_related("material", "supplier", "storage")
        .filter(status__in=[
            RawMaterialDelivery.STATUS_WRITTEN,
            RawMaterialDelivery.STATUS_SAMPLED,
            RawMaterialDelivery.STATUS_DECIDED,
            RawMaterialDelivery.STATUS_WEIGHED,
        ])
        .order_by("-arrived_at")
    )
    for d in deliveries:
        d.wait_label = _pick(chain_turn(d)[1])
    context = _admin_context(
        request,
        title="Deliveries Data",
        deliveries=deliveries,
        hub_url=reverse("warehousing:raw_materials_hub"),
        data_entry_url=reverse("warehousing:delivery_entry"),
    )
    return render(request, "warehousing/data.html", context)


@staff_member_required
def delivery_edit(request, delivery_id):
    """View/edit a single delivery (no creation from here)."""
    delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
    if not delivery:
        return redirect("warehousing:deliveries_data")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "Invalid data"}, status=400)
        errors = save_delivery_edits(payload.get("rows", []), request.user)
        if errors:
            return JsonResponse({"status": "error", "message": "; ".join(errors)}, status=400)
        return JsonResponse({"status": "ok"})

    materials = Material.objects.filter(is_active=True).order_by("material_name")
    suppliers = Supplier.objects.filter(is_active=True).order_by("supplier_name")
    storages = MaterialStorage.objects.filter(is_active=True)

    context = _admin_context(
        request,
        title="Edit Delivery - " + delivery.material.material_name,
        row=delivery_row_data(delivery),
        materials_json=list(materials.values("id", "material_name")),
        suppliers_json=list(suppliers.values("id", "supplier_name")),
        storages_json=list(storages.values("id", "material_id", "storage_name")),
        data_url=reverse("warehousing:deliveries_data"),
    )
    return render(request, "warehousing/delivery_edit.html", context)


@staff_member_required
def delivery_note(request, delivery_id):
    """إذن استلام مطبوع: شعار الشركة في الرأس، بيانات المخزن، سطر توقيعات، وتذييل بالمراجعة."""
    delivery = (
        RawMaterialDelivery.objects.filter(pk=delivery_id)
        .select_related("material", "supplier", "storage", "user")
        .first()
    )
    if not delivery:
        return redirect("warehousing:deliveries_data")
    context = _admin_context(
        request,
        title="إذن استلام خامة",
        delivery=delivery,
        print_title="إذن استلام خامة",
        print_form_code="EV-WH-F-01",
        print_revision="Rev. 00",
        print_doc_no=f"#{delivery.pk}",
    )
    return render(request, "warehousing/delivery_note.html", context)


@staff_member_required
def deliveries_reports(request):
    """تقارير المخزن: الوارد لكل خامة ومورد، والقرارات، وحركة المخزون — في فترة."""
    from django.db.models import Count, Sum

    from warehousing.raw_materials.models import WeighbridgeTicket

    try:
        days = int(request.GET.get("days") or 30)
    except (TypeError, ValueError):
        days = 30
    since = timezone.now() - timezone.timedelta(days=days)

    deliveries = RawMaterialDelivery.objects.filter(arrived_at__gte=since).select_related("material", "supplier")

    by_material = []
    for row in (
        deliveries.values("material__material_name")
        .annotate(count=Count("id"), tons=Sum("weight_tons"))
        .order_by("-tons")
    ):
        by_material.append({
            "material": row["material__material_name"],
            "count": row["count"],
            "tons": row["tons"] or 0,
        })

    by_supplier = []
    for row in (
        deliveries.exclude(supplier__isnull=True)
        .values("supplier__supplier_name")
        .annotate(count=Count("id"), tons=Sum("weight_tons"))
        .order_by("-count")
    ):
        by_supplier.append({
            "supplier": row["supplier__supplier_name"],
            "count": row["count"],
            "tons": row["tons"] or 0,
        })

    tickets = WeighbridgeTicket.objects.filter(weighed_at__gte=since, direction=WeighbridgeTicket.DIRECTION_IN)
    decisions = {
        "accepted": deliveries.filter(decision=RawMaterialDelivery.DECISION_ACCEPTED).count(),
        "deduction": deliveries.filter(decision=RawMaterialDelivery.DECISION_ACCEPTED_WITH_DEDUCTION).count(),
        "rejected": deliveries.filter(decision=RawMaterialDelivery.DECISION_REJECTED).count(),
        "pending": deliveries.filter(decision__isnull=True).count(),
    }

    context = _admin_context(
        request,
        title="تقارير المخزن",
        by_material=by_material,
        by_supplier=by_supplier,
        decisions=decisions,
        totals={
            "deliveries": deliveries.count(),
            "tons": deliveries.aggregate(t=Sum("weight_tons"))["t"] or 0,
            "tickets": tickets.count(),
            "ticket_tons": sum((t.net_weight for t in tickets), Decimal("0")),
        },
        days=days,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/delivery_reports.html", context)


@staff_member_required
def deliveries_analysis(request):
    """Data Analysis — ready for future implementation."""
    context = _admin_context(
        request,
        title="Delivery Data Analysis",
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Raw Materials — New Features ────────────────────────────

@stage_required("lab")
@staff_member_required
def analysis1_entry(request):
    """تحليل أولي — كل الشاحنات في السلسلة ظاهرة، والسحب متاح لما دور المعمل بس."""
    deliveries = RawMaterialDelivery.objects.filter(
        status__in=[
            RawMaterialDelivery.STATUS_ARRIVED,
            RawMaterialDelivery.STATUS_WRITTEN,
            RawMaterialDelivery.STATUS_SAMPLED,
            RawMaterialDelivery.STATUS_DECIDED,
        ]
    ).select_related("material", "supplier", "storage").order_by("-arrived_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        delivery_id = payload.get("delivery_id")
        test_results = payload.get("test_results", [])

        delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
        if not delivery:
            return JsonResponse({"status": "error", "message": "الشحنة غير موجودة"}, status=404)
        if delivery.status != RawMaterialDelivery.STATUS_WRITTEN:
            return JsonResponse(
                {"status": "error", "message": "المعمل يسحب بعد ما المخزن يستلم الشحنة ويكتب بياناتها"},
                status=400,
            )

        sample = RawMaterialSample.objects.create(
            sample_stage=RawMaterialSample.STAGE_RECEIPT,
            material=delivery.material,
            delivery=delivery,
            sample_number=RawMaterialSample.objects.filter(
                material=delivery.material, sample_stage=RawMaterialSample.STAGE_RECEIPT
            ).count() + 1,
            sampled_at=timezone.now(),
            sampled_by=str(request.user),
            user=request.user,
            notes=payload.get("notes", ""),
        )
        if delivery.status == RawMaterialDelivery.STATUS_WRITTEN:
            delivery.status = RawMaterialDelivery.STATUS_SAMPLED
            delivery.save(update_fields=["status"])
        notify_next(
            delivery,
            title=f"العينة {sample.sample_number} للشحنة {delivery.vehicle_number} سُحبت وحُلّلت — في انتظار قرار مراقبة الجودة",
            body=f"{delivery.material.material_name} — {len(test_results)} اختبار",
        )

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.create(
                    sample=sample,
                    test=test,
                    result=tr.get("result"),
                    remarks=tr.get("remarks", ""),
                )

        return JsonResponse({"status": "ok", "sample_id": sample.pk})

    delivery_json = [chain_row(d, "lab") for d in deliveries]
    tests_json = list(MaterialTest.objects.values("id", "test_name", "unit"))

    context = _admin_context(
        request,
        title="تحليل أولي",
        deliveries_json=delivery_json,
        ready_count=sum(1 for d in deliveries if d.status == RawMaterialDelivery.STATUS_WRITTEN),
        waiting_count=sum(1 for d in deliveries if d.status != RawMaterialDelivery.STATUS_WRITTEN),
        tests_json=tests_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/analysis1_entry.html", context)


@stage_required("lab")
@staff_member_required
def chemical_analysis(request, sample_id=None):
    """تحليل كيميائي — إدخال نتائج الاختبارات لعينة."""
    sample = None
    if sample_id:
        sample = RawMaterialSample.objects.filter(pk=sample_id).select_related(
            "material", "delivery", "delivery__supplier"
        ).first()
        if not sample:
            return redirect("warehousing:raw_materials_hub")

    samples = RawMaterialSample.objects.select_related(
        "material", "delivery"
    ).order_by("-sampled_at")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        sid = payload.get("sample_id")
        test_results = payload.get("test_results", [])

        target = RawMaterialSample.objects.filter(pk=sid).first()
        if not target:
            return JsonResponse({"status": "error", "message": "العينة غير موجودة"}, status=404)

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.update_or_create(
                    sample=target,
                    test=test,
                    defaults={
                        "result": tr.get("result"),
                        "remarks": tr.get("remarks", ""),
                    },
                )

        return JsonResponse({"status": "ok"})

    samples_json = list(
        samples.values("id", "material__material_name", "sample_stage", "sample_number", "sampled_at")
    )
    tests_json = list(MaterialTest.objects.all().values("id", "test_name", "unit"))
    sample_details_json = None
    if sample:
        existing = list(sample.analyses.select_related("test").values("test_id", "result", "remarks"))
        sample_details_json = {
            "sample_id": sample.pk,
            "material": sample.material.material_name,
            "stage": sample.get_sample_stage_display(),
            "results": existing,
        }

    context = _admin_context(
        request,
        title="تحليل كيميائي",
        samples_json=samples_json,
        tests_json=tests_json,
        sample_details_json=sample_details_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/chemical_analysis.html", context)


@stage_required("storage")
@staff_member_required
def weighing_entry(request):
    """وزن الشحنة — تسجيل الوزن الفعلي واختيار المخزن وتحديث المخزون تلقائياً.

    الوزن جزء من الاستلام، فالمخزون على مستوى المخزن وليس المصنع.
    """
    chain = RawMaterialDelivery.objects.filter(
        status__in=[
            RawMaterialDelivery.STATUS_ARRIVED,
            RawMaterialDelivery.STATUS_WRITTEN,
            RawMaterialDelivery.STATUS_SAMPLED,
            RawMaterialDelivery.STATUS_DECIDED,
            RawMaterialDelivery.STATUS_WEIGHED,
        ]
    ).exclude(decision=RawMaterialDelivery.DECISION_REJECTED).select_related("material", "storage").order_by("-arrived_at")
    deliveries = [d for d in chain if d.status == RawMaterialDelivery.STATUS_WEIGHED]

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        delivery_id = payload.get("delivery_id")
        actual_weight = payload.get("actual_weight")
        storage_id = payload.get("storage_id")

        if not all([delivery_id, actual_weight, storage_id]):
            return JsonResponse({"status": "error", "message": "لازم تكمل كل الحقول"}, status=400)

        from decimal import Decimal as D
        try:
            actual_weight = D(str(actual_weight))
        except (ValueError, TypeError):
            return JsonResponse({"status": "error", "message": "الوزن غير صحيح"}, status=400)

        delivery = RawMaterialDelivery.objects.filter(pk=delivery_id).first()
        if not delivery:
            return JsonResponse({"status": "error", "message": "الشحنة غير موجودة"}, status=404)
        if delivery.status != RawMaterialDelivery.STATUS_WEIGHED:
            return JsonResponse(
                {"status": "error", "message": "الشحنة لسه ما اتوزنتش — الاستلام بعد الميزان"},
                status=400,
            )

        storage = MaterialStorage.objects.filter(pk=storage_id).first()
        if not storage:
            return JsonResponse({"status": "error", "message": "المخزن غير موجود"}, status=404)

        # الوزن الفعلي هو وزن الشحنة — مفيش وزن معلن تاني في المنظومة
        delivery.weight_tons = actual_weight
        delivery.save(update_fields=["weight_tons"])

        record_inventory_movement(
            user=request.user,
            material=delivery.material,
            plant=None,
            storage=storage,
            movement_type=InventoryTransaction.MOVEMENT_IN,
            quantity_tons=actual_weight,
            notes=f"وزن فعلي للشحنة {delivery.vehicle_number}",
            reference_delivery=delivery,
        )

        notify_stage_work(
            "plant_issue",
            f"الشحنة {delivery.vehicle_number} دخلت المخزن ({actual_weight} طن) — جاهزة للصرف للمصنع",
            body=f"{delivery.material.material_name} في {storage.storage_name}",
            obj=delivery,
        )
        return JsonResponse({"status": "ok"})

    deliveries_json = []
    for d in chain:
        row = chain_row(d, "storage")
        row["material_id"] = d.material_id
        deliveries_json.append(row)
    storages_json = list(
        MaterialStorage.objects.filter(is_active=True).values("id", "material_id", "storage_name")
    )

    context = _admin_context(
        request,
        title="الاستلام بعد الوزن",
        deliveries_json=deliveries_json,
        storages_json=storages_json,
        chain_rows=[chain_row(d, "storage") for d in chain],
        ready_count=sum(1 for d in chain if d.status == RawMaterialDelivery.STATUS_WEIGHED),
        waiting_count=sum(
            1
            for d in chain
            if d.status == RawMaterialDelivery.STATUS_DECIDED
            and d.decision != RawMaterialDelivery.DECISION_REJECTED
        ),
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/weighing_entry.html", context)


@stage_required("plant")
@staff_member_required
def issue_entry(request):
    """صرف وتسوية المواد الخام.

    الصرف هو الحركة الوحيدة المرتبطة بمصنع (المصنع المستلم)؛ التسوية على مستوى المخزن.
    """
    storages = MaterialStorage.objects.filter(
        is_active=True
    ).select_related("material").order_by("material__material_name")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        movement_type = payload.get("movement_type")
        storage_id = payload.get("storage_id")
        quantity = payload.get("quantity_tons")
        notes = payload.get("notes", "")
        factory_plant_id = payload.get("factory_plant_id")

        from decimal import Decimal as D
        try:
            quantity = D(str(quantity))
        except (ValueError, TypeError):
            return JsonResponse({"status": "error", "message": "الكمية غير صحيحة"}, status=400)

        storage = MaterialStorage.objects.filter(pk=storage_id).first()
        if not storage:
            return JsonResponse({"status": "error", "message": "المخزن غير موجود"}, status=404)

        try:
            target_plant = None
            if movement_type == InventoryTransaction.MOVEMENT_OUT:
                if not factory_plant_id:
                    return JsonResponse({"status": "error", "message": "لازم تحدد المصنع المستلم"}, status=400)
                target_plant = Plant.objects.filter(pk=factory_plant_id).first()
                if not target_plant:
                    return JsonResponse({"status": "error", "message": "المصنع غير موجود"}, status=404)
                issue = issue_inventory(
                    user=request.user,
                    material=storage.material,
                    plant=target_plant,
                    storage=storage,
                    quantity_tons=quantity,
                    notes=notes,
                )
                notify_stage_work(
                    "plant_receipt",
                    f"صرف {quantity} طن {storage.material.material_name} إلى {target_plant.plant_name} — في انتظار استلام المصنع",
                    body=notes[:200],
                    obj=issue,
                    plant=target_plant,
                )
            elif movement_type == InventoryTransaction.MOVEMENT_ADJUSTMENT:
                adjust_inventory(
                    user=request.user,
                    material=storage.material,
                    plant=None,
                    storage=storage,
                    quantity_tons=quantity,
                    notes=notes,
                )
            else:
                return JsonResponse({"status": "error", "message": "نوع الحركة غير صحيح"}, status=400)
        except ValueError as e:
            return JsonResponse({"status": "error", "message": str(e)}, status=400)

        # The screen has to show the effect where the numbers are: the storage's
        # balance after the movement, and — for an issue — the plant's balance of
        # that material, so nobody has to hunt for the change on another page.
        from factory.plant_material import plant_material_rows

        storage.refresh_from_db()
        result = {
            "status": "ok",
            "storage_id": storage.pk,
            "storage_name": storage.storage_name,
            "storage_balance": str(storage.current_balance),
            "material": storage.material.material_name,
            "movement_type": movement_type,
            "quantity_tons": str(quantity),
            "when": timezone.localtime(timezone.now()).strftime("%Y-%m-%d %H:%M"),
        }
        if target_plant is not None:
            plant_row = next(
                (row for row in plant_material_rows(target_plant) if row["material"] == storage.material.material_name),
                None,
            )
            result.update(
                {
                    "plant_id": target_plant.pk,
                    "plant_name": target_plant.plant_name,
                    "plant_balance": str(plant_row["on_hand"]) if plant_row else "0.000",
                }
            )
        return JsonResponse(result)

    storages_json = [
        {
            "id": st.pk,
            "material_id": st.material_id,
            "storage_name": st.storage_name,
            "material__material_name": st.material.material_name,
            "balance": str(st.current_balance),
        }
        for st in storages
    ]
    factories_json = [{"id": p.pk, "plant_name": p.plant_name} for p in Plant.objects.all().order_by("plant_name")]
    recent_issues = (
        InventoryTransaction.objects.filter(
            movement_type=InventoryTransaction.MOVEMENT_OUT, plant__isnull=False
        )
        .select_related("material", "plant", "storage")
        .order_by("-transaction_date")[:12]
    )

    context = _admin_context(
        request,
        title="صرف وتسوية المواد",
        storages_json=storages_json,
        factories_json=factories_json,
        recent_issues=recent_issues,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/issue_entry.html", context)


@stage_required("qc")
@staff_member_required
def analysis2_entry(request):
    """تحليل ثاني — عينات متعددة المراحل (قبل/بعد الطحن)."""
    samples = RawMaterialSample.objects.select_related(
        "material", "delivery"
    ).order_by("-sampled_at")

    materials = Material.objects.filter(is_active=True).order_by("material_name")

    if request.method == "POST":
        try:
            payload = json.loads(request.body)
        except json.JSONDecodeError:
            return JsonResponse({"status": "error", "message": "بيانات غير صحيحة"}, status=400)

        material_id = payload.get("material_id")
        stage = payload.get("stage")
        test_results = payload.get("test_results", [])
        notes = payload.get("notes", "")

        if not material_id or not stage:
            return JsonResponse({"status": "error", "message": "لازم تختار المادة والمرحلة"}, status=400)

        material = Material.objects.filter(pk=material_id).first()
        if not material:
            return JsonResponse({"status": "error", "message": "الخام غير موجودة"}, status=404)

        next_num = RawMaterialSample.objects.filter(
            material=material, sample_stage=stage
        ).count() + 1

        sample = RawMaterialSample.objects.create(
            sample_stage=stage,
            material=material,
            sample_number=next_num,
            sampled_at=timezone.now(),
            sampled_by=str(request.user),
            user=request.user,
            notes=notes,
        )

        for tr in test_results:
            test = MaterialTest.objects.filter(pk=tr.get("test_id")).first()
            if test:
                RawMaterialAnalysis.objects.create(
                    sample=sample,
                    test=test,
                    result=tr.get("result"),
                    remarks=tr.get("remarks", ""),
                )

        return JsonResponse({"status": "ok", "sample_id": sample.pk})

    materials_json = list(materials.values("id", "material_name"))
    tests_json = list(MaterialTest.objects.all().values("id", "test_name", "unit"))
    samples_json = list(
        samples.values("id", "material__material_name", "sample_stage", "sample_number", "sampled_at", "sampled_by")
    )

    context = _admin_context(
        request,
        title="تحليل ثاني",
        materials_json=materials_json,
        tests_json=tests_json,
        samples_json=samples_json,
        hub_url=reverse("warehousing:raw_materials_hub"),
    )
    return render(request, "warehousing/analysis2_entry.html", context)


# ── Spare Parts ──────────────────────────────────────────────

@staff_member_required
def spare_parts_hub(request):
    context = _admin_context(
        request,
        title=_("Spare Parts"),
        settings_url=reverse("warehousing:spare_parts_settings"),
        data_url=reverse("warehousing:spare_parts_data"),
        reports_url=reverse("warehousing:spare_parts_reports"),
        data_analysis_url=reverse("warehousing:spare_parts_analysis"),
    )
    return render(request, "warehousing/spare_parts_hub.html", context)


@staff_member_required
def spare_parts_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:spare_parts_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Spare Parts Settings"),
        hub_url=reverse("warehousing:spare_parts_hub"),
        items_groups=[
            _link("sparepartitem", _("Spare Part Items")),
        ],
        transactions_groups=[
            _link("sparepartstocktransaction", _("Stock Transactions")),
            _link("receivingvoucher", _("Receiving Vouchers")),
            _link("issuevoucher", _("Issue Vouchers")),
        ],
        stock_groups=[
            _link("sparepartstockbalance", _("Stock Balances")),
            _link("stockcount", _("Stock Counts")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def spare_parts_data(request):
    items = SparePartItem.objects.all().order_by("item_name")
    balances = {
        b.item_id: b for b in SparePartStockBalance.objects.select_related("item").all()
    }
    rows = []
    for item in items:
        bal = balances.get(item.pk)
        rows.append({
            "item": item,
            "total_stock": bal.total_stock if bal else 0,
            "available": bal.available if bal else 0,
            "on_loan": bal.on_loan if bal else 0,
            "in_maintenance": bal.in_maintenance if bal else 0,
        })
    context = _admin_context(
        request,
        title=_("Spare Parts Data"),
        rows=rows,
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/spare_parts_data.html", context)


@staff_member_required
def spare_parts_reports(request):
    context = _admin_context(
        request,
        title=_("Spare Parts Reports"),
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def spare_parts_analysis(request):
    context = _admin_context(
        request,
        title=_("Spare Parts Analysis"),
        hub_url=reverse("warehousing:spare_parts_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Packaging Materials ──────────────────────────────────────

@staff_member_required
def packaging_hub(request):
    context = _admin_context(
        request,
        title=_("Packaging Materials"),
        settings_url=reverse("warehousing:packaging_settings"),
        data_url=reverse("warehousing:packaging_data"),
        reports_url=reverse("warehousing:packaging_reports"),
        data_analysis_url=reverse("warehousing:packaging_analysis"),
    )
    return render(request, "warehousing/packaging_hub.html", context)


@staff_member_required
def packaging_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:packaging_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Packaging Settings"),
        hub_url=reverse("warehousing:packaging_hub"),
        materials_groups=[
            _link("packagingmaterial", _("Packaging Materials")),
            _link("packagingsupplier", _("Packaging Suppliers")),
        ],
        transactions_groups=[
            _link("packagingreceiving", _("Receiving Records")),
            _link("packagingstockledger", _("Stock Ledger")),
        ],
        stock_groups=[
            _link("packagingstockbalance", _("Stock Balances")),
            _link("factorypackagingstock", _("Factory Packaging Stock")),
            _link("packingoperation", _("Packing Operations")),
            _link("packagingreconciliation", _("Reconciliation")),
            _link("supplierevaluation", _("Supplier Evaluation")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def packaging_data(request):
    materials = PackagingMaterial.objects.all().order_by("material_name")
    balances = {
        b.material_id: b for b in PackagingStockBalance.objects.select_related("material").all()
    }
    rows = []
    for mat in materials:
        bal = balances.get(mat.pk)
        rows.append({
            "material": mat,
            "qty": bal.quantity if bal else 0,
        })
    context = _admin_context(
        request,
        title=_("Packaging Data"),
        rows=rows,
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/packaging_data.html", context)


@staff_member_required
def packaging_reports(request):
    context = _admin_context(
        request,
        title=_("Packaging Reports"),
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def packaging_analysis(request):
    context = _admin_context(
        request,
        title=_("Packaging Analysis"),
        hub_url=reverse("warehousing:packaging_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


# ── Final Products ───────────────────────────────────────────

@staff_member_required
def final_products_hub(request):
    context = _admin_context(
        request,
        title=_("Final Products"),
        settings_url=reverse("warehousing:final_products_settings"),
        data_url=reverse("warehousing:final_products_data"),
        reports_url=reverse("warehousing:final_products_reports"),
        data_analysis_url=reverse("warehousing:final_products_analysis"),
    )
    return render(request, "warehousing/final_products_hub.html", context)


@staff_member_required
def final_products_settings(request):
    def _link(model, title):
        return {"url": reverse(f"admin:finished_products_{model}_changelist"), "title": title}

    context = _admin_context(
        request,
        title=_("Final Products Settings"),
        hub_url=reverse("warehousing:final_products_hub"),
        materials_groups=[
            _link("product", _("Products")),
        ],
        transactions_groups=[
            _link("stockledger", _("Stock Ledger")),
        ],
        stock_groups=[
            _link("stockbalance", _("Stock Balances")),
        ],
    )
    return render(request, "warehousing/warehousing_settings.html", context)


@staff_member_required
def final_products_data(request):
    products = FinishedProduct.objects.all().order_by("product_name")
    balances = FinishedStockBalance.objects.select_related("product", "plant").all()
    product_map = {}
    for b in balances:
        key = b.product_id
        if key not in product_map:
            product_map[key] = {"total": 0, "reserved": 0, "available": 0}
        product_map[key]["total"] += b.total_stock
        product_map[key]["reserved"] += b.reserved
        product_map[key]["available"] += b.available
    rows = []
    for p in products:
        agg = product_map.get(p.pk, {"total": 0, "reserved": 0, "available": 0})
        rows.append({"product": p, **agg})
    context = _admin_context(
        request,
        title=_("Final Products Data"),
        rows=rows,
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/final_products_data.html", context)


@staff_member_required
def final_products_reports(request):
    context = _admin_context(
        request,
        title=_("Final Products Reports"),
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)


@staff_member_required
def final_products_analysis(request):
    context = _admin_context(
        request,
        title=_("Final Products Analysis"),
        hub_url=reverse("warehousing:final_products_hub"),
    )
    return render(request, "warehousing/coming_soon.html", context)
