"""تصدير التحليل لملف Excel.

بيتبني من نفس الأرقام اللي على الشاشة — مفيش حساب تاني هنا.
"""

import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from dcp.models import DISPOSITION_LABELS, PROPERTY_LABELS, PROPERTY_UNITS


HEADER_FILL = PatternFill("solid", fgColor="1E448D")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
TITLE_FONT = Font(bold=True, size=13, color="1E448D")


def _header(ws, row, values):
    for index, value in enumerate(values, start=1):
        cell = ws.cell(row=row, column=index, value=value)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _widths(ws, widths):
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width


def _print_setup(ws, last_row, title_rows="1:1"):
    """صفحة واحدة بالعرض: كل الأعمدة على عرض صفحة واحدة مهما كان عددها."""
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = title_rows
    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.35
    ws.page_margins.bottom = 0.35
    ws.row_dimensions[1].height = 34
    ws.print_area = f"A1:{get_column_letter(len(SHEET_HEADERS))}{last_row}"


def _num(value, digits=2):
    if value is None:
        return "—"
    return round(float(value), digits)


def listing_workbook(data, filters):
    """تصدير البيانات المسجلة بنفس شكل الشيت: نفس الأعمدة ونفس ترتيب الصفوف."""
    wb = Workbook()
    ws = wb.active
    ws.title = "البيانات المسجلة"
    ws.sheet_view.rightToLeft = False  # نفس اتجاه شيت المستخدم: من الشمال لليمين

    _header(ws, 1, data["headers"])
    row = 2
    for item in data["rows"]:
        for column, value in enumerate(item["cells"], start=1):
            # الأرقام بتتكتب أرقام في الإكسل، من غير أصفار زيادة
            if isinstance(value, str):
                try:
                    value = float(value) if value.strip() not in ("", "—") else value
                except ValueError:
                    pass
            cell = ws.cell(row=row, column=column, value=value)
            if item["kind"] == "sample":
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="EAF1DE")
        row += 1

    # لون خلية التصنيف على قد الكلمة: أخضر G، أصفر Y، أزرق B، أبيض W، أحمر R
    class_col = data["headers"].index("التصنيف") + 1 if "التصنيف" in data["headers"] else None
    fills = {
        "G": "D9F2D0", "Y": "FDF0B5", "G+Y": "EAF1D8", "B": "D7E6FB",
        "W": "FFFFFF", "R": "F9C9C9",
    }
    if class_col:
        for r in range(2, row):
            cell = ws.cell(row=r, column=class_col)
            value = str(cell.value or "").strip()
            if value in fills:
                cell.fill = PatternFill("solid", fgColor=fills[value])

    widths = [12, 9, 7, 9, 10, 26, 9, 9, 9, 8, 8, 8, 8, 12, 9, 9, 18, 20, 40]
    _widths(ws, widths)
    ws.freeze_panes = "A2"

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


SHEET_HEADERS = [
    "البجزة", "السايلو", "رقم C", "M.C", "P2O5", "F", "Cl", "B.D", "Ca",
    "الارتفاع", "التصنيف", "R-C", "W-C", "IM", "OVER", "COLOR",
    "ملاحظة كيميائية", "ملاحظات أخرى",
]
SHEET_WIDTHS = [18, 9, 7, 6, 7, 7, 6, 6, 6, 10, 9, 9, 9, 5, 6, 8, 16, 16]
SHEET_FILL = PatternFill("solid", fgColor="EAF1DE")


def _sheet_num(value):
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    return int(number) if number == int(number) else number


def _pick_text(pick):
    if pick == "Y":
        return "\u200e↑105"
    if pick == "G":
        return "\u200e↓105"
    return "—"


def _fit_note_row(ws, row, note):
    """ارتفاع الصف يكفي الملاحظة الكيميائية بعد لفّها (سطرين)."""
    if note and len(str(note)) > 12:
        ws.row_dimensions[row].height = 30


def _write_bag_rows(ws, bags):
    """صفوف الشيت: صف الممثلة (أرقام بجزاتها وتحاليلها)، وبعده صف لكل بجزة.

    بيرجّع رقم الصف اللي بعده.
    """
    from collections import OrderedDict

    from dcp.classification import evaluate
    from dcp.models import CLASS_LABELS

    row = 2
    grouped = OrderedDict()
    for bag in bags:
        grouped.setdefault(bag.group_id, []).append(bag)

    for _group_id, group_bags in grouped.items():
        group = group_bags[0].group
        if group is None:
            for bag in group_bags:
                values = bag.values
                cells = (
                    [bag.number, bag.silo, f"{bag.c_number or bag.cycle.number}C"]
                    + [_sheet_num(values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
                    + [_pick_text(bag.height_pick),
                       CLASS_LABELS.get(bag.classification, bag.classification) or "—",
                       bag.rc_codes or "—", bag.wc_codes or "—",
                       bag.im_mark or "—", bag.over_mark or "—", bag.color_mark or "—",
                       "", bag.open_note or ""]
                )
                for column, value in enumerate(cells, start=1):
                    cell = ws.cell(row=row, column=column, value=value)
                    if column == 3:
                        cell.font = Font(bold=True)
                        cell.alignment = Alignment(horizontal="center")
                    if column in (17, 18):
                        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                        row += 1
            continue

        # صف الممثلة: أرقام بجزاتها وتحاليلها بس — التصنيف والأسباب والعلامات
        # والملاحظات على صفوف البجزات، زي الشاشة بالظبط.
        numbers = "+".join(str(bag.number) for bag in group_bags)
        cells = (
            [numbers, group.default_silo, f"{(group_bags[0].c_number or group.cycle.number) if group_bags else group.cycle.number}C"]
            + [_sheet_num(group.values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
            + ["—"] * 7
            + [group.note or "", "—"]
        )
        for column, value in enumerate(cells, start=1):
            cell = ws.cell(row=row, column=column, value=value)
            cell.font = Font(bold=True)
            cell.fill = SHEET_FILL
            if column == 3:
                cell.alignment = Alignment(horizontal="center")
            if column in (17, 18):
                cell.alignment = Alignment(horizontal="center", vertical="center")
        row += 1

        for bag in group_bags:
            values = bag.values
            cells = (
                [bag.number, bag.silo, f"{bag.c_number or bag.cycle.number}C"]
                + [_sheet_num(values.get(code)) for code in ("MC", "P2O5", "F", "CL", "BD", "CA")]
                + [_pick_text(bag.height_pick),
                   CLASS_LABELS.get(bag.classification, bag.classification) or "—",
                   bag.rc_codes or "—", bag.wc_codes or "—",
                   bag.im_mark or "—", bag.over_mark or "—", bag.color_mark or "—",
                   group.note or "", bag.open_note or ""]
            )
            for column, value in enumerate(cells, start=1):
                cell = ws.cell(row=row, column=column, value=value)
                if column == 3:
                    cell.font = Font(bold=True)
                    cell.alignment = Alignment(horizontal="center")
                if column in (17, 18):
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                row += 1

    return row


def _content_widths(ws, minimum=6, cap=70, start_row=1):
    """عرض كل عمود من محتواه — مفيش لفّ ولا سطرين تحت بعض في الإكسل."""
    widths = {}
    for row in ws.iter_rows(min_row=start_row):
        for cell in row:
            if cell.value is None:
                continue
            text = str(cell.value)
            longest = max((len(part) for part in text.split("\n")), default=0)
            widths[cell.column] = max(widths.get(cell.column, minimum), min(cap, longest + 3))
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = width


def _new_sheet(title):
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.sheet_view.rightToLeft = True
    _header(ws, 1, SHEET_HEADERS)
    _widths(ws, SHEET_WIDTHS)
    return wb, ws


def classify_workbook(report):
    """تنزيل شيت بجزات الوردية: نفس صفوف الشاشة ونفس أعمدةها."""
    wb, ws = _new_sheet("بجزات الوردية")
    bags = list(report.bags.select_related("group", "cycle").order_by("number"))
    last_row = _write_bag_rows(ws, bags)
    _content_widths(ws)
    ws.freeze_panes = "A2"
    _print_setup(ws, last_row - 1)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def all_bags_workbook():
    """تنزيل «كل البجزات»: كل اللي اتسجل في المصنع من الأحدث للأقدم.

    نفس أعمدة الشيت ونفس صفوفه — صف الممثلة وبعده بجزاتها.
    """
    from dcp.models import Bag

    wb, ws = _new_sheet("كل البجزات")
    bags = list(
        Bag.objects.select_related("report", "group", "cycle").order_by("-created_at", "-number")
    )
    last_row = _write_bag_rows(ws, bags)
    _content_widths(ws)
    ws.freeze_panes = "A2"
    _print_setup(ws, last_row - 1)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def records_workbook(title, columns, rows, subtitle=""):
    """إكسل لأي جدول في البيانات المسجلة: نفس الأعمدة ونفس الصفوف اللي على الشاشة."""
    wb = Workbook()
    ws = wb.active
    ws.title = (title or "ورقة")[:31]
    ws.sheet_view.rightToLeft = True

    ws["A1"] = "Dcp Evergrow — " + (title or "")
    ws["A1"].font = TITLE_FONT
    ws["A2"] = subtitle or ""
    _header(ws, 3, columns)

    row_no = 4
    for item in rows:
        for column, value in enumerate(item, start=1):
            if value is None:
                value = ""
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                pass
            else:
                text = str(value)
                try:
                    value = float(text) if text.strip() not in ("", "—") else text
                except ValueError:
                    value = text
            ws.cell(row=row_no, column=column, value=value)
        row_no += 1

    _content_widths(ws, minimum=8, start_row=3)

    ws.freeze_panes = "A4"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = "1:3"
    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.35
    ws.page_margins.bottom = 0.35
    ws.print_area = f"A1:{get_column_letter(max(len(columns), 1))}{max(row_no - 1, 4)}"

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def bags_workbook(reports, title="بجزات الوردية"):
    """شيت البجزات لوردية أو أكتر: ورقة لكل وردية بنفس أعمدة الشيت."""
    wb = Workbook()
    wb.remove(wb.active)
    for report in reports:
        ws = wb.create_sheet(title=f"{report.code} {report.date:%d-%m}"[:31])
        ws.sheet_view.rightToLeft = True
        _header(ws, 1, SHEET_HEADERS)
        _widths(ws, SHEET_WIDTHS)
        bags = list(report.bags.select_related("group", "cycle").order_by("number"))
        last_row = _write_bag_rows(ws, bags)
        _content_widths(ws)
        ws.freeze_panes = "A2"
        _print_setup(ws, last_row - 1)
    if not wb.sheetnames:
        ws = wb.create_sheet(title="بجزات الوردية")
        _header(ws, 1, SHEET_HEADERS)
        _widths(ws, SHEET_WIDTHS)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def analysis_workbook(data, filters, demo=False):
    wb = Workbook()

    # ---------------- الأساس ----------------
    ws = wb.active
    ws.title = "الأساس"
    ws["A1"] = "Dcp Evergrow — الأساس الإحصائي"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"من {filters['date_from']} إلى {filters['date_to']}" + (" — بيانات تجريبية" if demo else "")
    ws["A3"] = f"عدد العينات الممثلة: {data['groups_count']} · عدد البجزات: {data['bags_count']}"
    _header(ws, 5, ["الخاصية", "الوحدة", "n", "المتوسط", "الانحراف المعياري",
                    "أقل قيمة", "أعلى قيمة", "المدى", "حد أدنى", "حد أقصى", "حد العينات"])
    row = 6
    for prop in data["properties"]:
        st = prop["stats"]
        limit = prop["limit"]
        ws.cell(row=row, column=1, value=PROPERTY_LABELS[prop["code"]])
        ws.cell(row=row, column=2, value=PROPERTY_UNITS[prop["code"]] or "—")
        ws.cell(row=row, column=3, value=st["n"])
        ws.cell(row=row, column=4, value=_num(st["mean"], 3))
        ws.cell(row=row, column=5, value=_num(st["sd"], 3))
        ws.cell(row=row, column=6, value=_num(st["min"], 3))
        ws.cell(row=row, column=7, value=_num(st["max"], 3))
        ws.cell(row=row, column=8, value=_num(st["range"], 3))
        ws.cell(row=row, column=9, value=_num(limit.min_value, 3) if limit else "مش مسجل")
        ws.cell(row=row, column=10, value=_num(limit.max_value, 3) if limit else "مش مسجل")
        ws.cell(row=row, column=11, value=prop["suff"]["label"])
        row += 1
    _widths(ws, [12, 8, 6, 12, 14, 12, 12, 10, 12, 12, 22])

    # ---------------- I-MR ----------------
    ws = wb.create_sheet("I-MR")
    ws["A1"] = "خرائط I-MR — حدود التحكم محسوبة من البيانات"
    ws["A1"].font = TITLE_FONT
    row = 3
    chart_anchor_row = 3
    for prop in data["properties"]:
        imr = prop["imr"]
        if not imr or not imr["values"]:
            continue
        ws.cell(row=row, column=1, value=f"{PROPERTY_LABELS[prop['code']]} ({PROPERTY_UNITS[prop['code']] or '—'})").font = Font(bold=True)
        row += 1
        _header(ws, row, ["#", "القيمة", "المدى المتحرك"])
        row += 1
        start_data = row
        for index, value in enumerate(imr["values"]):
            ws.cell(row=row, column=1, value=index + 1)
            ws.cell(row=row, column=2, value=round(value, 4))
            if index < len(imr["mr"]):
                ws.cell(row=row, column=3, value=round(imr["mr"][index], 4))
            row += 1
        ws.cell(row=row, column=1, value="CL")
        ws.cell(row=row, column=2, value=_num(imr["center"], 4))
        ws.cell(row=row, column=3, value=_num(imr["mr_center"], 4))
        row += 1
        ws.cell(row=row, column=1, value="UCL")
        ws.cell(row=row, column=2, value=_num(imr["ucl"], 4))
        ws.cell(row=row, column=3, value=_num(imr["mr_ucl"], 4))
        row += 1
        ws.cell(row=row, column=1, value="LCL")
        ws.cell(row=row, column=2, value=_num(imr["lcl"], 4))
        row += 1

        if imr["signals"]:
            ws.cell(row=row, column=1, value="التنبيهات").font = Font(bold=True, color="B91C1C")
            row += 1
            for signal in imr["signals"]:
                ws.cell(row=row, column=1, value=signal["rule"])
                ws.cell(row=row, column=2, value=signal["text"])
                row += 1

        chart = LineChart()
        chart.title = f"I — {PROPERTY_LABELS[prop['code']]}"
        chart.height = 7
        chart.width = 18
        values = Reference(ws, min_col=2, min_row=start_data, max_row=start_data + len(imr["values"]) - 1)
        chart.add_data(values, titles_from_data=False)
        ws.add_chart(chart, f"E{chart_anchor_row}")
        chart_anchor_row += 16
        row += 2
    _widths(ws, [12, 14, 16, 4, 20])

    # ---------------- القدرة ----------------
    ws = wb.create_sheet("القدرة")
    ws["A1"] = "Cp/Cpk و Pp/Ppk — على اليوم كله، من 21 عينة وطالع"
    ws["A1"].font = TITLE_FONT
    _header(ws, 3, ["اليوم", "n", "الخاصية", "Cp", "Cpk", "Pp", "Ppk", "حد أدنى", "حد أقصى", "الحالة"])
    row = 4
    for day_row in data["capability_rows"]:
        for prop in day_row["properties"]:
            cap = prop["cap"]
            ws.cell(row=row, column=1, value=str(day_row["date"]))
            ws.cell(row=row, column=2, value=day_row["n"])
            ws.cell(row=row, column=3, value=PROPERTY_LABELS[prop["code"]])
            ws.cell(row=row, column=4, value=_num(cap["cp"]) if cap else "—")
            ws.cell(row=row, column=5, value=_num(cap["cpk"]) if cap else "—")
            ws.cell(row=row, column=6, value=_num(cap["pp"]) if cap else "—")
            ws.cell(row=row, column=7, value=_num(cap["ppk"]) if cap else "—")
            ws.cell(row=row, column=8, value=_num(cap["lsl"], 3) if cap else "—")
            ws.cell(row=row, column=9, value=_num(cap["usl"], 3) if cap else "—")
            ws.cell(row=row, column=10, value=day_row["suff"]["label"])
            row += 1
    _widths(ws, [14, 6, 12, 10, 10, 10, 10, 10, 10, 24])

    # ---------------- المطابقة وباريتو ----------------
    ws = wb.create_sheet("المطابقة")
    ws["A1"] = "المطابقة وباريتو التصنيفات"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = "المطابق = G و Y و G+Y و B · المحلي = W · غير المطابق = R"
    ws["A4"] = "نسبة المطابقة"
    ws["B4"] = (round(data["conformance"] * 100, 2) if data["conformance"] is not None else "—")
    row = 6
    _header(ws, row, ["التصنيف", "العدد", "النسبة"])
    row += 1
    start = row
    for pareto_row in data["pareto"]["rows"]:
        ws.cell(row=row, column=1, value=pareto_row["code"])
        ws.cell(row=row, column=2, value=pareto_row["count"])
        ws.cell(row=row, column=3, value=round(pareto_row["share"] * 100, 2))
        row += 1
    chart = BarChart()
    chart.title = "باريتو التصنيفات"
    chart.height = 7
    chart.width = 16
    data_ref = Reference(ws, min_col=2, min_row=start - 1, max_row=row - 1)
    cats = Reference(ws, min_col=1, min_row=start, max_row=row - 1)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cats)
    ws.add_chart(chart, "E6")

    row += 2
    _header(ws, row, ["التسويق", "عدد البجزات"])
    row += 1
    for key, label in DISPOSITION_LABELS.items():
        label = str(label)
        ws.cell(row=row, column=1, value=label)
        ws.cell(row=row, column=2, value=data["disp_counts"].get(key, 0))
        row += 1
    _widths(ws, [22, 12, 12])

    # ---------------- خريطة p ----------------
    ws = wb.create_sheet("خريطة p")
    ws["A1"] = "خريطة p — نسبة البجزات غير G لكل يوم"
    ws["A1"].font = TITLE_FONT
    _header(ws, 3, ["اليوم", "غير G", "n", "النسبة", "LCL", "UCL", "بره الحدود"])
    row = 4
    for p_row in data["pchart"]["rows"]:
        ws.cell(row=row, column=1, value=p_row["label"])
        ws.cell(row=row, column=2, value=p_row["bad"])
        ws.cell(row=row, column=3, value=p_row["n"])
        ws.cell(row=row, column=4, value=round(p_row["p"] * 100, 2))
        ws.cell(row=row, column=5, value=round(p_row["lcl"] * 100, 2))
        ws.cell(row=row, column=6, value=round(p_row["ucl"] * 100, 2))
        ws.cell(row=row, column=7, value="نعم" if p_row["out"] else "لا")
        row += 1
    _widths(ws, [14, 8, 6, 10, 10, 10, 12])

    # ---------------- الإنتاج ----------------
    ws = wb.create_sheet("الإنتاج")
    ws["A1"] = "الإنتاج بالطن"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"الإجمالي: {round(data['production']['total'], 2)} طن"
    row = 4
    for title, key in (("لكل يوم", "by_day"), ("لكل وردية", "by_shift"),
                       ("لكل سايلو", "by_silo"), ("لكل باتش", "by_batch")):
        ws.cell(row=row, column=1, value=title).font = Font(bold=True)
        row += 1
        _header(ws, row, ["البيان", "طن"])
        row += 1
        for item in data["production"][key]:
            ws.cell(row=row, column=1, value=str(item["label"]))
            ws.cell(row=row, column=2, value=round(item["value"], 3))
            row += 1
        row += 1

    ws.cell(row=row, column=1, value="شهر بشهر").font = Font(bold=True)
    row += 1
    _header(ws, row, ["الشهر", "طن"])
    row += 1
    for item in data["production"]["month_rows"]:
        ws.cell(row=row, column=1, value=item["label"])
        ws.cell(row=row, column=2, value=round(item["value"], 3))
        row += 1
    if data["production"]["month_change"] is not None:
        row += 1
        ws.cell(row=row, column=1, value="التغير عن الشهر السابق")
        ws.cell(row=row, column=2, value=round(data["production"]["month_change"] * 100, 2))
    _widths(ws, [24, 14])

    # ---------------- المرحلة التانية: المقارنة ----------------
    phase2 = data.get("phase2") or {}
    ws = wb.create_sheet("المقارنة")
    ws["A1"] = "مقارنة الورديات والسيلوهات والتصنيفات — صندوق وشنب واختبارات"
    ws["A1"].font = TITLE_FONT
    row = 3
    for title, key in (("الورديات", "compare_shift"), ("السيلوهات", "compare_silo"),
                       ("التصنيفات", "compare_class")):
        ws.cell(row=row, column=1, value=title).font = Font(bold=True, size=12, color="1E448D")
        row += 1
        for prop in phase2.get(key, []):
            result = prop["result"]
            ws.cell(row=row, column=1, value=f"{prop['label']} ({prop['unit'] or '—'})").font = Font(bold=True)
            row += 1
            if not result["groups"]:
                ws.cell(row=row, column=1, value="مفيش بيانات.")
                row += 2
                continue
            _header(ws, row, ["المجموعة", "n", "المتوسط", "الوسيط", "Q1", "Q3",
                              "أقل", "أعلى", "شاذة", "الحد الأدنى للشنب", "الحد الأعلى للشنب"])
            row += 1
            for g in result["groups"]:
                box = g["box"]
                ws.cell(row=row, column=1, value=g["label"] or "—")
                ws.cell(row=row, column=2, value=g["n"])
                ws.cell(row=row, column=3, value=_num(g["mean"], 4))
                ws.cell(row=row, column=4, value=_num(box["median"], 4))
                ws.cell(row=row, column=5, value=_num(box["q1"], 4))
                ws.cell(row=row, column=6, value=_num(box["q3"], 4))
                ws.cell(row=row, column=7, value=_num(box["min"], 4))
                ws.cell(row=row, column=8, value=_num(box["max"], 4))
                ws.cell(row=row, column=9, value=len(box["outliers"]))
                ws.cell(row=row, column=10, value=_num(box["whisker_low"], 4))
                ws.cell(row=row, column=11, value=_num(box["whisker_high"], 4))
                row += 1
            anova = result.get("anova")
            kruskal = result.get("kruskal")
            if anova:
                ws.cell(row=row, column=1, value="ANOVA")
                ws.cell(row=row, column=2, value=f"F = {anova['f']:.3f}")
                ws.cell(row=row, column=3, value=f"df {anova['df1']}/{anova['df2']}")
                ws.cell(row=row, column=4, value=f"p = {anova['p']:.4f}")
                row += 1
            if kruskal:
                ws.cell(row=row, column=1, value="كروسكال-واليس")
                ws.cell(row=row, column=2, value=f"H = {kruskal['h']:.3f}")
                ws.cell(row=row, column=3, value=f"df {kruskal['df']}")
                ws.cell(row=row, column=4, value=f"p = {kruskal['p']:.4f}")
                row += 1
            ws.cell(row=row, column=1, value=result["verdict"])
            row += 2
    _widths(ws, [26, 14, 12, 12, 12, 12, 12, 12, 10, 16, 16])

    # ---------------- الارتباطات ----------------
    ws = wb.create_sheet("الارتباطات")
    ws["A1"] = "الارتباطات بين الخواص — بيرسون وسبيرمان"
    ws["A1"].font = TITLE_FONT
    _header(ws, 3, ["الخاصية", "مع", "n", "بيرسون r", "p", "سبيرمان rho", "p", "القوة"])
    row = 4
    for pair in (phase2.get("correlations") or {}).get("pairs", []):
        ws.cell(row=row, column=1, value=pair["a"])
        ws.cell(row=row, column=2, value=pair["b"])
        ws.cell(row=row, column=3, value=pair["n"])
        ws.cell(row=row, column=4, value=pair["r"] if pair["r"] is not None else "—")
        ws.cell(row=row, column=5, value=pair["p_text"])
        ws.cell(row=row, column=6, value=pair["rho"] if pair["rho"] is not None else "—")
        ws.cell(row=row, column=7, value=pair["rho_p_text"])
        ws.cell(row=row, column=8, value=pair["strength"])
        row += 1
    _widths(ws, [12, 12, 8, 12, 12, 14, 12, 20])

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
