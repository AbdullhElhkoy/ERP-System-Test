"""بيانات إنتاج تجريبية للتجربة — بتتزرع وتتمسح من مكان واحد.

كل وردية مزروعة بتتعلّم في خانة الملاحظة بالماركر بتاعها، وكل بجزة بتتعلّم
بـ is_test، فمسحها مرة واحدة بيمسح كل حاجة من غير ما يلمس أي بيانات حقيقية.

التصنيف بيتحسب بمحرك التصنيف بتاع البرنامج نفسه (classification.evaluate)،
مش مكتوب بإيد — المدى اللي بيتولد منه الكيمياء بس هو اللي بيتوجّه عشان
التصنيفات تتوزّع على G وY وG+Y وB وW وR.
"""

import random
from datetime import date
from decimal import Decimal

from django.db import transaction

from dcp import rotation
from dcp.classification import evaluate, reasons_for
from dcp.models import (Bag, Cycle, DcpReport, Delivery, DeliveryLine, Loading, LoadingLine,
                        Preparation, Reason, SackGroup, SampleGroup)


MARKER = "بيانات تجريبية — 20/12/2026"
TEST_DATE = date(2026, 12, 20)
BAGS_PER_SHIFT = 60
GROUP_SIZE = 5
CYCLE_NUMBER = 1

# توزيع التصنيفات المستهدفة على 36 عينة (12 عينة لكل وردية)
TARGET_PLAN = (
    ["G"] * 12 + ["Y"] * 5 + ["GY"] * 6 + ["B"] * 5 + ["W"] * 4 + ["R"] * 4
)


def _u(rng, low, high, digits):
    return round(rng.uniform(low, high), digits)


def _chemistry_for(target, rng):
    """كيمياء جوه المدى المسموح، متوجّهة ناحية تصنيف مستهدف."""
    values = {
        "MC": _u(rng, 1.5, 2.9, 2),
        "P2O5": _u(rng, 40.7, 42.5, 2),
        "CA": _u(rng, 26.05, 26.95, 2),
        "CL": _u(rng, 0.1, 0.9, 2),
        "F": _u(rng, 1400, 1590, 0),
        "BD": _u(rng, 0.9, 1.2, 3),
    }
    height = _u(rng, 95, 105, 0)

    if target == "G":
        pass
    elif target == "Y":
        height = _u(rng, 106, 110, 0)
    elif target == "GY":
        values["CA"] = _u(rng, 25.5, 25.95, 2)
    elif target == "B":
        values["CA"] = _u(rng, 27.05, 27.5, 2)
    elif target == "W":
        knob = rng.choice(["MC", "P2O5", "F"])
        if knob == "MC":
            values["MC"] = _u(rng, 3.05, 3.9, 2)
        elif knob == "P2O5":
            values["P2O5"] = _u(rng, 39.05, 40.45, 2)
        else:
            values["F"] = _u(rng, 1605, 1795, 0)
    elif target == "R":
        knob = rng.choice(["MC", "P2O5", "CL", "F"])
        if knob == "MC":
            values["MC"] = _u(rng, 4.05, 4.5, 2)
        elif knob == "P2O5":
            values["P2O5"] = _u(rng, 38.0, 38.95, 2)
        elif knob == "CL":
            values["CL"] = _u(rng, 1.05, 1.2, 2)
        else:
            values["F"] = _u(rng, 1805, 1900, 0)
    return values, height


def _physical_reasons():
    """أسباب الطبيعة اللي المستخدم قالها: IM / OVER / COLOR."""
    out = {}
    for code in ("IM", "OVER", "COLOR"):
        reason, _created = Reason.objects.get_or_create(
            kind=Reason.KIND_PHYS, code=code, defaults={"label": "", "is_active": True}
        )
        out[code] = reason
    return out


def existing():
    return DcpReport.objects.filter(note__startswith=MARKER)


def summary():
    reports = existing()
    bags = Bag.objects.filter(report__in=reports)
    by_class = {}
    for bag in bags:
        by_class[bag.classification or "—"] = by_class.get(bag.classification or "—", 0) + 1
    return {
        "seeded": reports.exists(),
        "reports": reports.count(),
        "groups": SampleGroup.objects.filter(report__in=reports).count(),
        "bags": bags.count(),
        "tons": round(sum(float(b.weight_kg or 0) for b in bags) / 1000.0, 2),
        "by_class": by_class,
        "silos": sorted({b.silo for b in bags}),
        "shift_groups": sorted({r.shift_group for r in reports}),
    }


@transaction.atomic
def seed(user=None):
    """يزرع 3 ورديات يوم 20/12/2026، 60 بجزة لكل وردية، عينة ممثلة لكل 5 بجزات."""
    if existing().exists():
        return {"seeded": False, "message": "بيانات الاختبار موجودة بالفعل — امسحها الأول."}

    rng = random.Random(20261220)
    physical = _physical_reasons()
    physical_codes = ["COLOR", "IM", "OVER"]

    cycle = Cycle.get_or_create_number(CYCLE_NUMBER)
    start_number = (Bag.objects.filter(cycle=cycle).order_by("-number")
                    .values_list("number", flat=True).first() or 0) + 1

    number = start_number
    targets = list(TARGET_PLAN)
    rng.shuffle(targets)
    target_index = 0
    mismatches = []

    for slot in (1, 2, 3):
        shift_start, _end = rotation.shift_bounds(TEST_DATE, slot)
        group_letter = rotation.shift_at(shift_start)["group"] if shift_start else "A"
        report = DcpReport.objects.create(
            date=TEST_DATE,
            shift_no=slot,
            shift_group=group_letter,
            note=MARKER,
            created_by=user,
        )

        bags_in_shift = 0
        while bags_in_shift < BAGS_PER_SHIFT:
            target = targets[target_index % len(targets)]
            target_index += 1
            values, height = _chemistry_for(target, rng)
            silo = rng.choice(["A", "B", "C", "S"])

            computed, _detail = evaluate(values, height)
            if computed != target:
                mismatches.append((target, computed, values, height))

            group = SampleGroup.objects.create(
                report=report,
                cycle=cycle,
                code="",
                default_silo=silo,
                mc=Decimal(str(values["MC"])),
                p2o5=Decimal(str(values["P2O5"])),
                f_ppm=Decimal(str(values["F"])),
                cl=Decimal(str(values["CL"])),
                bd=Decimal(str(values["BD"])),
                ca=Decimal(str(values["CA"])),
                classification=computed,
                rc_codes=reasons_for(
                    {"MC": values["MC"], "P2O5": values["P2O5"], "F": values["F"],
                     "CL": values["CL"], "BD": values["BD"], "CA": values["CA"]},
                    None,
                )[0],
                wc_codes=reasons_for(
                    {"MC": values["MC"], "P2O5": values["P2O5"], "F": values["F"],
                     "CL": values["CL"], "BD": values["BD"], "CA": values["CA"]},
                    None,
                )[1],
                created_by=user,
            )
            group.code = f"{group_letter}({number}){silo}"
            group.save(update_fields=["code"])

            count = min(GROUP_SIZE, BAGS_PER_SHIFT - bags_in_shift)
            for k in range(count):
                bag_height = height
                if target in ("G", "Y"):
                    # الارتفاع بيفرق بين G وY: كل بجزة بارتفاعها
                    bag_height = _u(rng, 96, 104, 0) if target == "G" else _u(rng, 107, 110, 0)
                bag_class, _ = evaluate(values, bag_height)
                physical_reason = None
                if bag_class in ("W", "R"):
                    physical_reason = physical[physical_codes[(number + k) % len(physical_codes)]]
                Bag.objects.create(
                    report=report,
                    group=group,
                    cycle=cycle,
                    number=number,
                    silo=rng.choice(["A", "B", "C", "S"]),
                    weight_kg=Decimal("1000"),
                    height_cm=Decimal(str(bag_height)),
                    classification=bag_class,
                    rc_codes=reasons_for(
                        {"MC": values["MC"], "P2O5": values["P2O5"], "F": values["F"],
                         "CL": values["CL"], "BD": values["BD"], "CA": values["CA"]},
                        bag_height,
                    )[0],
                    wc_codes=reasons_for(
                        {"MC": values["MC"], "P2O5": values["P2O5"], "F": values["F"],
                         "CL": values["CL"], "BD": values["BD"], "CA": values["CA"]},
                        bag_height,
                    )[1],
                    physical_cause=physical_reason,
                    is_test=True,
                )
                number += 1
                bags_in_shift += 1

    result = summary()
    result["seeded"] = True
    result["mismatches"] = len(mismatches)
    return result


@transaction.atomic
def clear():
    """يمسح كل بيانات الاختبار مرة واحدة، ومايلمسش أي بيانات حقيقية."""
    reports = existing()
    bags = Bag.objects.filter(report__in=reports)
    removed = {
        "reports": reports.count(),
        "groups": SampleGroup.objects.filter(report__in=reports).count(),
        "bags": bags.count(),
    }
    # الحركات المرتبطة ببجزات الاختبار الأول — البجزة محمية من الحذف
    DeliveryLine.objects.filter(bag__in=bags).delete()
    DeliveryLine.objects.filter(sack_group__source_bag__in=bags).delete()
    Delivery.objects.filter(lines__isnull=True).delete()
    LoadingLine.objects.filter(bag__in=bags).delete()
    Loading.objects.filter(lines__isnull=True).delete()
    Preparation.objects.filter(bag__in=bags).delete()
    SackGroup.objects.filter(source_bag__in=bags).delete()
    reports.delete()
    for cycle in Cycle.objects.all():
        if not cycle.bags.exists() and not cycle.groups.exists():
            cycle.delete()
    removed["cleared"] = True
    return removed
