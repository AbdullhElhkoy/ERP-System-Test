"""شاشة إنتاج البجزات — شبكة زي الإكسل.

كل صف = عينة ممثلة واحدة: أرقام بجزاتها وتحاليلها. الحفظ كله مرة واحدة،
ولو صف فيه حاجة ناقصة مفيش حاجة بتتحفظ، والرسالة بتقول الصف واللي ناقص فيه.

الترقيم متسلسل على المصنع كله جوه الدورة، والتعارض بيتفحص على الدورة والرقم.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from dcp.classification import compose_codes, evaluate
from dcp.models import (
    PROPERTY_CODES,
    PROPERTY_LABELS,
    SILO_CHOICES,
    Bag,
    Cycle,
    DcpReport,
    SampleGroup,
)

MAX_ROWS = 10
# عدد العينات اللي الشاشة بتفتح بيها، والبجزات في العينة الواحدة
SAMPLES_DEFAULT = 5
SAMPLES_CHOICES = (4, 5, 6)
BAGS_PER_SAMPLE = 5
MAX_BAGS_PER_ROW = 12
SILO_CODES = [code for code, _label in SILO_CHOICES]

# الخواص المطلوبة في كل صف (B.D اختياري زي الشاشة القديمة).
REQUIRED_CHEMISTRY = [code for code in PROPERTY_CODES if code != "BD"]

CHEMISTRY_FIELDS = {
    "MC": "mc",
    "P2O5": "p2o5",
    "F": "f_ppm",
    "CL": "cl",
    "BD": "bd",
    "CA": "ca",
}


def _dec(value):
    value = (value or "").strip().replace(",", ".")
    if not value:
        return None
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError):
        return None


def _int(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _blank_row():
    return {
        "first": "",
        "last": "",
        "count": "",
        "silo": "",
        "MC": "",
        "P2O5": "",
        "F": "",
        "CL": "",
        "BD": "",
        "CA": "",
        "height": "",
        "rc": "",
        "wc": "",
        "note": "",
    }


def read_rows(post):
    """يقرا الصفوف من الطلب. الصفوف الفاضية بتتخطى."""
    rows = []
    for index in range(1, MAX_ROWS + 1):
        prefix = f"row{index}_"
        row = _blank_row()
        row["index"] = index
        for key in row:
            if key == "index":
                continue
            row[key] = (post.get(prefix + key) or "").strip()
        if any(row[key] for key in row if key not in ("index", "count")):
            rows.append(row)
    return rows


def next_number(cycle):
    if cycle is None:
        return 1
    last = Bag.objects.filter(cycle=cycle).aggregate(Max("number"))["number__max"] or 0
    return last + 1


def prefill_rows(count, start_number, bags_per_sample=BAGS_PER_SAMPLE):
    """صفوف العينات جاهزة: كل صف بجزاته وأرقامه من الترقيم المتسلسل بتاع البرنامج."""
    rows = []
    number = start_number
    for index in range(1, MAX_ROWS + 1):
        row = _blank_row()
        row["index"] = index
        if index <= count:
            row["first"] = str(number)
            row["last"] = str(number + bags_per_sample - 1)
            row["count"] = str(bags_per_sample)
            number += bags_per_sample
        rows.append(row)
    return rows


def validate_rows(rows, cycle, today):
    """يرجّع (صفوف جاهزة, مشاكل). مشاكل = [(رقم الصف, [رسائل])]."""
    problems = []
    prepared = []
    taken_numbers = {}


    existing = set()
    if cycle is not None and rows:
        wanted = set()
        for row in rows:
            first = _int(row["first"])
            last = _int(row["last"])
            count = _int(row["count"])
            if first is not None:
                end = last if last is not None else (first + count - 1 if count else first)
                wanted.update(range(first, end + 1))
        if wanted:
            existing = set(
                Bag.objects.filter(cycle=cycle, number__in=wanted).values_list("number", flat=True)
            )

    for row in rows:
        missing = []
        index = row["index"]

        first = _int(row["first"])
        last = _int(row["last"])
        count = _int(row["count"])

        if first is None or first <= 0:
            missing.append("رقم أول بجزة")
        if last is not None and first is not None and last < first:
            missing.append("رقم آخر بجزة أصغر من الأول")
        if count is not None and count <= 0:
            missing.append("عدد البجزات")

        if first is not None:
            if last is None and count:
                last = first + count - 1
            elif last is not None:
                derived = last - first + 1
                if count is not None and count != derived:
                    missing.append("عدد البجزات مش مطابق لآخر رقم")
                count = derived
            else:
                count = 1
                last = first
            if count is not None and count > MAX_BAGS_PER_ROW:
                missing.append(f"عدد البجزات أكبر من {MAX_BAGS_PER_ROW}")

        silo = row["silo"]
        if silo not in SILO_CODES:
            missing.append("السايلو")

        chemistry = {}
        for code in PROPERTY_CODES:
            raw = row[code]
            value = _dec(raw)
            if raw and value is None:
                missing.append(f"{PROPERTY_LABELS[code]} مش رقم")
            chemistry[code] = value
        for code in REQUIRED_CHEMISTRY:
            if chemistry.get(code) is None and row[code] == "":
                missing.append(PROPERTY_LABELS[code])

        height = _dec(row["height"])
        if row["height"] and height is None:
            missing.append("ارتفاع القفير مش رقم")

        classification = ""
        rc_codes = ""
        wc_codes = ""
        if all(chemistry.get(code) is not None for code in REQUIRED_CHEMISTRY):
            if chemistry.get("P2O5") is not None and chemistry["P2O5"] > Decimal("40.5") and height is None:
                missing.append("ارتفاع القفير (P2O5 أكبر من 40.5)")
            classification, _detail = evaluate(chemistry, height)
            # R-C و W-C بيتحسبوا من الكيمياء + علامات IM و OVER و COLOR.
            rc_codes, wc_codes = compose_codes(chemistry, height)

        if classification == "R" and not rc_codes:
            missing.append("سبب R-C (التصنيف R)")
        if classification == "W" and not wc_codes:
            missing.append("سبب W-C (التصنيف W)")

        numbers = []
        if first is not None and last is not None and last >= first:
            numbers = list(range(first, last + 1))
            clash = [n for n in numbers if n in existing]
            if clash:
                missing.append("أرقام مسجلة قبل كده: " + "، ".join(str(n) for n in clash))
            overlap = [n for n in numbers if n in taken_numbers]
            if overlap:
                missing.append("أرقام مكررة في صف تاني: " + "، ".join(str(n) for n in overlap))
            for n in numbers:
                taken_numbers[n] = index

        if missing:
            problems.append((index, missing))
            continue

        prepared.append({
            "index": index,
            "numbers": numbers,
            "silo": silo,
            "chemistry": chemistry,
            "height": height,
            "classification": classification,
            "rc_codes": rc_codes,
            "wc_codes": wc_codes,
            "note": row["note"],
        })

    return prepared, problems


def save_rows(report, prepared, cycle, user):
    """حفظ كل الصفوف في معاملة واحدة. بيرجّع أكواد المجموعات اللي اتسجلت."""
    saved = []
    with transaction.atomic():
        for row in prepared:
            group = SampleGroup.objects.create(
                report=report,
                cycle=cycle,
                code="",
                default_silo=row["silo"],
                mc=row["chemistry"]["MC"],
                p2o5=row["chemistry"]["P2O5"],
                f_ppm=row["chemistry"]["F"],
                cl=row["chemistry"]["CL"],
                bd=row["chemistry"]["BD"],
                ca=row["chemistry"]["CA"],
                classification=row["classification"],
                rc_codes=row["rc_codes"],
                wc_codes=row["wc_codes"],
                note=row["note"],
                created_by=user,
            )
            group.code = f"C({'+'.join(str(n) for n in row['numbers'])}){row['silo']}"
            group.save(update_fields=["code"])

            for number in row["numbers"]:
                bag = Bag(
                    report=report,
                    group=group,
                    cycle=cycle,
                    number=number,
                    silo=row["silo"],
                    height_cm=row["height"],
                    classification=row["classification"],
                    classification_override="",
                    rc_codes=row["rc_codes"],
                    wc_codes=row["wc_codes"],
                )
                bag.save()
            saved.append(group)
    return saved


MARK_FIELDS = (("im", "IM"), ("over", "OVER"), ("color", "COLOR"))


def read_marks(post, bag):
    prefix = f"bag{bag.pk}_"
    return {key: (post.get(prefix + key) or "").strip() for key, _label in MARK_FIELDS}


def save_classification(report, post):
    """الخطوة التانية: تصنيف كل بجزة وعلامات IM و OVER و COLOR.

    بيرجّع (عدد البجزات اللي اتحفظت, مشاكل).
    """
    from dcp.classification import compose_codes, final_classification

    bags = list(report.bags.select_related("group").order_by("number"))
    problems = []
    ready = []

    for bag in bags:
        marks = read_marks(post, bag)
        bad = [label for key, label in MARK_FIELDS if marks[key] not in ("", "W", "R")]
        if bad:
            problems.append(f"البجزة {bag.number}: علامة {'، '.join(bad)} لازم W أو R")
            continue

        values = bag.group.values if bag.group is not None else {}
        height = bag.height_cm
        classification = final_classification(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        rc_codes, wc_codes = compose_codes(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        if classification == "R" and not rc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف R ومفيش سبب")
            continue
        if classification == "W" and not wc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف W ومفيش سبب")
            continue
        ready.append((bag, marks, classification, rc_codes, wc_codes))

    if problems:
        return 0, problems

    with transaction.atomic():
        for bag, marks, classification, rc_codes, wc_codes in ready:
            bag.im_mark = marks["im"]
            bag.over_mark = marks["over"]
            bag.color_mark = marks["color"]
            bag.classification = classification
            bag.rc_codes = rc_codes
            bag.wc_codes = wc_codes
            bag.save(update_fields=[
                "im_mark", "over_mark", "color_mark", "classification",
                "rc_codes", "wc_codes", "updated_at",
            ])
    return len(ready), []


def problems_text(problems):
    """رسالة واحدة بتسمّي كل صف واللي ناقص فيه."""
    lines = []
    for index, missing in problems:
        lines.append(f"الصف {index}: " + "، ".join(missing))
    return " | ".join(lines)
