"""تصدير جداول البيانات المسجلة لملف PDF جاهز للطبع.

عربي من اليمين للشمال: بنشكّل الحروف العربية ونرتّبها بالاتجاه الصح، وعنوان
الجدول بيتكرر على كل صفحة.
"""

import io

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from django.conf import settings

_FONT = "PlexArabic"
_FONT_BOLD = "PlexArabic-Bold"
_registered = False

BRAND = colors.HexColor("#1E448D")
LINE = colors.HexColor("#CBD5E1")
SOFT = colors.HexColor("#F1F5F9")


def _register():
    """تسجيل خط عربي مرة واحدة — الخطوط جوه التطبيق نفسه."""
    global _registered
    if _registered:
        return
    fonts = settings.BASE_DIR / "static" / "fonts"
    pdfmetrics.registerFont(TTFont(_FONT, str(fonts / "Amiri-Regular.ttf")))
    pdfmetrics.registerFont(TTFont(_FONT_BOLD, str(fonts / "Amiri-Bold.ttf")))
    _registered = True


def ar(text):
    """نص عربي جاهز للرسم: تشكيل الحروف + اتجاه من اليمين للشمال."""
    if text is None:
        return "—"
    text = str(text)
    if not text:
        return ""
    return get_display(arabic_reshaper.reshape(text))


def _cell_style(size=8.5, bold=False):
    return ParagraphStyle(
        "cell", fontName=_FONT_BOLD if bold else _FONT,
        fontSize=size, leading=size + 2.5, alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
    )


def _measure_widths(headers, rows, size):
    """عرض كل عمود من محتواه: أوسع حاجة فيه (عنوان أو خانة) + هامش صغير.

    الهدف إن مفيش خانة تتلف على سطرين — كل صف ارتفاعه سطر واحد.
    """
    pad = 3.2 * mm
    widths = []
    for index, name in enumerate(headers):
        width = pdfmetrics.stringWidth(ar(name), _FONT_BOLD, size)
        for row in rows:
            if index < len(row):
                width = max(width, pdfmetrics.stringWidth(ar(row[index]), _FONT, size))
        widths.append(width + pad)
    return widths


def _fit_size(headers, rows, available):
    """أكبر حجم خط يخلي مجموع عرض الأعمدة جوّه عرض الصفحة."""
    sizes = (9.0, 8.5, 8.0, 7.5, 7.0, 6.5, 6.0, 5.5, 5.0, 4.6, 4.2)
    widths = _measure_widths(headers, rows, sizes[-1])
    for size in sizes:
        widths = _measure_widths(headers, rows, size)
        if sum(widths) <= available:
            return size, widths
    return sizes[-1], widths


def table_pdf(title, columns, rows, subtitle=""):
    """PDF لجدول: نفس أعمدة الشاشة ونفس صفوفها، والهيدر بيتكرر على كل صفحة."""
    _register()
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        rightMargin=10 * mm, leftMargin=10 * mm,
        topMargin=10 * mm, bottomMargin=10 * mm,
        title=title,
    )

    head_style = ParagraphStyle(
        "head", fontName=_FONT_BOLD, fontSize=9, leading=11.5,
        alignment=TA_CENTER, textColor=colors.white,
    )
    title_style = ParagraphStyle(
        "title", fontName=_FONT_BOLD, fontSize=14, leading=18,
        alignment=TA_CENTER, textColor=BRAND,
    )
    sub_style = ParagraphStyle(
        "sub", fontName=_FONT, fontSize=9, leading=12,
        alignment=TA_CENTER, textColor=colors.HexColor("#475569"),
    )

    story = [
        Paragraph(ar(title), title_style),
    ]
    if subtitle:
        story.append(Spacer(1, 2))
        story.append(Paragraph(ar(subtitle), sub_style))
    story.append(Spacer(1, 6))

    size, widths = _fit_size(columns, rows, doc.width)
    scale = min(1.0, doc.width / max(sum(widths), 1))
    widths = [value * scale for value in widths]

    data = [[ar(name) for name in columns]]
    for row in rows:
        data.append([ar(value) for value in row])

    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("FONTNAME", (0, 1), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), size),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#0F172A")),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
    ]))
    story.append(table)

    doc.build(story)
    return buffer.getvalue()


def bags_pdf(reports, title="بجزات الوردية"):
    """PDF لشيت البجزات: صفحة لكل وردية، وصف العناوين بيتكرر."""
    _register()
    from dcp.exports import SHEET_HEADERS

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=landscape(A4),
        rightMargin=8 * mm, leftMargin=8 * mm,
        topMargin=9 * mm, bottomMargin=9 * mm,
        title=title,
    )
    title_style = ParagraphStyle(
        "title", fontName=_FONT_BOLD, fontSize=13, leading=16,
        alignment=TA_CENTER, textColor=BRAND,
    )
    head_style = ParagraphStyle(
        "head", fontName=_FONT_BOLD, fontSize=7.5, leading=9.5,
        alignment=TA_CENTER, textColor=colors.white,
    )
    cell = _cell_style(size=7.5)

    story = []
    for index, report in enumerate(reports):
        if index:
            story.append(PageBreak())
        story.append(Paragraph(
            ar(f"بجزات الوردية {report.code} · {report.date:%d/%m/%Y}"), title_style
        ))
        story.append(Spacer(1, 4))

        rows = _bags_rows(report)
        size, widths = _fit_size(SHEET_HEADERS, rows, doc.width)
        scale = min(1.0, doc.width / max(sum(widths), 1))
        widths = [value * scale for value in widths]

        data = [[ar(name) for name in SHEET_HEADERS]]
        for row in rows:
            data.append([ar(value) for value in row])

        table = Table(data, colWidths=widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND),
            ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
            ("FONTNAME", (0, 1), (-1, -1), _FONT),
            ("FONTSIZE", (0, 0), (-1, -1), size),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#0F172A")),
            ("GRID", (0, 0), (-1, -1), 0.4, LINE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
        ]))
        story.append(table)

    if not story:
        story = [Paragraph(ar("مفيش بجزات في الفلتر ده."), title_style)]

    doc.build(story)
    return buffer.getvalue()


def _pdf_pick(pick):
    """الارتفاع في الـPDF بالكلام: الخط مفيهوش سهم ↑/↓."""
    if pick == "Y":
        return "أعلى 105"
    if pick == "G":
        return "أدنى 105"
    return "—"


def _bags_rows(report):
    """نفس صفوف شيت الإكسل: صف الممثلة وبعده بجزاتها."""
    from collections import OrderedDict

    from dcp.classification import evaluate
    from dcp.exports import _sheet_num
    from dcp.models import CLASS_LABELS

    bags = list(report.bags.select_related("group", "cycle").order_by("number"))
    grouped = OrderedDict()
    for bag in bags:
        grouped.setdefault(bag.group_id, []).append(bag)

    out = []
    for _group_id, group_bags in grouped.items():
        group = group_bags[0].group
        if group is None:
            for bag in group_bags:
                values = bag.values
                out.append(
                    [bag.number, bag.silo, f"{bag.c_number or bag.cycle.number}C"]
                    + [_sheet_num(values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
                    + [_pdf_pick(bag.height_pick),
                       CLASS_LABELS.get(bag.classification, bag.classification) or "—",
                       bag.rc_codes or "—", bag.wc_codes or "—",
                       "—", "—", bag.open_note or ""]
                )
            continue
        numbers = "+".join(str(bag.number) for bag in group_bags)
        out.append(
            [numbers, group.default_silo, f"{group_bags[0].c_number or group.cycle.number}C"]
            + [_sheet_num(group.values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
            + ["", "", "", "", "", group.note or "", ""]
        )
        for bag in group_bags:
            values = bag.values
            out.append(
                [bag.number, bag.silo, f"{bag.c_number or bag.cycle.number}C"]
                + [_sheet_num(values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
                + [_pdf_pick(bag.height_pick),
                   CLASS_LABELS.get(bag.classification, bag.classification) or "—",
                   bag.rc_codes or "—", bag.wc_codes or "—",
                   "—", "—", bag.open_note or ""]
            )
    return out
