"""شاشة إنتاج البجزات — شبكة زي الإكسل.

كل صف = عينة ممثلة واحدة: أرقام بجزاتها وتحاليلها. الحفظ كله مرة واحدة،
ولو صف فيه حاجة ناقصة مفيش حاجة بتتحفظ، والرسالة بتقول الصف واللي ناقص فيه.

الترقيم متسلسل على المصنع كله جوه الدورة، والتعارض بيتفحص على الدورة والرقم.
"""

import re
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

MAX_ROWS = 200
# عدد العينات اللي الشاشة بتفتح بيها (المستخدم بيكتبه من 1 لـ20)، وبجزات العينة الافتراضية
SAMPLES_DEFAULT = 3
SAMPLES_MIN = 1
SAMPLES_MAX = 200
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


ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_number_text(value):
    """أرقام عربية أو فارسية، فاصلة عشرية، ومسافات — كلها تتحول لرقم عادي."""
    text = (value or "").strip().translate(ARABIC_DIGITS)
    for mark in ("\u200f", "\u200e", "\u200b", "\u00a0", "\u066c", "'"):
        text = text.replace(mark, "")
    text = text.replace("٫", ".").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    return text


def _dec(value):
    value = normalize_number_text(value)
    if not value:
        return None
    try:
        return Decimal(value)
    except (InvalidOperation, ValueError):
        return None


def _int(value):
    value = normalize_number_text(value)
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _blank_row():
    return {
        "count": "",
        "silo": "",
        "MC": "",
        "P2O5": "",
        "F": "",
        "CL": "",
        "BD": "",
        "CA": "",
        "rc": "",
        "wc": "",
        "note": "",
        "open_note": "",
    }


_ROW_KEY = re.compile(r"^row(\d+)_")


def rows_in_post(post):
    """عدد الصفوف اللي جت مع الطلب — الشاشة بتبعت صف لكل عينة اختارها بالظبط،
    مفيش صفوف زيادة تحت. سقفها MAX_ROWS برضه لو الطلب اتعدّل يدوي."""
    top = 0
    for key in post.keys():
        match = _ROW_KEY.match(key)
        if match:
            top = max(top, int(match.group(1)))
    return min(top, MAX_ROWS)


def read_rows(post):
    """يقرا الصفوف من الطلب. الصفوف الفاضية بتتخطى."""
    rows = []
    for index in range(1, rows_in_post(post) + 1):
        prefix = f"row{index}_"
        row = _blank_row()
        row["index"] = index
        for key in row:
            if key == "index":
                continue
            row[key] = (post.get(prefix + key) or "").strip()
        # عدد البجزات لوحده يعتبر بيانات: الصف بيتحفظ في الشاشة والرسالة بتقول
        # اللي ناقص فيه، بدل ما الصف كله يتشال ويرجع "مفيش صف فيه بيانات".
        if any(row[key] for key in row if key != "index"):
            rows.append(row)
    return rows


def next_number(cycle):
    """أول رقم بجزة في الدورة: بعد آخر رقم اتسجل، وإلا من عدّاد رقم C.

    العدّاد هو مصدر الترقيم: الطن المتراكم في الخطوة الحالية + 1. يعني لو
    الدورة 12C واتعدّى فيها 9850 طن، أول بجزة عليها 9851.
    """
    if cycle is None:
        return 1
    last = Bag.objects.filter(cycle=cycle).aggregate(Max("number"))["number__max"] or 0
    if last:
        return last + 1
    from dcp.models import CNumberSettings

    counter = CNumberSettings.load()
    if counter.current_number != cycle.number:
        return 1
    step = int(counter.tons_per_step or 10000)
    nxt = int(counter.tons_counted or 0) + 1
    # الخطوة خلصت: البجزة الجديدة بتبدأ من 1 على الرقم اللي بعده.
    return nxt if nxt <= step else 1


def prefill_rows(count, start_number, bags_per_sample=BAGS_PER_SAMPLE, shift_group=""):
    """صفوف العينات جاهزة: عينة ورا عينة، وكل واحدة بعدد بجزاتها.

    أرقام البجزات مش بتتكتب — البرنامج بيقطعها من الترقيم المتسلسل وقت الحفظ.
    """
    rows = []
    number = start_number
    # عدد الصفوف = عدد العينات اللي اختارها بالظبط، مفيش صفوف فاضية تحتها.
    for index in range(1, max(1, min(count, MAX_ROWS)) + 1):
        row = _blank_row()
        row["index"] = index
        row["start"] = number
        row["count"] = str(bags_per_sample)
        number += bags_per_sample
        rows.append(row)
    return rows


def row_has_details(row):
    """الصف اللي المستخدم لمسه فعلاً: فيه سايلو أو تحليل أو ملاحظة، أو عدد بجزات
    غيّره بنفسه. الصفوف اللي لسه على عدد البجزات الافتراضي (5) وكل حاجة فيها فاضية
    بتتخطى، عشان الشاشة بتحط 5 في كل صف من نفسها."""
    for key in row:
        if key in ("index", "count"):
            continue
        if row[key]:
            return True
    count = (row.get("count") or "").strip()
    return bool(count) and count != str(BAGS_PER_SAMPLE)


def validate_rows(rows, cycle, today):
    """يرجّع (صفوف جاهزة, مشاكل). مشاكل = [(رقم الصف, [رسائل])].

    أرقام البجزات مش بتتكتب: البرنامج بيقطعها من الترقيم المتسلسل بتاع الدورة،
    عينة ورا عينة، بعدد بجزات كل عينة.
    """
    problems = []
    prepared = []
    cursor = next_number(cycle)

    for row in rows:
        missing = []
        index = row["index"]

        count = _int(row["count"])
        if count is None or count <= 0:
            missing.append("عدد البجزات")
            count = 0
        elif count > MAX_BAGS_PER_ROW:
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

        classification = ""
        rc_codes = ""
        wc_codes = ""
        if all(chemistry.get(code) is not None for code in REQUIRED_CHEMISTRY):
            # الارتفاع مش بيتكتب هنا. لحد ما المستخدم يقول من فين بييجي، القاعدة
            # بتشتغل من غير ارتفاع (P2O5 أكبر من 40.5 تبقى G).
            classification, _detail = evaluate(chemistry, None)
            rc_codes, wc_codes = compose_codes(chemistry, None)

        if classification == "R" and not rc_codes:
            missing.append("سبب R-C (التصنيف R)")
        if classification == "W" and not wc_codes:
            missing.append("سبب W-C (التصنيف W)")

        numbers = list(range(cursor, cursor + count)) if count else []
        if numbers:
            clash = list(
                Bag.objects.filter(cycle=cycle, number__in=numbers).values_list("number", flat=True)
            )
            if clash:
                missing.append("أرقام مسجلة قبل كده: " + "، ".join(str(n) for n in sorted(clash)))
            cursor = numbers[-1] + 1

        if missing:
            problems.append((index, missing))
            continue

        prepared.append({
            "index": index,
            "numbers": numbers,
            "silo": silo,
            "chemistry": chemistry,
            "height": None,
            "classification": classification,
            "rc_codes": rc_codes,
            "wc_codes": wc_codes,
            "note": row["note"],
            "open_note": row["open_note"],
        })

    return prepared, problems


def save_rows(report, prepared, cycle, user):
    """حفظ كل الصفوف في معاملة واحدة. بيرجّع أكواد المجموعات اللي اتسجلت.

    الترقيم بيمشي على عدّاد رقم C: البجزة رقمها = موضعها في الخطوة الحالية.
    ولما الترقيم يعدّي آخر رقم في الخطوة (10 آلاف)، اللي بعده بيروح للرقم
    الجديد من 1 — البجزة نفسها بتتحفظ بالرقم اللي عليها وقت تسجيلها.
    """
    from dcp.models import CNumberSettings

    counter = CNumberSettings.load()
    step = int(counter.tons_per_step or 10000)
    base = cycle.number
    cycles = {base: cycle}

    def split(raw_number):
        """رقم متسلسل جوه الخطوة ← (رقم الدورة، رقم البجزة)."""
        rolls, offset = divmod(int(raw_number) - 1, step)
        return base + rolls, offset + 1

    def cycle_of(number):
        if number not in cycles:
            cycles[number] = Cycle.get_or_create_number(number)
        return cycles[number]

    saved = []
    last_raw = 0
    with transaction.atomic():
        for row in prepared:
            row_cycle = cycle_of(split(row["numbers"][0])[0]) if row["numbers"] else cycle
            group = SampleGroup.objects.create(
                report=report,
                cycle=row_cycle,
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
                open_note=row["open_note"],
                created_by=user,
            )
            # كود العينة = الدورة بس (زي 12C)، وأرقام بجزاتها بتتكتب بعدها.
            group.code = row_cycle.code
            group.save(update_fields=["code"])

            # البجزة اللي تحليلها أصفر أو أخضر بتتسجل Y افتراضياً لحد ما يتختار
            # «أعلى من 105» أو «أقل من 105» في خطوة التصنيف.
            starts_yg = row["classification"] in ("Y", "G")
            for number in row["numbers"]:
                bag_cycle_no, bag_number = split(number)
                last_raw = number
                bag = Bag(
                    report=report,
                    group=group,
                    cycle=cycle_of(bag_cycle_no),
                    number=bag_number,
                    c_number=bag_cycle_no,
                    silo=row["silo"],
                    height_cm=None,
                    height_pick="Y" if starts_yg else "",
                    classification="Y" if starts_yg else row["classification"],
                    classification_override="",
                    rc_codes=row["rc_codes"],
                    wc_codes=row["wc_codes"],
                    open_note=row["open_note"],
                )
                bag.save()
            saved.append(group)

        # العدّاد بيقف على آخر بجزة اتسجلت: رقمها وموضعها في الخطوة. فاللي
        # بعدها يبقى موضعها + 1، ولو الموضع خلص بيروح للرقم الجديد من 1.
        if last_raw:
            last_cycle_no, last_position = split(last_raw)
            counter.current_number = last_cycle_no
            counter.tons_counted = Decimal(last_position)
            counter.save(update_fields=["current_number", "tons_counted", "updated_at"])
    return saved


MARK_FIELDS = (("im", "IM"), ("over", "OVER"), ("color", "COLOR"))
# ارتفاع القفير بيتسجل على البجزة نفسها. القيمة الافتراضية عشان المستخدم مش
# مضطر يكتبها على كل بجزة، وبيقدر يغيّرها.
DEFAULT_HEIGHT = Decimal("100")


def read_marks(post, bag):
    prefix = f"bag{bag.pk}_"
    return {key: (post.get(prefix + key) or "").strip() for key, _label in MARK_FIELDS}


# حقول التحاليل: اسم الحقل على العينة، الكود، والاسم اللي بيظهر في الرسائل.
CHEM_FIELDS = (
    ("mc", "MC", "M.C", "MC"),
    ("p2o5", "P2O5", "P2O5", "P2O5"),
    ("f_ppm", "F", "F", "F"),
    ("cl", "CL", "Cl", "Cl"),
    ("bd", "BD", "B.D", "B.D"),
    ("ca", "CA", "Ca", "Ca"),
)
CHEM_REQUIRED = ("MC", "P2O5", "F", "CL", "CA")


def _value_text(value):
    if value is None:
        return "—"
    return f"{value.normalize():f}"


def chem_text(values):
    """نص مختصر لتحاليل العينة — بيتسجل في سطر التعديل."""
    parts = []
    for _field, code, label, _trail in CHEM_FIELDS:
        value = values.get(code)
        if value is None:
            parts.append(f"{label} —")
        else:
            parts.append(f"{label} {value.normalize():f}")
    return " · ".join(parts)


def apply_bag_chemistry(bag, post, user=None, shown=None):
    """تحاليل صف البجزة: بتتكتب على البجزة نفسها بس — مش على العينة.

    بنقارن اللي مبعوت من الصفحة باللي كان معروض عليها (shown). لو زي ما هو،
    يبقى مفيش تعديل على صف البجزة، والبجزة بتفضل تاخد تحاليل عينتها. ولو
    الرقم الجديد بقى زي رقم العينة، بنشيل رقم البجزة عشان تتبع العينة تاني.

    بيرجّع (dict بالحقول اللي اتغيرت, list بسطور التعديل, رسالة مشكلة أو "").
    السطور بتتسجل عند الحفظ بس، عشان لو الحفظ اتوقف مفيش سطر بيتسجل لوحده.
    """
    if shown is None:
        shown = bag.values

    group = bag.group
    changed = {}
    trail = []
    for field, code, label, trail_name in CHEM_FIELDS:
        key = f"bag{bag.pk}_{field}"
        if key not in post:
            continue
        raw = (post.get(key) or "").strip()
        before = shown.get(code)
        if raw == "":
            value = None
        else:
            value = _dec(raw)
            if value is None:
                return changed, trail, f"البجزة {bag.number}: {label} مش رقم"
        if value == before:
            continue
        if value is not None and group is not None and value == getattr(group, field):
            value = None
        trail.append((trail_name, before, value))
        setattr(bag, field, value)
        changed[field] = value
    return changed, trail, ""


def save_group_edits(report, post, allow_note=True, user=None):
    """تحاليل العينة وملاحظاتها: تحليل واحد لكل عينة، وملاحظات أخرى لكل بجزة.

    تحاليل العينة بتتكتب على العينة نفسها مرة واحدة — كل بجزاتها بتاخد نفس
    الرقم، وأي رقم قديم اتكتب على بجزة بيتوحّد مع تحليل عينتها. كل تعديل على
    التحاليل بيسيب سطر باسم اللي عدّل ووقته، زي الملاحظة الكيميائية.
    """
    from dcp.models import ChemistryEdit, NoteEdit

    trail = {field: (label, trail_name) for field, _c, label, trail_name in CHEM_FIELDS}

    problems = []
    for group in report.groups.all():
        bags = list(group.bags.all())
        numbers = [str(b.number) for b in bags]
        glabel = (group.code + " " + "+".join(numbers)).strip() if numbers else group.code

        # الأرقام اللي كانت معروضة على الشاشة قبل أي تعديل: بنعرف بيها
        # بعدين إيه اللي اتغيّر على صفوف البجزات وإيه اللي زي ما هو.
        shown = {bag.pk: bag.values for bag in bags}

        # تحليل العينة: خانة صف العينة هي الأصل الوحيد. تعديل صف بجزة
        # مبيوصلش للعينة أبدًا.
        posted = {}
        for field, _code, _label, _trail in CHEM_FIELDS:
            raw = post.get(f"group{group.pk}_{field}")
            if raw is not None:
                posted[field] = (raw or "").strip()

        if posted:
            values = {}
            missing = []
            bad = ""
            for field, code, label, _trail in CHEM_FIELDS:
                raw = posted.get(field, "")
                if raw == "":
                    if code in CHEM_REQUIRED:
                        missing.append(label)
                    values[field] = None
                    continue
                number = _dec(raw)
                if number is None:
                    bad = f"العينة {glabel}: {label} مش رقم"
                    break
                values[field] = number
            if bad:
                problems.append(bad)
            elif missing:
                problems.append(f"العينة {glabel} ناقصها: " + "، ".join(missing))
            else:
                stored = group.values
                changed = [
                    field for field, code, _label, _trail in CHEM_FIELDS
                    if stored.get(code) != values[field]
                ]
                if changed:
                    for field in changed:
                        label, trail_name = trail[field]
                        ChemistryEdit.objects.create(
                            group=group, bag=None, edited_by=user, param=trail_name,
                            old_value=_value_text(getattr(group, field)),
                            new_value=_value_text(values[field]),
                        )
                    for field in changed:
                        setattr(group, field, values[field])
                    group.save(update_fields=changed)
                    # تحليل واحد لكل عينة: تعديل الممثلة بيسري على بجزاتها كلها،
                    # فبنشيل أي رقم قديم كان مكتوب على بجزة عشان تتبع عينتها.
                    Bag.objects.filter(group=group).update(
                        **{field: None for field in changed}
                    )

        # تحاليل صفوف البجزات: كل بجزة على حدة، ومبتأثرش على العينة.
        for bag in bags:
            changed_bag, bag_trail, problem = apply_bag_chemistry(
                bag, post, user=user, shown=shown.get(bag.pk)
            )
            if problem:
                problems.append(problem)
            elif changed_bag:
                for trail_name, before, after in bag_trail:
                    ChemistryEdit.objects.create(
                        group=group, bag=bag, edited_by=user, param=trail_name,
                        old_value=_value_text(before), new_value=_value_text(after),
                    )
                bag.save(update_fields=list(changed_bag) + ["updated_at"])

        if allow_note:
            note = post.get(f"group{group.pk}_note")
            if note is None:
                for bag in bags:
                    if f"bag{bag.pk}_note" in post:
                        note = post.get(f"bag{bag.pk}_note")
                        break
            if note is not None and group.note != note.strip()[:200]:
                NoteEdit.objects.create(
                    group=group, edited_by=user,
                    old_value=group.note, new_value=note.strip()[:200],
                )
                group.note = note.strip()[:200]
                group.save(update_fields=["note"])

        # ملاحظات أخرى: بقت على البجزة نفسها.
        for bag in bags:
            raw = post.get(f"bag{bag.pk}_open_note")
            if raw is None:
                continue
            text = raw.strip()
            if bag.open_note != text:
                bag.open_note = text
                bag.save(update_fields=["open_note", "updated_at"])

    return problems


def save_classification(report, post, allow_note=True, user=None):
    """الخطوة التانية: تصنيف كل بجزة وعلامات IM و OVER و COLOR.

    بيرجّع (عدد البجزات اللي اتحفظت, مشاكل).
    """
    from dcp.classification import (
        compose_codes, evaluate, final_classification, height_for_pick, white_locked,
    )

    problems = save_group_edits(report, post, allow_note=allow_note, user=user)
    if problems:
        return 0, problems

    bags = list(report.bags.select_related("group").order_by("number"))
    ready = []

    for bag in bags:
        marks = read_marks(post, bag)
        bad = [label for key, label in MARK_FIELDS if marks[key] not in ("", "W", "R")]
        if bad:
            problems.append(f"البجزة {bag.number}: علامة {'، '.join(bad)} لازم W أو R")
            continue

        values = bag.values

        # الارتفاع بيتسجل بس لما التحليل يطلع أصفر أو أخضر. ساعتها الاختيار بين
        # G و Y، والافتراضي Y. أي لون تاني: مفيش ارتفاع خالص ومش بيمنع الحفظ.
        chemical = evaluate(values, None)[0] if values else ""
        # «الأبيض» في IM/OVER/COLOR مقفول طول ما البجزة حمرا لأي سبب، إلا لو
        # الأحمر جه من علامة R في IM/OVER/COLOR والكيمياء سليمة.
        white_marks = [label for key, label in MARK_FIELDS if marks[key] == "W"]
        if white_marks and white_locked(
            values, None, marks["im"], marks["over"], marks["color"],
            bag.classification,
        ):
            problems.append(
                f"البجزة {bag.number}: أحمر — "
                f"{'، '.join(white_marks)} مينفعش تتحط W"
            )
            continue
        pick = ""
        if chemical in ("Y", "G"):
            pick = (post.get(f"bag{bag.pk}_pick") or "Y").strip().upper()
            if pick not in ("Y", "G"):
                pick = "Y"
        height = height_for_pick(pick)

        classification = final_classification(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        # الارتفاع بيتخزن على الصفوف الصفرا والخضرا بس. لو التصنيف النهائي طلع
        # أي لون تاني، الاختيار بيتشال — المخزّن يطابق اللي على الشاشة.
        if classification not in ("Y", "G"):
            pick = ""
        rc_codes, wc_codes = compose_codes(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        if classification == "R" and not rc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف R ومفيش سبب")
            continue
        if classification == "W" and not wc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف W ومفيش سبب")
            continue
        ready.append((bag, marks, classification, rc_codes, wc_codes, pick))

    if problems:
        return 0, problems

    with transaction.atomic():
        for bag, marks, classification, rc_codes, wc_codes, pick in ready:
            bag.height_pick = pick
            bag.height_cm = None
            bag.im_mark = marks["im"]
            bag.over_mark = marks["over"]
            bag.color_mark = marks["color"]
            bag.classification = classification
            bag.rc_codes = rc_codes
            bag.wc_codes = wc_codes
            bag.save(update_fields=[
                "height_cm", "height_pick", "im_mark", "over_mark", "color_mark", "classification",
                "rc_codes", "wc_codes", "updated_at",
            ])
    return len(ready), []


def save_bags_marks(bags, post, allow_note=True, user=None):
    """علامات IM/OVER/COLOR والارتفاع والملاحظات على بجزات محددة.

    نفس منطق شاشة التصنيف، بس على الصفوف اللي اتبعتت بس — شاشة «كل البجزات»
    بتعرض بجزات كل الورديات في صفحة واحدة، فمينفعش نعيد حفظ وردية كاملة.
    """
    from dcp.classification import (
        compose_codes, evaluate, final_classification, height_for_pick, white_locked,
    )

    from dcp.models import ChemistryEdit

    problems = []
    ready = []
    chem_changed = {}
    chem_trail = {}
    for bag in bags:
        changed_bag, bag_trail, problem = apply_bag_chemistry(bag, post, user=user)
        if problem:
            problems.append(problem)
            continue
        chem_changed[bag.pk] = changed_bag
        chem_trail[bag.pk] = bag_trail
        marks = read_marks(post, bag)
        bad = [label for key, label in MARK_FIELDS if marks[key] not in ("", "W", "R")]
        if bad:
            problems.append(f"البجزة {bag.number}: علامة {'، '.join(bad)} لازم W أو R")
            continue

        values = bag.values
        chemical = evaluate(values, None)[0] if values else ""
        # نفس القاعدة على شاشة «كل البجزات»: أحمر لأي سبب = مفيش W، إلا الأحمر
        # اللي جاي من علامة R والكيمياء سليمة.
        white_marks = [label for key, label in MARK_FIELDS if marks[key] == "W"]
        if white_marks and white_locked(
            values, None, marks["im"], marks["over"], marks["color"],
            bag.classification,
        ):
            problems.append(
                f"البجزة {bag.number}: أحمر — "
                f"{'، '.join(white_marks)} مينفعش تتحط W"
            )
            continue
        pick = ""
        if chemical in ("Y", "G"):
            pick = (post.get(f"bag{bag.pk}_pick") or "Y").strip().upper()
            if pick not in ("Y", "G"):
                pick = "Y"
        height = height_for_pick(pick)
        classification = final_classification(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        if classification not in ("Y", "G"):
            pick = ""
        rc_codes, wc_codes = compose_codes(
            values, height, marks["im"], marks["over"], marks["color"]
        )
        if classification == "R" and not rc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف R ومفيش سبب")
            continue
        if classification == "W" and not wc_codes:
            problems.append(f"البجزة {bag.number}: التصنيف W ومفيش سبب")
            continue
        ready.append((bag, marks, classification, rc_codes, wc_codes, pick,
                      post.get(f"bag{bag.pk}_open_note")))

    if problems:
        return 0, problems

    with transaction.atomic():
        for bag, marks, classification, rc_codes, wc_codes, pick, note in ready:
            bag.height_pick = pick
            bag.height_cm = None
            bag.im_mark = marks["im"]
            bag.over_mark = marks["over"]
            bag.color_mark = marks["color"]
            bag.classification = classification
            bag.rc_codes = rc_codes
            bag.wc_codes = wc_codes
            fields = [
                "height_cm", "height_pick", "im_mark", "over_mark", "color_mark",
                "classification", "rc_codes", "wc_codes", "updated_at",
            ]
            # تحاليل البجزة اللي اتعدلت في صفها: على البجزة نفسها بس.
            fields.extend(chem_changed.get(bag.pk) or [])
            for trail_name, before, after in (chem_trail.get(bag.pk) or []):
                ChemistryEdit.objects.create(
                    group=bag.group, bag=bag, edited_by=user, param=trail_name,
                    old_value=_value_text(before), new_value=_value_text(after),
                )
            # «ملاحظات أخرى» على البجزة نفسها — مش الملاحظة الكيميائية، فمش مربوطة بدور.
            if note is not None:
                bag.open_note = note.strip()
                fields.append("open_note")
            bag.save(update_fields=fields)
    return len(ready), []


def reclassify_bag(bag):
    """يعيد حساب تصنيف البجزة من تحاليل عينتها الممثلة.

    الاتجاه واحد: العينة ← البجزة. تحاليل العينة بتغيّر نتيجة بجزاتها،
    وتعديل البجزة نفسها (سايلو، وزن، علامة) ما بيغيّرش حاجة على العينة.
    """
    from dcp.classification import compose_codes, final_classification, height_for_pick

    values = bag.values
    height = height_for_pick(bag.height_pick) or bag.height_cm
    # نفس أرقام الصف (تحاليل البجزة، ولو فاضية تحاليل عينتها) للتصنيف وللأسباب.
    override = (bag.classification_override or "").strip()
    if override in ("W", "R"):
        classification = override
    else:
        classification = final_classification(
            values, height, bag.im_mark, bag.over_mark, bag.color_mark
        )
    rc_codes, wc_codes = compose_codes(
        values, height, bag.im_mark, bag.over_mark, bag.color_mark
    )
    # حكم الطبيعة مش سبب كيميائي: لو التصنيف R أو W من العلامات، سطر الأسباب
    # القديم بيفضل زي ما هو بدل ما يتفضّى.
    if classification == "R" and not rc_codes:
        rc_codes = bag.rc_codes
    if classification == "W" and not wc_codes:
        wc_codes = bag.wc_codes
    changed = (bag.classification, bag.rc_codes, bag.wc_codes) != (classification, rc_codes, wc_codes)
    if changed:
        bag.classification = classification
        bag.rc_codes = rc_codes
        bag.wc_codes = wc_codes
        bag.save(update_fields=["classification", "rc_codes", "wc_codes", "updated_at"])
    return changed


def reclassify_bags(group):
    """كل بجزات العينة بعد تعديل تحاليلها. بيرجّع عدد اللي اتغيّر.

    بنقرا العينة من جديد الأول: الأرقام اللي اتكتبت للتو هي اللي بتحكم،
    مش النسخة اللي في الذاكرة قبل الحفظ.
    """
    group.refresh_from_db()
    return sum(1 for bag in group.bags.all() if reclassify_bag(bag))


def problems_text(problems):
    """رسالة واحدة بتسمّي كل صف واللي ناقص فيه."""
    lines = []
    for index, missing in problems:
        lines.append(f"الصف {index} ناقصه: " + "، ".join(missing))
    return " | ".join(lines)
