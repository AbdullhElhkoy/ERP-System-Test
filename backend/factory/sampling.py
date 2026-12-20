"""قواعد سحب العينات: كم وحدة تُسحب منها العينة الواحدة، لكل مصنع ونوع تعبئة.

العينة مش من وحدة واحدة: ممكن من أربع أو خمس أو أي عدد. العدد ده إعداد المصنع،
ونوع التعبئة بيغيّره (25، 50، 1000، 1200...). العينات المطلوبة للوط =
مجموع (عدد وحدات كل نوع تعبئة ÷ وحدات العينة الواحدة) لكل نوع موجود في اللوط.
"""

import math

from .models import PackingRecord, SamplingRule


def units_by_packing(batch):
    """عدد الوحدات (العبوات) لكل نوع تعبئة في اللوط."""
    totals = {}
    for record in PackingRecord.objects.filter(batch=batch).select_related("packing_type"):
        if record.packing_type_id is None:
            continue
        totals[record.packing_type_id] = totals.get(record.packing_type_id, 0) + (record.bags or 0)
    return totals


def rule_for(plant, packing_type_id):
    rule = SamplingRule.objects.filter(plant=plant, packing_type_id=packing_type_id).first()
    return rule.units_per_sample if rule is not None else 1


def required_samples(batch):
    """(الإجمالي، تفصيل لكل نوع تعبئة) — مع مراعاة التجاوز المسجّل على اللوط."""
    units = units_by_packing(batch)
    breakdown = []
    total = 0
    for packing_type_id, bags in units.items():
        per_sample = rule_for(batch.plant, packing_type_id) or 1
        count = math.ceil(bags / per_sample) if bags else 1
        total += count
        breakdown.append({
            "packing_type_id": packing_type_id,
            "packing_type": _packing_name(packing_type_id),
            "units": bags,
            "per_sample": per_sample,
            "samples": count,
        })
    if batch.required_samples_override is not None:
        return batch.required_samples_override, breakdown
    if not breakdown:
        # لوط من غير أي تعبئة مسجّلة: عينة واحدة على الأقل، مش صفر
        return 1, breakdown
    return total, breakdown


def _packing_name(packing_type_id):
    from .models import PackingType

    row = PackingType.objects.filter(pk=packing_type_id).first()
    return row.name if row else ""
