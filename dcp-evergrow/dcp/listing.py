"""البيانات المسجلة — قايمة مسطحة بنفس شكل شيت المستخدم.

صف لكل بجزة، وقبل كل مجموعة بجزات صف العينة الممثلة اللي شايل رقم البالتة
وأرقام البجزات (زي 12C 1+2+3+4+5). الشاشة للعرض بس — مفيش أي تعديل من هنا.
"""

from collections import OrderedDict
from decimal import Decimal, InvalidOperation

from dcp.models import CLASS_LABELS, Bag, DcpReport, NoteEdit, PROPERTY_LABELS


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
    "B.D",
    "Ca %",
    "التصنيف",
    "السبب الفيزيائي",
    "R-C",
    "W-C",
    "ملاحظة كيميائية",
    "ملاحظات أخرى",
    "تعديلات الملاحظة والتحاليل",
]

PRODUCT = "DCP"
PACKING = "BAGS"


def _date_text(value):
    return value.strftime("%d/%m/%Y") if value else ""


def _num(value, digits=None):
    """رقم من غير أصفار زيادة: 3.8 مش 3.8000، و1650 مش 1650.0000."""
    if value is None:
        return ""
    try:
        number = Decimal(str(value)).normalize()
    except (InvalidOperation, TypeError, ValueError):
        return str(value)
    if digits is not None:
        number = number.quantize(Decimal(1).scaleb(-int(digits)))
    if number == number.to_integral_value():
        return str(number.quantize(Decimal(1)))
    return format(number, "f")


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
        "number": (q.get("number") or "").strip(),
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
    # رقم البجزة لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
    if filters.get("number") and not filters.get("cycle"):
        qs = qs.none()
    elif filters.get("number"):
        qs = qs.filter(number=filters["number"])

    qs = qs.order_by("report__date", "report__shift_no", "cycle__number", "number")

    # آخر تعديل على الملاحظة الكيميائية لكل عينة — بيتعرض في عمود لوحده.
    grouped = OrderedDict()
    orphans = []
    for bag in qs:
        key = (bag.report_id, bag.group_id)
        if bag.group_id is None:
            orphans.append(bag)
            continue
        grouped.setdefault(key, []).append(bag)

    from dcp.models import ChemistryEdit

    group_ids = [gid for (_rid, gid) in grouped.keys() if gid]
    latest_edit = {}
    for edit in NoteEdit.objects.filter(
        group_id__in=group_ids
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_edit.setdefault(edit.group_id, edit)
    chem_lines = {}
    for edit in ChemistryEdit.objects.filter(
        group_id__in=group_ids
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_lines.setdefault(edit.group_id, []).append(edit.line)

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
                _num(group.f_ppm),
                _num(group.cl),
                _num(group.bd),
                _num(group.ca),
                CLASS_LABELS.get(group.classification, ""),
                "",
                group.rc_codes or (group.rc_reason.code if group.rc_reason_id else ""),
                group.wc_codes or (group.wc_reason.code if group.wc_reason_id else ""),
                group.note or "",
                group.open_note or "",
                " | ".join(
                    ([latest_edit[group.pk].line] if group.pk in latest_edit else [])
                    + chem_lines.get(group.pk, [])
                ),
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
                    "",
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
                "",
                "",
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
