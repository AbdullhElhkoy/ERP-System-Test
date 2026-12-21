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

from django.utils.translation import gettext as _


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
            "label": _("بيانات غير كافية"),
            "hint": _("%(n)s samples only. Under 5 there is no calculation, so the number is not misleading.") % {"n": n},
            "show_stats": False,
            "show_capability": False,
        }
    if n <= 15:
        return {
            "level": "basic",
            "label": _("إحصاء وصفي بس"),
            "hint": _("%(n)s samples. Mean, SD and range, without Cp/Cpk.") % {"n": n},
            "show_stats": True,
            "show_capability": False,
        }
    if n <= 20:
        return {
            "level": "full",
            "label": _("إحصاء كامل من غير قدرة"),
            "hint": _("%(n)s samples. Cp/Cpk starts at 21 samples.") % {"n": n},
            "show_stats": True,
            "show_capability": False,
        }
    return {
        "level": "capability",
        "label": _("قدرة العملية"),
        "hint": _("%(n)s samples. Cp/Cpk and Pp/Ppk are available.") % {"n": n},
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
                "rule": _("بره حد التحكم"),
                "text": _("Point %(i)s (%(v)s) is %(where)s the control limit") % {"i": i + 1, "v": f"{value:g}", "where": _("فوق") if value > result["ucl"] else _("تحت")},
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
                "rule": _("اتجاه"),
                "text": _("Seven consecutive points %(word)s up to point %(i)s") % {"word": _("صاعدة") if direction > 0 else _("نازلة"), "i": i + 1},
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
                    "rule": _("٢ من ٣"),
                    "text": _("Two of three above 2 sigma at point %(i)s") % {"i": i + 1},
                })
            if below >= 2:
                signals.append({
                    "index": i,
                    "rule": "٢ من ٣",
                    "text": _("Two of three below 2 sigma at point %(i)s") % {"i": i + 1},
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


# ---------------------------------------------------------------------------
# المرحلة التانية: المقارنة والارتباط
# ---------------------------------------------------------------------------

def _gammaln(x):
    """لوغاريتم جاما — تقريب Lanczos."""
    cof = [76.18009172947146, -86.50532032941677, 24.01409824083091,
           -1.231739572450155, 0.1208650973866179e-2, -0.5395239384953e-5]
    y = x
    tmp = x + 5.5
    tmp -= (x + 0.5) * math.log(tmp)
    ser = 1.000000000190015
    for c in cof:
        y += 1
        ser += c / y
    return -tmp + math.log(2.5066282746310005 * ser / x)


def _betacf(a, b, x):
    """الكسر المستمر لدالة بيتا — طريقة Lentz."""
    tiny = 1e-30
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < tiny:
        d = tiny
    d = 1.0 / d
    h = d
    for m in range(1, 200):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < tiny:
            d = tiny
        c = 1.0 + aa / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def _betai(a, b, x):
    """دالة بيتا الناقصة المنتظمة."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbeta = _gammaln(a + b) - _gammaln(a) - _gammaln(b)
    front = math.exp(lbeta + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1 - x) / b


def _gammaincc(a, x):
    """دالة جاما الناقصة العليا المنتظمة Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1:
        # سلسلة
        ap = a
        total = 1.0 / a
        delta = total
        for _ in range(200):
            ap += 1
            delta *= x / ap
            total += delta
            if abs(delta) < abs(total) * 1e-14:
                break
        return 1.0 - total * math.exp(-x + a * math.log(x) - _gammaln(a))
    # كسر مستمر
    tiny = 1e-30
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 200):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - _gammaln(a)) * h


def f_p_value(f, df1, df2):
    """احتمال F — الطرف الأعلى."""
    if f is None or f <= 0:
        return 1.0
    return _betai(df2 / 2.0, df1 / 2.0, df2 / (df2 + df1 * f))


def chi2_p_value(x, df):
    if x is None or x <= 0:
        return 1.0
    return _gammaincc(df / 2.0, x / 2.0)


def t_p_value(t, df):
    """احتمال t من الطرفين."""
    if t is None or df <= 0:
        return 1.0
    return _betai(df / 2.0, 0.5, df / (df + t * t))


def _quantile(sorted_values, q):
    """ربع بترتيب خطي — نفس طريقة numpy الافتراضية."""
    n = len(sorted_values)
    if n == 0:
        return None
    if n == 1:
        return sorted_values[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def box_stats(values):
    """صندوق وشنب: الربيعات، الوسيط، الأسوار، والقيم الشاذة."""
    data = sorted(_floats(values))
    n = len(data)
    if n == 0:
        return None
    q1 = _quantile(data, 0.25)
    med = _quantile(data, 0.5)
    q3 = _quantile(data, 0.75)
    iqr = q3 - q1
    low_fence = q1 - 1.5 * iqr
    high_fence = q3 + 1.5 * iqr
    inside = [v for v in data if low_fence <= v <= high_fence]
    return {
        "n": n,
        "min": data[0],
        "max": data[-1],
        "q1": q1,
        "median": med,
        "q3": q3,
        "iqr": iqr,
        "low_fence": low_fence,
        "high_fence": high_fence,
        "whisker_low": inside[0] if inside else data[0],
        "whisker_high": inside[-1] if inside else data[-1],
        "outliers": [v for v in data if v < low_fence or v > high_fence],
        "mean": sum(data) / n,
    }


def jarque_bera(values):
    """اختبار جارك-بيرا للتوزيع الطبيعي — على العينة نفسها."""
    data = _floats(values)
    n = len(data)
    if n < 8:
        return {"n": n, "jb": None, "p": None, "normal": None,
                "note": "أقل من 8 عينات — الاختبار مش موثوق"}
    mean = sum(data) / n
    m2 = sum((x - mean) ** 2 for x in data) / n
    if m2 == 0:
        return {"n": n, "jb": None, "p": None, "normal": None, "note": "القيم كلها زي بعضها"}
    m3 = sum((x - mean) ** 3 for x in data) / n
    m4 = sum((x - mean) ** 4 for x in data) / n
    skew = m3 / (m2 ** 1.5)
    kurt = m4 / (m2 ** 2)
    jb = n / 6.0 * (skew ** 2 + ((kurt - 3) ** 2) / 4.0)
    p = chi2_p_value(jb, 2)
    return {"n": n, "jb": jb, "p": p, "skew": skew, "kurt": kurt,
            "normal": p > 0.05, "note": ""}


def anova(groups):
    """تحليل التباين في اتجاه واحد."""
    groups = [[float(v) for v in _floats(g)] for g in groups if _floats(g)]
    k = len(groups)
    n_total = sum(len(g) for g in groups)
    if k < 2 or n_total - k < 1:
        return None
    grand = sum(sum(g) for g in groups) / n_total
    ss_between = sum(len(g) * ((sum(g) / len(g)) - grand) ** 2 for g in groups)
    ss_within = sum(sum((x - sum(g) / len(g)) ** 2 for x in g) for g in groups)
    df1, df2 = k - 1, n_total - k
    if ss_within == 0:
        return None
    ms_between = ss_between / df1
    ms_within = ss_within / df2
    f = ms_between / ms_within
    return {
        "f": f,
        "df1": df1,
        "df2": df2,
        "p": f_p_value(f, df1, df2),
        "ss_between": ss_between,
        "ss_within": ss_within,
        "eta2": ss_between / (ss_between + ss_within) if (ss_between + ss_within) else None,
    }


def _ranks(values):
    """رتب بمتوسط للقيم المتساوية."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def kruskal(groups):
    """اختبار كروسكال-واليس — بديل ANOVA لما البيانات مش طبيعية."""
    groups = [[float(v) for v in _floats(g)] for g in groups if _floats(g)]
    k = len(groups)
    n_total = sum(len(g) for g in groups)
    if k < 2 or n_total < 3:
        return None
    flat = [v for g in groups for v in g]
    ranks = _ranks(flat)
    pos = 0
    rank_sums = []
    for g in groups:
        rank_sums.append(sum(ranks[pos:pos + len(g)]))
        pos += len(g)
    h = 12.0 / (n_total * (n_total + 1)) * sum(rs ** 2 / len(g) for rs, g in zip(rank_sums, groups)) - 3 * (n_total + 1)
    # تصحيح التساوي
    counts = {}
    for v in flat:
        counts[v] = counts.get(v, 0) + 1
    ties = sum(c ** 3 - c for c in counts.values())
    if n_total > 1:
        h = h / (1 - ties / float(n_total ** 3 - n_total)) if (n_total ** 3 - n_total) else h
    df = k - 1
    return {"h": h, "df": df, "p": chi2_p_value(h, df)}


def pearson(xs, ys):
    """ارتباط بيرسون مع احتماله."""
    pairs = [(float(x), float(y)) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"r": None, "n": n, "p": None}
    mx = sum(p[0] for p in pairs) / n
    my = sum(p[1] for p in pairs) / n
    sxy = sum((p[0] - mx) * (p[1] - my) for p in pairs)
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    syy = sum((p[1] - my) ** 2 for p in pairs)
    if sxx == 0 or syy == 0:
        return {"r": None, "n": n, "p": None}
    r = sxy / math.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    df = n - 2
    t = r * math.sqrt(df / (1 - r * r)) if abs(r) < 1 else None
    return {"r": r, "n": n, "p": t_p_value(t, df) if t is not None else 0.0}


def spearman(xs, ys):
    """ارتباط سبيرمان — رتب، من غير افتراض التوزيع الطبيعي."""
    pairs = [(float(x), float(y)) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"rho": None, "n": n, "p": None}
    rx = _ranks([p[0] for p in pairs])
    ry = _ranks([p[1] for p in pairs])
    res = pearson(rx, ry)
    return {"rho": res["r"], "n": n, "p": res["p"]}


def strength(r):
    """وصف قوة الارتباط بالكلام."""
    if r is None:
        return "—"
    a = abs(r)
    if a >= 0.7:
        word = _("قوي")
    elif a >= 0.4:
        word = _("متوسط")
    elif a >= 0.2:
        word = _("ضعيف")
    else:
        word = _("مفيش")
    if word == _("مفيش"):
        return word
    return _("%(word)s (%(dir)s)") % {"word": word, "dir": _("طردي") if r > 0 else _("عكسي")}


MIN_GROUP_N = 3


def compare_groups(labeled):
    """مقارنة مجموعات (وردية / سايلو / تصنيف) لخاصية واحدة.

    labeled: [(اسم المجموعة، القيم)]
    """
    groups = []
    for label, values in labeled:
        data = _floats(values)
        if not data:
            continue
        groups.append({
            "label": label,
            "n": len(data),
            "box": box_stats(data),
            "mean": sum(data) / len(data),
            "sd": describe(data)["sd"],
            "jb": jarque_bera(data),
        })

    n_total = sum(g["n"] for g in groups)
    enough = len(groups) >= 2 and all(g["n"] >= MIN_GROUP_N for g in groups)
    result = {
        "groups": groups,
        "n_total": n_total,
        "enough": enough,
        "anova": None,
        "kruskal": None,
        "primary": None,
        "verdict": _("بيانات غير كافية للمقارنة — محتاج ٣ عينات على الأقل في كل مجموعة ومجموعتين على الأقل."),
    }
    if not enough:
        return result

    values_lists = [_floats(v) for _l, v in labeled if _floats(v)]
    result["anova"] = anova(values_lists)
    result["kruskal"] = kruskal(values_lists)

    normals = [g["jb"] for g in groups if g["jb"]["normal"] is not None]
    all_normal = bool(normals) and all(g["normal"] for g in normals)
    result["all_normal"] = all_normal
    result["primary"] = "anova" if all_normal else "kruskal"

    test = result[result["primary"]]
    if test is None:
        result["verdict"] = _("الاختبار مش ممكن على البيانات دي.")
        return result
    p = test["p"]
    if p < 0.05:
        result["verdict"] = _("في فرق معنوي بين المجموعات.")
    else:
        result["verdict"] = _("مفيش فرق معنوي بين المجموعات.")
    result["p"] = p
    return result
