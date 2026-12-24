"""محرك التصنيف.

كل خاصية بتحكم لوحدها، وبعدها الترتيب بيحكم:
R، وبعده W، وبعده G+Y أو B، وبعده G أو Y.

قاعدة التركيب الوحيدة: لو Ca طلّع B و F طلّع W في نفس البجزة، النتيجة R.

الطبيعة (IM / OVER / COLOR) بيختارها الشخص، مش محسوبة: الكيمياء ممكن تبقى
مطابقة والبجزة تطلع W أو R، والسبب الفيزيائي بيتسجل زي الكيميائي.
"""

from decimal import Decimal


LEVEL_R = "R"
LEVEL_W = "W"
LEVEL_B = "B"
LEVEL_GY = "GY"
LEVEL_G = "G"
LEVEL_Y = "Y"
LEVEL_NONE = ""


def _num(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def rule_mc(mc):
    if mc is None:
        return LEVEL_NONE, "من غير قيمة"
    if mc > 4:
        return LEVEL_R, f"M.C {mc} أكبر من 4"
    if mc > 3:
        return LEVEL_W, f"M.C {mc} بين 3 و4"
    return LEVEL_NONE, f"M.C {mc} لحد 3 — طبيعي"


def rule_p2o5(p2o5, height_cm):
    if p2o5 is None:
        return LEVEL_NONE, "من غير قيمة"
    if p2o5 < 39:
        return LEVEL_R, f"P2O5 {p2o5} أقل من 39"
    if p2o5 <= Decimal("40.5"):
        return LEVEL_W, f"P2O5 {p2o5} بين 39 و40.5"
    if height_cm is None:
        return LEVEL_G, f"P2O5 {p2o5} أكبر من 40.5 والارتفاع مش مسجّل — G"
    if height_cm > 105:
        return LEVEL_Y, f"P2O5 {p2o5} أكبر من 40.5 والارتفاع {height_cm} سم أكبر من 105 — Y"
    return LEVEL_G, f"P2O5 {p2o5} أكبر من 40.5 والارتفاع {height_cm} سم لحد 105 — G"


def rule_ca(ca):
    if ca is None:
        return LEVEL_NONE, "من غير قيمة"
    if ca > 27:
        return LEVEL_B, f"Ca {ca} أكبر من 27"
    if ca < 26:
        return LEVEL_GY, f"Ca {ca} أقل من 26"
    return LEVEL_NONE, f"Ca {ca} بين 26 و27 — طبيعي"


def rule_cl(cl):
    if cl is None:
        return LEVEL_NONE, "من غير قيمة"
    if cl > 1:
        return LEVEL_R, f"Cl {cl} أكبر من 1"
    return LEVEL_NONE, f"Cl {cl} لحد 1 — طبيعي"


def rule_f(f_ppm):
    if f_ppm is None:
        return LEVEL_NONE, "من غير قيمة"
    if f_ppm > 1800:
        return LEVEL_R, f"F {f_ppm} أكبر من 1800"
    if f_ppm >= 1600:
        return LEVEL_W, f"F {f_ppm} بين 1600 و1800"
    return LEVEL_NONE, f"F {f_ppm} أقل من 1600 — طبيعي"


def rule_bd(bd):
    return LEVEL_NONE, "B.D من غير حد"


RULES = [
    ("MC", rule_mc),
    ("P2O5", rule_p2o5),
    ("CA", rule_ca),
    ("CL", rule_cl),
    ("F", rule_f),
    ("BD", rule_bd),
]


def evaluate(values, height_cm=None):
    """يرجّع (التصنيف, تفصيل كل خاصية).

    values: dict بمفاتيح MC, P2O5, F, CL, BD, CA
    """
    height = _num(height_cm)
    detail = {}
    levels = {}

    for code, rule in RULES:
        value = _num(values.get(code))
        if code == "P2O5":
            level, text = rule(value, height)
        else:
            level, text = rule(value)
        levels[code] = level
        detail[code] = {"level": level, "text": text, "value": value}

    # قاعدة التركيب: Ca طلّع B و F طلّع W في نفس البجزة ← R
    combined = False
    if levels.get("CA") == LEVEL_B and levels.get("F") == LEVEL_W:
        combined = True
        detail["combination"] = "Ca طلّع B و F طلّع W في نفس البجزة — النتيجة R"

    if combined or LEVEL_R in levels.values():
        result = LEVEL_R
    elif LEVEL_W in levels.values():
        result = LEVEL_W
    elif LEVEL_GY in levels.values():
        result = LEVEL_GY
    elif LEVEL_B in levels.values():
        result = LEVEL_B
    elif LEVEL_Y in levels.values():
        result = LEVEL_Y
    elif LEVEL_G in levels.values():
        result = LEVEL_G
    else:
        result = LEVEL_NONE

    return result, detail


# اختيار G أو Y في شاشة التصنيف بدل رقم الارتفاع: G يعني لحد 105، وY يعني فوق 105.
PICK_HEIGHT = {"G": Decimal("105"), "Y": Decimal("110")}


def height_for_pick(pick):
    return PICK_HEIGHT.get((pick or "").strip().upper())


def classify_bag(bag):
    """تصنيف البجزة من العينة الممثلة، بنفس ترتيب القفزان (أحمر ← أبيض ← كيمياء)."""
    group = bag.group
    if group is None:
        return LEVEL_NONE

    height = height_for_pick(getattr(bag, "height_pick", "")) or bag.height_cm
    return final_classification(
        group.values, height,
        bag.im_mark, bag.over_mark, bag.color_mark,
        bag.classification_override or "",
    )


# اسم الخاصية القصير اللي بيتكتب في R-C و W-C
PROPERTY_SHORT = {
    "MC": "MC",
    "P2O5": "P2O5",
    "F": "F",
    "CL": "Cl",
    "BD": "B.D",
    "CA": "Ca",
}


def reasons_for(values, height_cm=None):
    """R-C و W-C بيتحسبوا من الكيمياء: كل خاصية خرّجت البجزة أحمر أو أبيض
    بيتكتب اسمها، وأكتر من سبب بيتوصلوا بعلامة + من غير مسافة.
    """
    _result, detail = evaluate(values, height_cm)
    rc = []
    wc = []
    for code, _rule in RULES:
        level = detail.get(code, {}).get("level", "")
        if level == LEVEL_R:
            rc.append(PROPERTY_SHORT[code])
        elif level == LEVEL_W:
            wc.append(PROPERTY_SHORT[code])

    # قاعدة التركيب: Ca طلّع B و F طلّع W ← النتيجة R، والسببين الاتنين.
    if detail.get("combination"):
        if "Ca" not in rc:
            rc.append("Ca")
        if "F" not in rc:
            rc.append("F")
        wc = [code for code in wc if code != "F"]

    return "+".join(rc), "+".join(wc)


PHYSICAL_MARKS = (("im_mark", "IM"), ("over_mark", "OVER"), ("color_mark", "COLOR"))


def marks_choice(im="", over="", color=""):
    """علامات IM و OVER و COLOR: أي R بيخلي البجزة R، وإلا أي W بيخليها W."""
    marks = (im, over, color)
    if "R" in marks:
        return "R"
    if "W" in marks:
        return "W"
    return ""


def final_classification(values, height_cm=None, im="", over="", color="", override=""):
    """ترتيب القفزان: أحمر، وبعده أبيض، وبعده اللون الكيميائي.

    أي سبب للاحمر (كيمياء أو علامة R أو حكم طبيعة R) بيخلي البجزة R، ومفيش
    حاجة تلغيه. لو مفيش أحمر خالص، أي سبب للأبيض بيخليها W. غير كده اللون
    زي ما الكيمياء طلّعته.
    """
    chemical, _detail = evaluate(values, height_cm)
    override = (override or "").strip().upper()
    if chemical == LEVEL_R or "R" in (im, over, color) or override == LEVEL_R:
        return LEVEL_R
    if chemical == LEVEL_W or "W" in (im, over, color) or override == LEVEL_W:
        return LEVEL_W
    return chemical


def white_locked(values, height_cm=None, im="", over="", color="", stored="", override=""):
    """«الأبيض» في IM و OVER و COLOR مقفول طول ما البجزة حمرا لأي سبب.

    الاستثناء الوحيد: الأحمر اللي جه من اختيار R في IM/OVER/COLOR والكيمياء
    مش حمرا — ساعتها الأبيض بيفضل مفتوح.

    stored: التصنيف المحفوظ على البجزة. بيفرق لما البجزة تكون محفوظة R بسبب
    مش كيميائي ومش علامة (حكم الطبيعة أو سبب فيزيائي) — دي برضه حمرا ومقفولة.
    """
    chemical, _detail = evaluate(values, height_cm)
    if chemical == LEVEL_R or (override or "").strip().upper() == LEVEL_R:
        return True
    if "R" in (im, over, color):
        return False
    return (stored or "").strip().upper() == LEVEL_R


def compose_codes(values, height_cm=None, im="", over="", color=""):
    """R-C و W-C النهائيين: أسباب الكيمياء + علامات IM و OVER و COLOR.

    كل علامة R بتتضاف على R-C، وكل علامة W على W-C، متوصلة بـ +.
    والأسباب بتتبع التصنيف النهائي: صف R مالوش W-C، وصف W مالوش R-C.
    """
    classification = final_classification(values, height_cm, im, over, color)
    rc, wc = reasons_for(values, height_cm)
    rc_parts = [p for p in rc.split("+") if p]
    wc_parts = [p for p in wc.split("+") if p]
    for value, name in ((im, "IM"), (over, "OVER"), (color, "COLOR")):
        if value == "R":
            rc_parts.append(name)
        elif value == "W":
            wc_parts.append(name)
    if classification == LEVEL_R:
        wc_parts = []
    elif classification == LEVEL_W:
        rc_parts = []
    return "+".join(rc_parts), "+".join(wc_parts)


def reason_required(classification):
    """R محتاج سبب أحمر، وW محتاج سبب أبيض. الطبيعة سبب مقبول للاتنين."""
    if classification == "R":
        return "R"
    if classification == "W":
        return "W"
    return ""


def missing_reasons(bag, classification):
    """اللي ناقص على البجزة، بالاسم، عشان رسالة الحفظ تقوله."""
    missing = []
    if not bag.silo:
        missing.append("السايلو")
    if bag.group is None:
        missing.append("العينة الممثلة")
    need = reason_required(classification)
    if need == "R" and not bag.rc_codes and not bag.rc_reason_id and not bag.physical_cause_id:
        missing.append("R-C")
    if need == "W" and not bag.wc_codes and not bag.wc_reason_id and not bag.physical_cause_id:
        missing.append("W-C")
    # الارتفاع مش مطلوب: بيظهر كاختيار G أو Y بس لما التحليل يطلع أصفر أو أخضر،
    # والافتراضي Y، فمش بيمنع أي حفظ.
    return missing
