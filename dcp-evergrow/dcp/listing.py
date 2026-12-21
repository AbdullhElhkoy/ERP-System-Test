"""البيانات المسجلة — قايمة مسطحة بنفس شكل شيت المستخدم.

صف لكل بجزة، وقبل كل مجموعة بجزات صف العينة الممثلة اللي شايل رقم البالتة
وأرقام البجزات (زي 12C 1+2+3+4+5). الشاشة للعرض بس — مفيش أي تعديل من هنا.
"""

from collections import OrderedDict

from dcp.models import CLASS_LABELS, Bag, DcpReport, PROPERTY_LABELS


HEADERS = [
    "PRO DATE",
    "Product",
    "PRO",
    "Shift",
    "PACKING",
    "PALLET NUMBER",
    "M.C%",
    "P2O5%",
    "F ppm",
    "Cl %",
    "Ca %",
    "B.D",
    "التصنيف",
    "السبب الفيزيائي",
    "R-C",
    "W-C",
    "NOTE",
]

PRODUCT = "DCP"
PACKING = "BAGS"


def _date_text(value):
    return value.strftime("%d/%m/%Y") if value else ""


def _num(value, digits=2):
    if value is None:
        return ""
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _shift_label(report):
    return str(report.shift_label or "")


def filters_from(request):
    q = request.GET
    return {
        "date_from": q.get("date_from") or "",
        "date_to": q.get("date_to") or "",
        "cycle": q.get("cycle") or "",
        "shift_no": q.get("shift_no") or "",
        "silo": q.get("silo") or "",
    }


def build(filters):
    """يرجّع صفوف الشيت بالترتيب: صف العينة، وبعده بجزاتها."""
    qs = Bag.objects.select_related(
        "report", "group", "cycle", "rc_reason", "wc_reason", "physical_cause"
    )
    if filters.get("date_from"):
        qs = qs.filter(report__date__gte=filters["date_from"])
    if filters.get("date_to"):
        qs = qs.filter(report__date__lte=filters["date_to"])
    if filters.get("cycle"):
        qs = qs.filter(cycle__number=filters["cycle"])
    if filters.get("shift_no"):
        qs = qs.filter(report__shift_no=filters["shift_no"])
    if filters.get("silo"):
        qs = qs.filter(silo=filters["silo"])

    qs = qs.order_by("report__date", "report__shift_no", "cycle__number", "number")

    # تجميع: وردية ← عينة ← بجزات
    grouped = OrderedDict()
    orphans = []
    for bag in qs:
        key = (bag.report_id, bag.group_id)
        if bag.group_id is None:
            orphans.append(bag)
            continue
        grouped.setdefault(key, []).append(bag)

    rows = []
    for (report_id, _group_id), bags in grouped.items():
        first = bags[0]
        report = first.report
        group = first.group
        numbers = [str(b.number) for b in bags]

        # صف العينة الممثلة: رقم البالتة وأرقام البجزات
        rows.append({
            "kind": "sample",
            "cells": [
                _date_text(report.date),
                PRODUCT,
                report.shift_group,
                _shift_label(report),
                PACKING,
                f"{group.code} {'+'.join(numbers)}".strip(),
                _num(group.mc),
                _num(group.p2o5),
                _num(group.f_ppm, 0),
                _num(group.cl),
                _num(group.ca),
                _num(group.bd, 3),
                CLASS_LABELS.get(group.classification, ""),
                "",
                group.rc_codes or (group.rc_reason.code if group.rc_reason_id else ""),
                group.wc_codes or (group.wc_reason.code if group.wc_reason_id else ""),
                group.note or "",
            ],
            "silo": first.silo,
            "report": report,
            "group": group,
            "bags": bags,
        })

        for bag in bags:
            rows.append({
                "kind": "bag",
                "cells": [
                    _date_text(report.date),
                    PRODUCT,
                    report.shift_group,
                    _shift_label(report),
                    PACKING,
                    str(bag.number),
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    CLASS_LABELS.get(bag.classification, ""),
                    bag.physical_cause.code if bag.physical_cause_id else "",
                    bag.rc_codes or (bag.rc_reason.code if bag.rc_reason_id else ""),
                    bag.wc_codes or (bag.wc_reason.code if bag.wc_reason_id else ""),
                    "",
                ],
                "silo": bag.silo,
                "report": report,
                "group": group,
                "bag": bag,
            })

    for bag in orphans:
        report = bag.report
        rows.append({
            "kind": "bag",
            "cells": [
                _date_text(report.date),
                PRODUCT,
                report.shift_group,
                _shift_label(report),
                PACKING,
                str(bag.number),
                "",
                "",
                "",
                "",
                "",
                "",
                CLASS_LABELS.get(bag.classification, ""),
                bag.physical_cause.code if bag.physical_cause_id else "",
                bag.rc_codes or (bag.rc_reason.code if bag.rc_reason_id else ""),
                bag.wc_codes or (bag.wc_reason.code if bag.wc_reason_id else ""),
                "من غير عينة",
            ],
            "silo": bag.silo,
            "report": report,
            "group": None,
            "bag": bag,
        })

    bags_count = sum(1 for r in rows if r["kind"] == "bag")
    samples_count = sum(1 for r in rows if r["kind"] == "sample")
    return {
        "headers": HEADERS,
        "rows": rows,
        "bags_count": bags_count,
        "samples_count": samples_count,
        "reports_count": len({r["report"].id for r in rows}),
    }


def filter_choices():
    from dcp.models import Cycle, SILO_CHOICES, SHIFT_CHOICES
    return {
        "cycles": Cycle.objects.order_by("number"),
        "silos": SILO_CHOICES,
        "shifts": SHIFT_CHOICES,
    }
