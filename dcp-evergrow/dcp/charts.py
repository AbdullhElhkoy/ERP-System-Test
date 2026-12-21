"""رسومات SVG بتتولد على السيرفر — من غير أي مكتبة جافاسكريبت."""

from html import escape


W = 820
PAD_L = 54
PAD_R = 18
PAD_T = 16
PAD_B = 34


def _scale(values, lo, hi, h):
    span = (hi - lo) or 1.0
    return [h - (v - lo) / span * h for v in values]


def _bounds(series, extra=()):
    pool = [v for s in series for v in s if v is not None]
    pool += [v for v in extra if v is not None]
    if not pool:
        return 0.0, 1.0
    lo, hi = min(pool), max(pool)
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    margin = (hi - lo) * 0.12
    return lo - margin, hi + margin


def line_svg(series, labels=None, center=None, ucl=None, lcl=None, sigma_lines=(),
             alerts=(), height=260, unit="", y_digits=2):
    """خريطة بخط واحد أو أكتر مع حدودها.

    series: [{"name": "...", "values": [...], "color": "#1e448d", "dash": ""}]
    """
    if not series or not any(s["values"] for s in series):
        return '<p class="dcp-empty">مفيش بيانات ترسم.</p>'

    plot_w = W - PAD_L - PAD_R
    plot_h = height - PAD_T - PAD_B
    all_values = [v for s in series for v in s["values"] if v is not None]
    lo, hi = _bounds([s["values"] for s in series], [center, ucl, lcl] + list(sigma_lines))
    n = max(len(s["values"]) for s in series)
    step = plot_w / max(n - 1, 1)

    def x_at(i):
        return PAD_L + i * step

    def y_at(v):
        return PAD_T + _scale([v], lo, hi, plot_h)[0]

    parts = [f'<svg viewBox="0 0 {W} {height}" role="img" class="dcp-chart" preserveAspectRatio="xMidYMid meet">']
    parts.append(f'<rect x="{PAD_L}" y="{PAD_T}" width="{plot_w}" height="{plot_h}" fill="#fff" stroke="#e2e8f0"/>')

    # شبكة أفقية
    for k in range(5):
        v = lo + (hi - lo) * k / 4
        y = y_at(v)
        parts.append(f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{PAD_L + plot_w}" y2="{y:.1f}" stroke="#eef2f7"/>')
        parts.append(
            f'<text x="{PAD_L - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="10" fill="#475569">'
            f'{v:.{y_digits}f}</text>'
        )

    for value, color, label in ((ucl, "#b91c1c", "UCL"), (lcl, "#b91c1c", "LCL"), (center, "#1e448d", "CL")):
        if value is None:
            continue
        y = y_at(value)
        dash = "6 4" if label != "CL" else "3 3"
        parts.append(
            f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{PAD_L + plot_w}" y2="{y:.1f}" '
            f'stroke="{color}" stroke-width="1.2" stroke-dasharray="{dash}"/>'
        )
        parts.append(
            f'<text x="{PAD_L + plot_w - 4}" y="{y - 4:.1f}" text-anchor="end" font-size="10" '
            f'fill="{color}">{label} {value:.{y_digits}f}</text>'
        )

    for value in sigma_lines:
        if value is None:
            continue
        y = y_at(value)
        parts.append(
            f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{PAD_L + plot_w}" y2="{y:.1f}" '
            f'stroke="#b45309" stroke-width="1" stroke-dasharray="2 4" opacity=".8"/>'
        )

    for s in series:
        values = s["values"]
        color = s.get("color", "#1e448d")
        dash = s.get("dash", "")
        points = []
        for i, v in enumerate(values):
            if v is None:
                continue
            points.append(f'{x_at(i):.1f},{y_at(v):.1f}')
        if len(points) > 1:
            dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
            joined = " ".join(points)
            parts.append(
                f'<polyline fill="none" stroke="{color}" stroke-width="1.8"{dash_attr} '
                f'points="{joined}"/>'
            )
        if len(points) <= 40:
            for i, v in enumerate(values):
                if v is None:
                    continue
                bad = i in alerts
                parts.append(
                    f'<circle cx="{x_at(i):.1f}" cy="{y_at(v):.1f}" r="{4 if bad else 2.6}" '
                    f'fill="{"#b91c1c" if bad else color}"/>'
                )

    # تسميات المحور الأفقي
    if labels:
        stride = max(1, len(labels) // 12)
        for i, label in enumerate(labels):
            if i % stride:
                continue
            parts.append(
                f'<text x="{x_at(i):.1f}" y="{height - 12}" text-anchor="middle" font-size="9" '
                f'fill="#475569">{escape(str(label))}</text>'
            )

    if unit:
        parts.append(
            f'<text x="{PAD_L}" y="{PAD_T - 4}" font-size="10" fill="#475569">{escape(unit)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def bars_svg(rows, height=240, value_key="count", label_key="code", color="#1e448d"):
    """أعمدة بسيطة — باريتو."""
    if not rows:
        return '<p class="dcp-empty">مفيش بيانات ترسم.</p>'
    plot_w = W - PAD_L - PAD_R
    plot_h = height - PAD_T - PAD_B
    peak = max(r[value_key] for r in rows) or 1
    slot = plot_w / len(rows)
    bar_w = slot * 0.56

    parts = [f'<svg viewBox="0 0 {W} {height}" role="img" class="dcp-chart">']
    parts.append(f'<line x1="{PAD_L}" y1="{PAD_T + plot_h}" x2="{PAD_L + plot_w}" y2="{PAD_T + plot_h}" stroke="#cbd5e1"/>')
    for i, row in enumerate(rows):
        value = row[value_key]
        h = (value / peak) * plot_h
        x = PAD_L + slot * i + (slot - bar_w) / 2
        y = PAD_T + plot_h - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" rx="4" fill="{color}"/>')
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle" font-size="11" '
            f'fill="#0f172a">{value}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{PAD_T + plot_h + 16}" text-anchor="middle" font-size="11" '
            f'fill="#475569">{escape(str(row[label_key]))}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def pchart_svg(rows, center, height=250):
    """خريطة p لنسبة غير G."""
    if not rows:
        return '<p class="dcp-empty">مفيش بيانات ترسم.</p>'
    plot_w = W - PAD_L - PAD_R
    plot_h = height - PAD_T - PAD_B
    values = [r["p"] for r in rows]
    lo, hi = _bounds([values], [center] + [r["ucl"] for r in rows] + [r["lcl"] for r in rows])
    n = len(rows)
    step = plot_w / max(n - 1, 1)

    def x_at(i):
        return PAD_L + i * step

    def y_at(v):
        return PAD_T + _scale([v], lo, hi, plot_h)[0]

    parts = [f'<svg viewBox="0 0 {W} {height}" role="img" class="dcp-chart">']
    parts.append(f'<rect x="{PAD_L}" y="{PAD_T}" width="{plot_w}" height="{plot_h}" fill="#fff" stroke="#e2e8f0"/>')
    if center is not None:
        y = y_at(center)
        parts.append(f'<line x1="{PAD_L}" y1="{y:.1f}" x2="{PAD_L + plot_w}" y2="{y:.1f}" stroke="#1e448d" stroke-dasharray="3 3"/>')
        parts.append(f'<text x="{PAD_L + plot_w - 4}" y="{y - 4:.1f}" text-anchor="end" font-size="10" fill="#1e448d">p̄ {center:.1%}</text>')

    points = []
    for i, row in enumerate(rows):
        for key, color in (("ucl", "#b91c1c"), ("lcl", "#b91c1c")):
            y = y_at(row[key])
            parts.append(f'<circle cx="{x_at(i):.1f}" cy="{y:.1f}" r="2" fill="{color}" opacity=".55"/>')
        points.append(f'{x_at(i):.1f},{y_at(row["p"]):.1f}')
        parts.append(
            f'<circle cx="{x_at(i):.1f}" cy="{y_at(row["p"]):.1f}" r="{4 if row["out"] else 2.6}" '
            f'fill="{"#b91c1c" if row["out"] else "#1e448d"}"/>'
        )
    parts.append(f'<polyline fill="none" stroke="#1e448d" stroke-width="1.6" points="{" ".join(points)}"/>')

    stride = max(1, n // 12)
    for i, row in enumerate(rows):
        if i % stride:
            continue
        parts.append(
            f'<text x="{x_at(i):.1f}" y="{height - 12}" text-anchor="middle" font-size="9" fill="#475569">'
            f'{escape(str(row["label"]))}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def trend_svg(labels, values, fit=None, height=240, unit=""):
    series = [{"name": "الفعلي", "values": values, "color": "#1e448d"}]
    if fit:
        series.append({"name": "الاتجاه", "values": fit, "color": "#91bf40", "dash": "7 4"})
    return line_svg(series, labels=labels, height=height, unit=unit)
