"""دورة الورديات الحقيقية — زي ما المستخدم بعتها، بالترتيب، 21/12/2026.

الترتيب (٢٤ وردية، كل واحدة ٨ ساعات):

    D C A D C A B D C B D C A B D A B D C A B C A B

أول وردية: D من 8 الصبح يوم 21/12/2026 بالتوقيت المحلي، واللي بعدها كل 8 ساعات.
من الترتيب ده البرنامج بيطلع مجموعة الوردية ونافذتها الزمنية من أي وقت،
ومن غير ما حد يختار الوردية أو المجموعة بإيده.
"""

from datetime import datetime, timedelta

from django.utils import timezone
from django.utils.translation import gettext


ROTATION = [
    "D", "C", "A", "D", "C", "A",
    "B", "D", "C", "B", "D", "C",
    "A", "B", "D", "A", "B", "D",
    "C", "A", "B", "C", "A", "B",
]

EPOCH_NAIVE = datetime(2026, 12, 21, 8, 0)
SHIFT_HOURS = 8

# المستخدم أكّد (21/12/2026): الدورة بتتكرر من الأول بعد آخر B، ٢٤ وردية = ٨ أيام،
# وبتلف من غير أي فاصل.
SEQUENCE_REPEATS = True

SLOT_LABELS = {1: "أولى", 2: "ثانية", 3: "ثالثة"}
SLOT_START_HOUR = {1: 8, 2: 16, 3: 0}

MANAGING_ROLES = ("admin", "manager", "department_head")
FOUR_HOUR_ROLES = ("shift_head", "chemist", "supervisor")

# الملاحظة الكيميائية بتتكتب وقت الإدخال، وبعد الحفظ مفيش حد يغيّرها غير
# رئيس القسم (تأكيد المستخدم، 21/12/2026: رئيس القسم بس، لا كيميائي ولا مدير).
CHEM_NOTE_ROLES = ("department_head",)

FOUR_HOURS = timedelta(hours=4)
HALF_HOUR = timedelta(minutes=30)


def epoch():
    return timezone.make_aware(EPOCH_NAIVE, timezone.get_current_timezone())


def shift_at(moment=None):
    """الوردية اللي الوقت ده واقع فيها: المجموعة وبدايتها ونهايتها."""
    if moment is None:
        moment = timezone.now()
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment, timezone.get_current_timezone())

    start0 = epoch()
    delta = moment - start0
    index = int(delta.total_seconds() // (SHIFT_HOURS * 3600))
    start = start0 + timedelta(hours=SHIFT_HOURS * index)
    end = start + timedelta(hours=SHIFT_HOURS)
    local_start = timezone.localtime(start)

    slot = 1
    if 16 <= local_start.hour < 24:
        slot = 2
    elif 0 <= local_start.hour < 8:
        slot = 3

    position = index % len(ROTATION)
    return {
        "index": index,
        "group": ROTATION[position],
        "position": position,
        "start": start,
        "end": end,
        "date": local_start.date(),
        "slot": slot,
        "slot_label": gettext(SLOT_LABELS.get(slot, "")),
        "beyond_sequence": index >= len(ROTATION),
        "cycle_number": index // len(ROTATION) + 1,
        # يوم الدورة (1..8) مشتق من موضع الوردية: كل 3 ورديات = يوم.
        "cycle_day": position // 3 + 1,
        "repeats_confirmed": SEQUENCE_REPEATS,
    }


def shift_bounds(on_date, slot):
    """بداية ونهاية وردية معروفة من تاريخها وخانتها."""
    hour = SLOT_START_HOUR.get(int(slot))
    if hour is None:
        return None, None
    start = timezone.make_aware(
        datetime(on_date.year, on_date.month, on_date.day, hour, 0),
        timezone.get_current_timezone(),
    )
    return start, start + timedelta(hours=SHIFT_HOURS)


def grace_for(user):
    """مدة السماح بعد نهاية الوردية: 4 ساعات لرئيس الوردية والكميائي والمشرف، ونص ساعة لغيره."""
    role = getattr(user, "role", "")
    return FOUR_HOURS if role in FOUR_HOUR_ROLES else HALF_HOUR


def deadline_for(user, report):
    """آخر وقت يقدر فيه الشخص ده يعدّل على الوردية دي."""
    start, end = shift_bounds(report.date, report.shift_no)
    if end is None:
        return None
    return end + grace_for(user)


def can_edit(user, report, moment=None):
    """هل يقدر يعدّل على الوردية دي دلوقتي؟ (بيفرجّع (مسموح، السبب))"""
    if moment is None:
        moment = timezone.now()
    if getattr(user, "can_manage", False):
        return True, ""

    deadline = deadline_for(user, report)
    if deadline is None:
        return False, "الوردية دي مش معروفة الوقت."

    if moment > deadline:
        return False, (
            "وقت التعديل على الوردية خلص. "
            f"آخر ميعاد كان {_stamp(deadline)}."
        )

    role = getattr(user, "role", "")
    if role in FOUR_HOUR_ROLES:
        return True, ""

    # أي حد تاني: ورديته هو بس، وفي نص ساعة
    if getattr(user, "shift_group", "") and user.shift_group != report.shift_group:
        return False, "الوردية دي مش ورديتك."
    return True, ""


def window_text(user, report):
    """نص قصير يوضّح حالة نافذة التعديل.

    المدير ورئيس القسم والأدمن مش مربوطين بنافذة، فالنص بيقول كده بدل ما
    يقول «اتقفلت» وهو لسه بيعدّل عادي.
    """
    if getattr(user, "can_manage", False):
        return "التعديل متاح لحسابك في أي وقت."
    deadline = deadline_for(user, report)
    if deadline is None:
        return "الوقت مش معروف."
    local = timezone.localtime(deadline)
    now = timezone.now()
    if now > deadline:
        return f"نافذة تعديل الوردية اتقفلت — آخر ميعاد للتعديل كان {_stamp(local)}."
    left = deadline - now
    hours = int(left.total_seconds() // 3600)
    minutes = int((left.total_seconds() % 3600) // 60)
    return f"نافذة تعديل الوردية مفتوحة لحد {_stamp(local)} (فاضل {hours} س {minutes} د)."


def can_edit_chemical_note(user, report=None):
    """الملاحظة الكيميائية بتتعدل بنفس نافذة تعديل الوردية.

    رئيس القسم والمدير والأدمن في أي وقت، ورئيس الوردية والكميائي والمشرف
    أربع ساعات بعد نهاية الوردية، والأخصائي نص ساعة على ورديته.
    """
    if not getattr(user, "is_authenticated", False):
        return False
    if report is None:
        return bool(getattr(user, "can_manage", False) or getattr(user, "role", "") in CHEM_NOTE_ROLES)
    allowed, _reason = can_edit(user, report)
    return allowed


def _stamp(moment):
    """وقت بساعة 12 مع AM/PM — نفس شكل سطور التعديل."""
    local = timezone.localtime(moment)
    return f"{local:%d/%m/%Y} {local.strftime('%-I:%M %p')}"
