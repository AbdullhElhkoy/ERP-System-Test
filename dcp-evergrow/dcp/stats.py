"""حساب الإحصاء.

كل الأرقام هنا محسوبة من البيانات. حدود التحكم بتتحسب من البيانات، وحدود
المواصفة بتيجي من الشاشة اللي رئيس القسم بيدخلها، ومفيش خلط بينهم.

قاعدة كفاية العينات (اتفقت معاه):
  أقل من 5        → بيانات غير كافية، مفيش أي حساب
  5 إلى 15        → متوسط وانحراف ومدى وعدد بس
  16 إلى 20       → كل الإحصاء الوصفي، من غير Cp/Cpk
  21 وطالع        → Cp/Cpk و Pp/Ppk، وعلى مستوى اليوم كله بس
"""

import math
from decimal import Decimal


D2_N2 = 1.128  # ثابت المتوسط المتحرك لمدى 2
D4_N2 = 3.267  # حد المدى العلوي لمدى 2


def _floats(values):
    out = []
    for value in values:
        if value is None:
            continue
        try:
            out.append(float(value))
        except (TypeError, ValueError):
            continue
    return out


def describe(values):
    """المتوسط والانحراف وأقل وأعلى قيمة والمدى وعدد العينات."""
    data = _floats(values)
    n = len(data)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "min": None, "max": None, "range": None}
    mean = sum(data) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in data) / (n - 1)
        sd = math.sqrt(var)
    else:
        sd = None
    return {
        "n": n,
        "mean": mean,
        "sd": sd,
        "min": min(data),
        "max": max(data),
        "range": max(data) - min(data),
    }


def sufficiency(n):
    """حد العينات: إيه اللي يتعرض وإيه اللي يتخبى."""
    if n < 5:
        return {
            "level": "insufficient",
            "label": "بيانات غير كافية",
            "hint": f"{n} عينة بس. أقل من 5 مفيش حساب، عشان الرقم ما يبقاش misleading.",
            "show_stats": False,
            "show_capability": False,
        }
    if n <= 15:
        return {
            "level": "basic",
            "label": "إحصاء وصفي بس",
            "hint": f"{n} عينة. المتوسط والانحراف والمدى، من غير Cp/Cpk.",
            "show_stats": True,
            "show_capability": False,
        }
    if n <= 20:
        return {
            "level": "full",
            "label": "إحصاء كامل من غير قدرة",
            "hint": f"{n} عينة. Cp/Cpk بيبدأ من 21 عينة.",
            "show_stats": True,
            "show_capability": False,
        }
    return {
        "level": "capability",
        "label": "قدرة العملية",
        "hint": f"{n} عينة. Cp/Cpk و Pp/Ppk متاحين.",
        "show_stats": True,
        "show_capability": True,
    }


def moving_ranges(data):
    return [abs(data[i] - data[i - 1]) for i in range(1, len(data))]


def imr(values):
    """I-MR: خريطة الأفراد وخريطة المدى المتحرك، بتلات قواعد تنبيه."""
    data = _floats(values)
    n = len(data)
    result = {
        "values": data,
        "n": n,
        "center": None,
        "ucl": None,
        "lcl": None,
        "mr": [],
        "mr_center": None,
        "mr_ucl": None,
        "signals": [],
    }
    if n < 2:
        return result

    center = sum(data) / n
    mr = moving_ranges(data)
    mrbar = sum(mr) / len(mr)
    sigma = mrbar / D2_N2 if mrbar else 0.0

    result.update({
        "center": center,
        "ucl": center + 3 * sigma,
        "lcl": center - 3 * sigma,
        "mr": mr,
        "mr_center": mrbar,
        "mr_ucl": D4_N2 * mrbar,
        "sigma_within": sigma,
    })

    signals = []
    # القاعدة 1: نقطة بره حد التحكم
    for i, value in enumerate(data):
        if sigma and (value > result["ucl"] or value < result["lcl"]):
            where = "فوق" if value > result["ucl"] else "تحت"
            signals.append({
                "index": i,
                "rule": "بره حد التحكم",
                "text": f"النقطة {i + 1} ({value:g}) {where} حد التحكم",
            })

    # القاعدة 2: سبع نقط متتالية صاعدة أو نازلة
    run = 1
    direction = 0
    for i in range(1, n):
        step = data[i] - data[i - 1]
        new_dir = 1 if step > 0 else (-1 if step < 0 else 0)
        if new_dir and new_dir == direction:
            run += 1
        elif new_dir:
            direction = new_dir
            run = 2 if direction else 1
        else:
            direction = 0
            run = 1
        if run >= 7:
            word = "صاعدة" if direction > 0 else "نازلة"
            signals.append({
                "index": i,
                "rule": "اتجاه",
                "text": f"سبع نقط متتالية {word} لحد النقطة {i + 1}",
            })
            run = 1  # ما يتكررش على كل نقطة بعد كده

    # القاعدة 3: اتنين من تلاتة بره ٢ سيجما
    if sigma:
        for i in range(2, n):
            window = data[i - 2:i + 1]
            above = sum(1 for v in window if v > center + 2 * sigma)
            below = sum(1 for v in window if v < center - 2 * sigma)
            if above >= 2:
                signals.append({
                    "index": i,
                    "rule": "٢ من ٣",
                    "text": f"اتنين من تلاتة فوق ٢ سيجما عند النقطة {i + 1}",
                })
            if below >= 2:
                signals.append({
                    "index": i,
                    "rule": "٢ من ٣",
                    "text": f"اتنين من تلاتة تحت ٢ سيجما عند النقطة {i + 1}",
                })

    result["signals"] = signals
    result["alert_points"] = sorted({s["index"] for s in signals})
    return result


def capability(values, lsl=None, usl=None):
    """Cp/Cpk بسيجما اللي جوه (من المدى المتحرك)، و Pp/Ppk بسيجما الكلية."""
    data = _floats(values)
    n = len(data)
    if n < 2:
        return None

    mean = sum(data) / n
    var = sum((x - mean) ** 2 for x in data) / (n - 1)
    sigma_overall = math.sqrt(var)
    mr = moving_ranges(data)
    mrbar = sum(mr) / len(mr) if mr else 0.0
    sigma_within = mrbar / D2_N2 if mrbar else 0.0

    lsl = float(lsl) if lsl is not None else None
    usl = float(usl) if usl is not None else None

    def _cap(sigma):
        if not sigma or (lsl is None and usl is None):
            return None, None
        cp = None
        if lsl is not None and usl is not None:
            cp = (usl - lsl) / (6 * sigma)
        upper = (usl - mean) / (3 * sigma) if usl is not None else None
        lower = (mean - lsl) / (3 * sigma) if lsl is not None else None
        candidates = [c for c in (upper, lower) if c is not None]
        cpk = min(candidates) if candidates else None
        return cp, cpk

    cp, cpk = _cap(sigma_within)
    pp, ppk = _cap(sigma_overall)

    return {
        "n": n,
        "mean": mean,
        "sigma_within": sigma_within,
        "sigma_overall": sigma_overall,
        "lsl": lsl,
        "usl": usl,
        "cp": cp,
        "cpk": cpk,
        "pp": pp,
        "ppk": ppk,
        "within_spec": _within_spec(data, lsl, usl),
    }


def _within_spec(data, lsl, usl):
    if not data:
        return None
    good = 0
    for value in data:
        if lsl is not None and value < lsl:
            continue
        if usl is not None and value > usl:
            continue
        good += 1
    return good / len(data)


def pareto(classifications):
    """باريتو التصنيفات: كل تصنيف وكام بجزة ونسبته."""
    order = ["G", "Y", "GY", "B", "W", "R"]
    counts = {code: 0 for code in order}
    for code in classifications:
        if code in counts:
            counts[code] += 1
    total = sum(counts.values())
    rows = []
    for code in order:
        rows.append({
            "code": code,
            "count": counts[code],
            "share": (counts[code] / total) if total else 0.0,
        })
    return {"rows": rows, "total": total}


def p_chart(points, center=None):
    """خريطة p لنسبة البجزات غير G.

    points: [(label, non_g, n)]
    """
    usable = [(label, bad, n) for label, bad, n in points if n]
    if not usable:
        return {"rows": [], "center": None, "signals": []}

    total_bad = sum(bad for _l, bad, _n in usable)
    total_n = sum(n for _l, _b, n in usable)
    pbar = center if center is not None else (total_bad / total_n if total_n else 0.0)

    rows = []
    signals = []
    for i, (label, bad, n) in enumerate(usable):
        p = bad / n
        sigma = math.sqrt(pbar * (1 - pbar) / n) if pbar and 0 < pbar < 1 else 0.0
        ucl = min(1.0, pbar + 3 * sigma)
        lcl = max(0.0, pbar - 3 * sigma)
        out = p > ucl or p < lcl
        rows.append({
            "label": label, "bad": bad, "n": n, "p": p,
            "ucl": ucl, "lcl": lcl, "out": out,
        })
        if out:
            signals.append({
                "label": label,
                "text": f"{label}: النسبة {p:.1%} بره حد التحكم ({lcl:.1%} — {ucl:.1%})",
            })
    return {"rows": rows, "center": pbar, "signals": signals}


def trend(values):
    """خط اتجاه بسيط (أقل مربعات) على المتسلسلة."""
    data = _floats(values)
    n = len(data)
    if n < 2:
        return {"slope": None, "intercept": None, "points": []}
    xs = list(range(n))
    mx = sum(xs) / n
    my = sum(data) / n
    denom = sum((x - mx) ** 2 for x in xs)
    slope = sum((xs[i] - mx) * (data[i] - my) for i in range(n)) / denom if denom else 0.0
    intercept = my - slope * mx
    return {
        "slope": slope,
        "intercept": intercept,
        "points": [intercept + slope * x for x in xs],
    }


def fmt(value, digits=2):
    if value is None:
        return "—"
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return str(value)


def pct(value, digits=1):
    if value is None:
        return "—"
    return f"{value * 100:.{digits}f}%"
