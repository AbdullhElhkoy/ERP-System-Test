"""لوحات الإدارات ومقارنة المصانع.

كل إدارة ليها شاشتها: اللي مستني دورها عندها الآن، بالأرقام وبأقدم السجلات،
والروابط بتفتح نفس شاشة المرحلة. المقارنة بين المصانع بتقرا نفس الأرقام
للمصانع كلها في جدول واحد.
"""

from decimal import Decimal

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language

from core.stages import stage_link
from factory.models import PackingRecord, ProductionBatch, QualityBatch
from lab.models import Sample
from orders.models import SalesOrder, Shipment
from plants.models import Plant
from quality_control.models import NonConformanceReport, QualityDecision
from warehousing.raw_materials.models import RawMaterialDelivery, WeighbridgeTicket


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _age(value):
    """عمر السجل: من إمتى وهو مستني."""
    if not value:
        return ""
    seconds = (timezone.now() - value).total_seconds()
    if seconds < 3600:
        minutes = max(int(seconds // 60), 1)
        return _t(f"{minutes} دقيقة", f"{minutes}m")
    if seconds < 86400:
        hours = int(seconds // 3600)
        return _t(f"{hours} ساعة", f"{hours}h")
    days = int(seconds // 86400)
    return _t(f"{days} يوم", f"{days}d")


def _row(text, meta, when, url, tag=""):
    return {"text": text, "meta": meta, "age": _age(when), "url": url, "tag": tag}


def _unit(order):
    """وحدة الطلبية بالعربي: tons تتكتب طن."""
    unit = (order.unit or "").strip()
    if unit.lower() in ("tons", "ton", "طن"):
        return _t("طن", "t")
    return unit


def _delivery_row(delivery, stage):
    supplier = delivery.supplier.supplier_name if delivery.supplier else _t("بدون مورد", "no supplier")
    return _row(
        f"{delivery.material} — {delivery.vehicle_number or _t('بدون رقم', 'no plate')}",
        supplier,
        delivery.arrived_at,
        stage_link(stage, delivery),
        delivery.get_status_display(),
    )


def _queue(title, rows, empty, hint=""):
    return {"title": title, "rows": rows, "count": len(rows), "empty": empty, "hint": hint}


def _kpi(label, value, hint=""):
    return {"label": label, "value": value, "hint": hint}


# ---------------------------------------------------------------- الإدارات

def _store(since):
    arrived = RawMaterialDelivery.objects.filter(status=RawMaterialDelivery.STATUS_ARRIVED).select_related("material", "supplier").order_by("arrived_at")
    weighed = RawMaterialDelivery.objects.filter(status=RawMaterialDelivery.STATUS_WEIGHED).select_related("material", "supplier").order_by("arrived_at")
    accepted = RawMaterialDelivery.objects.filter(
        decision__in=[RawMaterialDelivery.DECISION_ACCEPTED, RawMaterialDelivery.DECISION_ACCEPTED_WITH_DEDUCTION],
        arrived_at__gte=since,
    )
    return {
        "kpis": [
            _kpi(_t("مستنية الكتابة", "Waiting to be written"), arrived.count()),
            _kpi(_t("مستنية الاستلام بعد الوزن", "Waiting receipt after weighing"), weighed.count()),
            _kpi(_t("مقبولة ٣٠ يوم", "Accepted 30d"), accepted.count()),
            _kpi(_t("أطنان مقبولة ٣٠ يوم", "Accepted tons 30d"), f"{accepted.aggregate(t=Sum('weight_tons'))['t'] or Decimal('0'):.3f}"),
        ],
        "queues": [
            _queue(
                _t("شحنات وصلت ومستنية المخزن يكتبها", "Trucks arrived, waiting for the store"),
                [_delivery_row(d, "store_intake") for d in arrived[:20]],
                _t("مفيش شحنة مستنية الكتابة.", "No truck is waiting to be written."),
                _t("الشحنة بتفضل هنا لحد ما المخزن يكتب المورد والوزن والشكل.", "A truck stays here until the store writes supplier, weight and form."),
            ),
            _queue(
                _t("شحنات اتوزنت ومستنية الاستلام النهائي", "Weighed trucks, waiting for final receipt"),
                [_delivery_row(d, "store_receipt") for d in weighed[:20]],
                _t("مفيش شحنة مستنية الاستلام بعد الوزن.", "No weighed truck is waiting for receipt."),
            ),
        ],
    }


def _scale(since):
    decided = (
        RawMaterialDelivery.objects.filter(status=RawMaterialDelivery.STATUS_DECIDED)
        .exclude(decision=RawMaterialDelivery.DECISION_REJECTED)
        .select_related("material", "supplier")
        .order_by("arrived_at")
    )
    tickets = WeighbridgeTicket.objects.filter(weighed_at__gte=since)
    today = timezone.localtime().date()
    return {
        "kpis": [
            _kpi(_t("قسائم اليوم", "Tickets today"), sum(1 for t in tickets if timezone.localtime(t.weighed_at).date() == today)),
            _kpi(_t("قسائم ٣٠ يوم", "Tickets 30d"), tickets.count()),
            _kpi(_t("صافي أطنان ٣٠ يوم", "Net tons 30d"), f"{tickets.aggregate(t=Sum('net_weight'))['t'] or Decimal('0'):.3f}"),
            _kpi(_t("مستنية الوزن", "Waiting to be weighed"), decided.count()),
        ],
        "queues": [
            _queue(
                _t("شحنات اتقررت ومستنية قسيمة الميزان", "Accepted trucks, waiting for a weighbridge ticket"),
                [_delivery_row(d, "weighing") for d in decided[:20]],
                _t("مفيش شحنة مستنية الوزن.", "No truck is waiting to be weighed."),
                _t("القسيمة بتتكتب بعد قرار الجودة، والوزن الصافي هو وزن البسيكول.", "The ticket is written after the quality decision; the net weight is the scale weight."),
            ),
        ],
    }


def _lab(since):
    written = (
        RawMaterialDelivery.objects.filter(status=RawMaterialDelivery.STATUS_WRITTEN)
        .select_related("material", "supplier")
        .order_by("arrived_at")
    )
    pending = (
        Sample.objects.filter(status__in=[
            Sample.STATUS_COLLECTED, Sample.STATUS_UNDER_ANALYSIS, Sample.STATUS_RESULTS_ENTERED,
        ]).select_related("plant", "packing_type").order_by("created_at")
    )
    ready = Sample.objects.filter(status=Sample.STATUS_READY_FOR_DECISION).count()
    return {
        "kpis": [
            _kpi(_t("مستنية سحب وتحليل", "Waiting to be sampled"), written.count()),
            _kpi(_t("عينات في المعمل", "Samples in the lab"), pending.count()),
            _kpi(_t("عينات ٣٠ يوم", "Samples 30d"), Sample.objects.filter(created_at__gte=since).count()),
            _kpi(_t("جاهزة لقرار الجودة", "Ready for QC decision"), ready),
        ],
        "queues": [
            _queue(
                _t("شحنات مستنية سحب العينة وتحليلها", "Trucks waiting to be sampled and analysed"),
                [_delivery_row(d, "lab_sample") for d in written[:20]],
                _t("مفيش شحنة مستنية سحب عينة.", "No truck is waiting to be sampled."),
            ),
            _queue(
                _t("عينات مستنية نتيجة", "Samples waiting for results"),
                [
                    _row(
                        f"{s.sample_code} — {s.plant.plant_name}",
                        s.packing_type.name if s.packing_type else _t("بدون تعبئة", "no packing type"),
                        s.created_at,
                        reverse("lab:sample_sheet", args=[s.pk]),
                        s.get_status_display(),
                    )
                    for s in pending[:20]
                ],
                _t("مفيش عينة مستنية نتيجة.", "No sample is waiting for results."),
                _t("الشيت بيفتح على العينة نفسها: تدخل النتيجة وتقارن بحدود القبول.", "The sheet opens on the sample itself: enter the result and compare it with the acceptance limits."),
            ),
        ],
    }


def _quality(since):
    ready = (
        Sample.objects.filter(status=Sample.STATUS_READY_FOR_DECISION)
        .select_related("plant", "packing_type").order_by("created_at")
    )
    ncrs = NonConformanceReport.objects.filter(closed_at__isnull=True).select_related("batch", "batch__plant").order_by("opened_at")
    decisions = QualityDecision.objects.filter(sample__created_at__gte=since)
    hold_batches = QualityBatch.objects.filter(status=QualityBatch.STATUS_HOLD).select_related("plant").order_by("created_at")
    return {
        "kpis": [
            _kpi(_t("مستنية قرار", "Waiting for a decision"), ready.count()),
            _kpi(_t("قرارات ٣٠ يوم", "Decisions 30d"), decisions.count()),
            _kpi(_t("مرفوضة ٣٠ يوم", "Rejected 30d"), decisions.filter(final_decision=QualityDecision.DECISION_REJECT).count()),
            _kpi(_t("NCR مفتوح", "NCR open"), ncrs.count()),
        ],
        "queues": [
            _queue(
                _t("عينات جاهزة لقرار الجودة", "Samples ready for the QC decision"),
                [
                    _row(
                        f"{s.sample_code} — {s.plant.plant_name}",
                        s.packing_type.name if s.packing_type else _t("بدون تعبئة", "no packing type"),
                        s.created_at,
                        reverse("quality_control:quality_decision", args=[s.pk]),
                        s.get_status_display(),
                    )
                    for s in ready[:20]
                ],
                _t("مفيش عينة مستنية قرار.", "No sample is waiting for a decision."),
            ),
            _queue(
                _t("تقارير عدم مطابقة مفتوحة", "Open non-conformance reports"),
                [
                    _row(
                        f"{n.ncr_number} — {n.batch.batch_code if n.batch else ''}",
                        n.batch.plant.plant_name if n.batch and n.batch.plant else "",
                        n.opened_at,
                        reverse("quality_control:ncr_list") + f"?focus={n.pk}",
                        n.get_status_display() if hasattr(n, "get_status_display") else "",
                    )
                    for n in ncrs[:20]
                ],
                _t("مفيش NCR مفتوح.", "No open NCR."),
            ),
            _queue(
                _t("باتشات موقوفة", "Batches on hold"),
                [
                    _row(
                        f"{b.material} — {b.plant.plant_name}",
                        _t("موقوف لحد ما يتعالج", "held until it is cleared"),
                        b.created_at,
                        reverse("factory:quality_batches") + f"?focus={b.pk}",
                        b.get_status_display(),
                    )
                    for b in hold_batches[:20]
                ],
                _t("مفيش باتش موقوف.", "No batch on hold."),
            ),
        ],
    }


def _production(since):
    lots = ProductionBatch.objects.filter(received_at__gte=since)
    packed = PackingRecord.objects.filter(packed_at__gte=since)
    stages = [
        ("reaction", ProductionBatch.STATUS_RECEIVED, _t("استلام المصنع", "Plant receipt")),
        ("product", ProductionBatch.STATUS_REACTED, _t("قراءة التفاعل", "Reaction reading")),
        ("packing", ProductionBatch.STATUS_PRODUCED, _t("تسجيل المنتج النهائي", "Finished product")),
    ]
    queues = []
    for stage, status, label in stages:
        rows = (
            ProductionBatch.objects.filter(status=status)
            .select_related("plant").order_by("received_at")
        )
        queues.append(_queue(
            _t(f"لوطات مستنية {label}", f"Lots waiting for {label}"),
            [
                _row(
                    f"{b.material} — {b.plant.plant_name}",
                    f"{b.quantity_tons} " + _t("طن", "t"),
                    b.received_at,
                    stage_link(stage, b),
                    b.get_status_display(),
                )
                for b in rows[:20]
            ],
            _t("مفيش لوط مستني في المرحلة دي.", "No lot is waiting at this stage."),
        ))
    return {
        "kpis": [
            _kpi(_t("لوطات ٣٠ يوم", "Lots 30d"), lots.count()),
            _kpi(_t("أطنان مستلمة ٣٠ يوم", "Tons received 30d"), f"{lots.aggregate(t=Sum('quantity_tons'))['t'] or Decimal('0'):.3f}"),
            _kpi(_t("أطنان معبأة ٣٠ يوم", "Tons packed 30d"), f"{packed.aggregate(t=Sum('weight_tons'))['t'] or Decimal('0'):.3f}"),
            _kpi(_t("باتشات جودة ٣٠ يوم", "Quality batches 30d"), QualityBatch.objects.filter(created_at__gte=since).count()),
        ],
        "queues": queues,
    }


def _loading(since):
    prepared = Shipment.objects.filter(status=Shipment.STATUS_PREPARED).select_related("order", "plant").order_by("created_at")
    loaded = Shipment.objects.filter(status=Shipment.STATUS_LOADED).select_related("order", "plant").order_by("created_at")
    breaches = [
        s for s in Shipment.objects.filter(actual_tons__isnull=False, weight_approved_at__isnull=True)
        .select_related("order", "plant").order_by("created_at")
        if not s.within_tolerance
    ]
    unallocated = (
        SalesOrder.objects.filter(status=SalesOrder.STATUS_CONFIRMED, batch_allocations__isnull=True)
        .order_by("created_at")[:20]
    )
    locked = Shipment.objects.filter(status=Shipment.STATUS_LOCKED, created_at__gte=since)
    return {
        "kpis": [
            _kpi(_t("جاهزة للتحميل", "Ready to load"), prepared.count()),
            _kpi(_t("مستنية القفل", "Waiting to lock"), loaded.count()),
            _kpi(_t("أطنان مشحونة ٣٠ يوم", "Tons shipped 30d"), f"{locked.aggregate(t=Sum('actual_tons'))['t'] or Decimal('0'):.3f}"),
            _kpi(_t("خارج السماحية", "Out of tolerance"), len(breaches)),
        ],
        "queues": [
            _queue(
                _t("شحنات جاهزة للتحميل", "Shipments ready to load"),
                [
                    _row(
                        f"{s.order.order_number} — {s.plant.plant_name}",
                        f"{s.truck_number or _t('بدون شاحنة', 'no truck')} — {s.planned_tons} " + _t("طن مخطط", "planned t"),
                        s.created_at,
                        reverse("orders:shipment_loading") + f"?focus={s.pk}",
                        s.get_status_display(),
                    )
                    for s in prepared[:20]
                ],
                _t("مفيش شحنة جاهزة للتحميل.", "No shipment is ready to load."),
            ),
            _queue(
                _t("شحنات اتحملت ومستنية القفل والمستندات", "Loaded shipments waiting to be locked"),
                [
                    _row(
                        f"{s.order.order_number} — {s.plant.plant_name}",
                        f"{s.truck_number or _t('بدون شاحنة', 'no truck')} — {s.actual_tons} " + _t("طن فعلي", "actual t"),
                        s.created_at,
                        reverse("orders:shipment_documents") + f"?focus={s.pk}",
                        s.get_status_display(),
                    )
                    for s in loaded[:20]
                ],
                _t("مفيش شحنة مستنية القفل.", "No shipment is waiting to be locked."),
            ),
            _queue(
                _t("فرق وزن خارج السماحية ومستني اعتماد", "Weight out of tolerance, waiting for approval"),
                [
                    _row(
                        f"{s.order.order_number} — {s.plant.plant_name}",
                        f"{s.planned_tons} → {s.actual_tons} " + _t("طن", "t"),
                        s.created_at,
                        reverse("orders:shipment_loading") + f"?focus={s.pk}",
                        _t("خارج السماحية", "out of tolerance"),
                    )
                    for s in breaches[:20]
                ],
                _t("مفيش فرق وزن مستني اعتماد.", "No weight difference is waiting for approval."),
                _t("الشحنة بتفضل مفتوحة لحد ما الوزن يتعتمد، والمستندات مش بتصدر.", "The shipment stays open until the weight is approved; documents are not issued."),
            ),
            _queue(
                _t("طلبيات مؤكدة بدون تخصيص", "Confirmed orders without allocation"),
                [
                    _row(
                        f"{o.order_number} — {o.customer_name}",
                        f"{o.total_quantity} {_unit(o)}",
                        o.created_at,
                        reverse("orders:batch_allocation") + f"?focus={o.pk}",
                        o.get_status_display(),
                    )
                    for o in unallocated
                ],
                _t("مفيش طلبية مؤكدة مستنية تخصيص.", "No confirmed order is waiting for allocation."),
            ),
        ],
    }


DEPARTMENTS = [
    {
        "code": "store",
        "name": ("المخزن", "Store"),
        "desc": ("وصول الشاحنات، كتابة بياناتها، واستلامها بعد الوزن", "Truck arrivals, writing their details, receipt after weighing"),
        "icon": "warehouse",
        "build": _store,
    },
    {
        "code": "scale",
        "name": ("الميزان", "Weighbridge"),
        "desc": ("قسائم الوزن بعد قرار الجودة", "Weighbridge tickets after the quality decision"),
        "icon": "sliders",
        "build": _scale,
    },
    {
        "code": "lab",
        "name": ("المعمل", "Laboratory"),
        "desc": ("سحب العينات، إدخال النتائج، ومقارنتها بحدود القبول", "Sampling, entering results and comparing them with the limits"),
        "icon": "flask",
        "build": _lab,
    },
    {
        "code": "quality",
        "name": ("مراقبة الجودة", "Quality Control"),
        "desc": ("قرارات العينات، تقارير عدم المطابقة، والباتشات الموقوفة", "Sample decisions, non-conformance reports and batches on hold"),
        "icon": "shield",
        "build": _quality,
    },
    {
        "code": "production",
        "name": ("الإنتاج", "Production"),
        "desc": ("اللوطات في كل مرحلة لحد التعبئة وباتش الجودة", "Lots at every stage through packing and the quality batch"),
        "icon": "factory",
        "build": _production,
    },
    {
        "code": "loading",
        "name": ("التحميل والمبيعات", "Loading and sales"),
        "desc": ("التحضير، التحميل، فرق الوزن، والمستندات", "Preparation, loading, weight difference and documents"),
        "icon": "cart",
        "build": _loading,
    },
]

_BY_CODE = {d["code"]: d for d in DEPARTMENTS}


def _label(value):
    """اسم الإدارة أو وصفها باللغة الحالية."""
    if isinstance(value, tuple):
        return value[0] if get_language() == "ar" else value[1]
    return value


@staff_member_required
def department_hub(request):
    """كل الإدارات في شاشة واحدة: اللي مستني دورها عند كل إدارة."""
    cards = []
    for dept in DEPARTMENTS:
        data = dept["build"](timezone.now() - timezone.timedelta(days=30))
        waiting = sum(q["count"] for q in data["queues"])
        cards.append({
            "code": dept["code"],
            "name": _label(dept["name"]),
            "desc": _label(dept["desc"]),
            "icon": dept["icon"],
            "waiting": waiting,
            "kpis": data["kpis"][:3],
            "url": reverse("analytics:department", args=[dept["code"]]),
        })

    context = {
        **admin.site.each_context(request),
        "title": _t("لوحات الإدارات", "Department dashboards"),
        "cards": cards,
    }
    return render(request, "analytics/department_hub.html", context)


@staff_member_required
def department_dashboard(request, code):
    dept = _BY_CODE.get(code)
    if dept is None:
        from django.http import Http404

        raise Http404("department")
    since = timezone.now() - timezone.timedelta(days=30)
    data = dept["build"](since)
    context = {
        **admin.site.each_context(request),
        "title": _label(dept["name"]),
        "dept": {"code": dept["code"], "name": _label(dept["name"]), "desc": _label(dept["desc"]), "icon": dept["icon"]},
        "kpis": data["kpis"],
        "queues": data["queues"],
        "others": [
            {"code": d["code"], "name": _label(d["name"]), "icon": d["icon"]}
            for d in DEPARTMENTS if d["code"] != code
        ],
    }
    return render(request, "analytics/department.html", context)


@staff_member_required
def cross_plant(request):
    """مقارنة المصانع على نفس الأرقام: الوارد، الإنتاج، الجودة، والشحن."""
    since = timezone.now() - timezone.timedelta(days=30)
    plants = list(Plant.objects.all().order_by("plant_name"))

    rows = []
    for plant in plants:
        lots = ProductionBatch.objects.filter(plant=plant, received_at__gte=since)
        packed = PackingRecord.objects.filter(batch__plant=plant, packed_at__gte=since)
        samples = Sample.objects.filter(plant=plant, created_at__gte=since)
        decisions = QualityDecision.objects.filter(sample__plant=plant, sample__created_at__gte=since)
        conform = decisions.filter(final_decision=QualityDecision.DECISION_CONFORM).count()
        shipments = Shipment.objects.filter(plant=plant, created_at__gte=since)
        locked = shipments.filter(status=Shipment.STATUS_LOCKED)
        rows.append({
            "plant": plant.plant_name,
            "lots": lots.count(),
            "tons_received": lots.aggregate(t=Sum("quantity_tons"))["t"] or Decimal("0"),
            "packed_tons": packed.aggregate(t=Sum("weight_tons"))["t"] or Decimal("0"),
            "bags": packed.aggregate(t=Sum("bags"))["t"] or 0,
            "samples": samples.count(),
            "decided": decisions.count(),
            "conform": conform,
            "conform_pct": (conform * 100 / decisions.count()) if decisions.count() else None,
            "rejected": decisions.filter(final_decision=QualityDecision.DECISION_REJECT).count(),
            "shipments": shipments.count(),
            "shipped_tons": locked.aggregate(t=Sum("actual_tons"))["t"] or Decimal("0"),
            "breaches": sum(
                1 for s in shipments if s.actual_tons is not None and not s.within_tolerance
            ),
        })

    max_shipped = max([r["shipped_tons"] for r in rows] or [Decimal("0")]) or Decimal("0")
    for r in rows:
        r["share"] = float(r["shipped_tons"]) * 100 / float(max_shipped) if max_shipped else 0.0

    totals = {
        "lots": sum(r["lots"] for r in rows),
        "tons_received": sum((r["tons_received"] for r in rows), Decimal("0")),
        "packed_tons": sum((r["packed_tons"] for r in rows), Decimal("0")),
        "bags": sum(r["bags"] for r in rows),
        "samples": sum(r["samples"] for r in rows),
        "decided": sum(r["decided"] for r in rows),
        "conform": sum(r["conform"] for r in rows),
        "rejected": sum(r["rejected"] for r in rows),
        "shipments": sum(r["shipments"] for r in rows),
        "shipped_tons": sum((r["shipped_tons"] for r in rows), Decimal("0")),
        "breaches": sum(r["breaches"] for r in rows),
    }
    totals["conform_pct"] = (totals["conform"] * 100 / totals["decided"]) if totals["decided"] else None

    context = {
        **admin.site.each_context(request),
        "title": _t("مقارنة المصانع", "Plant comparison"),
        "rows": rows,
        "totals": totals,
        "days": 30,
    }
    return render(request, "analytics/cross_plant.html", context)
