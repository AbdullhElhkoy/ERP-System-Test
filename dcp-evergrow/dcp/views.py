"""شاشات Dcp Evergrow."""

import json
import os
import random
import re
from uuid import uuid4
from collections import OrderedDict, defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from accounts.models import User
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t

from dcp import charts, listing, pdf, production, rotation, stats, testdata
from dcp.classification import (
    classify_bag, compose_codes, evaluate, final_classification, height_for_pick,
    missing_reasons, white_locked,
)
from dcp.exports import (
    all_bags_workbook, analysis_workbook, classify_workbook, listing_workbook,
)
from dcp import exports
from dcp.templatetags.dcp_numbers import trimnum
from dcp.models import (
    CNumberSettings,
    ChurchBagProduction,
    ChurchAcidIssue,
    CHURCH_ACID_SOURCES,
    ChurchIndustrialConversion,
    ChurchIndustrialIssue,
    LocalLoading,
    LocalLoadingRow,
    LOCAL_LOADING_KINDS,
    ChatMessage,
    ChatRead,
    ChatRoom,
    CLASS_CHOICES,
    DELIVERY_DESTINATIONS,
    LOADING_TYPES,
    Country,
    Customer,
    CustomerReturn,
    CustomerReturnDisposal,
    CUSTOMER_RETURN_DISPOSALS,
    Delivery,
    DeliveryLine,
    ExportBagsContainer,
    ExportBagsLoading,
    PackingBatch,
    PackingBoxNumbers,
    Loading,
    LoadingLine,
    LOADING_SECTIONS,
    PackingSpec,
    Preparation,
    SackGroup,
    WarehouseReturn,
    CLASS_LABELS,
    DISPOSITION,
    DISPOSITION_LABELS,
    PROPERTIES,
    PROPERTY_CODES,
    PROPERTY_LABELS,
    PREPARATION_SECTIONS,
    PROPERTY_UNITS,
    SILO_CHOICES,
    SHIFT_CHOICES,
    SHIFT_GROUP_CHOICES,
    Bag,
    Batch,
    Cycle,
    DcpReport,
    Reason,
    SampleGroup,
    SpecLimit,
    SpecSheet,
    SALES_KINDS,
    SALES_ITEM_CODE,
    SALES_ITEM_NAME,
    SALES_KIND_LABELS,
    SALES_PALLETS,
    SALES_SECTOR,
    SALES_UNIT_LABELS,
    SALES_UNITS,
    SalesNotice,
    SalesNoticeSeen,
    SalesInstalment,
    SalesNotification,
    SalesNotificationItem,
    trim_decimal,
)


def is_department_head(user):
    """حدود المواصفة: رئيس القسم بس — لا المدير ولا أي دور تاني."""
    if not user.is_authenticated:
        return False
    return getattr(user, "role", "") == "department_head"


def can_manage(user):
    """حدود المواصفة والأسباب والحسابات: رئيس القسم أو المدير."""
    if not user.is_authenticated:
        return False
    return bool(getattr(user, "can_manage", False))


def _shift_guard(request, bags=()):
    """رسالة رفض لو المستخدم مش مسموح له يكتب على الوردية دي، أو على وردية أي
    بجزة من البجزات المذكورة. نفس قاعدة شاشات الإدخال: الدور + مدة السماح +
    مجموعة الوردية. المدير ورئيس القسم بيمروا دايماً."""
    report_now, _shift = _shift_report(timezone.now())
    if report_now is not None:
        allowed, reason = rotation.can_edit(request.user, report_now)
        if not allowed:
            return reason
    for bag in bags:
        if bag.report_id is None:
            continue
        allowed, reason = rotation.can_edit(request.user, bag.report)
        if not allowed:
            return f"البجزة {bag.number}: {reason}"
    return ""


# ---------------------------------------------------------------------------
# الدخول
# ---------------------------------------------------------------------------

def dcp_login(request):
    if request.user.is_authenticated:
        return redirect("dcp:home")

    from accounts.views import _has_manager

    if not _has_manager():
        return redirect("accounts:setup")
    error = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None:
            error = "الاسم أو كلمة السر غلط."
        else:
            login(request, user)
            return redirect(request.GET.get("next") or "dcp:home")
    return render(request, "dcp/login.html", {
        "error": error,
        "expired": request.GET.get("expired") == "1",
    })


def dcp_logout(request):
    logout(request)
    return redirect("dcp:login")


# ---------------------------------------------------------------------------
# الرئيسية
# ---------------------------------------------------------------------------

@login_required(login_url="dcp:login")
def home(request):
    current_shift = rotation.shift_at(timezone.now())
    today = timezone.localdate()
    month_start = today.replace(day=1)

    reports_today = DcpReport.objects.filter(date=today)
    bags_today = Bag.objects.filter(report__date=today)
    bags_month = Bag.objects.filter(report__date__gte=month_start)

    total_today = bags_today.count()
    conforming_today = sum(1 for b in bags_today if b.is_conforming)

    by_class = defaultdict(int)
    for bag in bags_month:
        if bag.classification:
            by_class[bag.classification] += 1

    recent = DcpReport.objects.select_related("created_by").order_by("-date", "-shift_no")[:8]

    limits_missing = [code for code in PROPERTY_CODES if SpecLimit.for_date(code, today) is None]

    context = {
        "today": today,
        "reports_today": reports_today,
        "tons_today": total_today,
        "tons_month": bags_month.count(),
        "conformance_today": (conforming_today / total_today) if total_today else None,
        "by_class": [(code, CLASS_LABELS[code], by_class.get(code, 0)) for code, _l in
                     [("G", ""), ("Y", ""), ("GY", ""), ("B", ""), ("W", ""), ("R", "")]],
        "recent": recent,
        "limits_missing": limits_missing,
        "can_manage": can_manage(request.user),
        "open_limits": SpecLimit.objects.count() == 0,
        "current_shift": current_shift,
        "listing_bags": Bag.objects.count(),
        "user_count": User.objects.filter(is_active=True).count(),
        "reasons_count": Reason.objects.filter(is_active=True).count(),
        "c_number_code": CNumberSettings.load().code,
        "theme": _theme(request),
    }
    return render(request, "dcp/home.html", context)


@login_required(login_url="dcp:login")
def set_theme(request):
    """تبديل الثيم (نهاري/ليلي) — بيتحفظ على المستخدم عشان يفضل معاه."""
    theme = (request.POST.get("theme") or "").strip()
    if theme not in ("light", "dark"):
        theme = "dark" if getattr(request.user, "theme", "light") == "light" else "light"
    request.user.theme = theme
    request.user.save(update_fields=["theme"])
    request.session["theme"] = theme
    if request.headers.get("x-requested-with") == "fetch" or request.content_type == "application/json":
        return JsonResponse({"theme": theme})
    nxt = request.POST.get("next") or reverse("dcp:home")
    return redirect(nxt)


def _theme(request):
    """الثيم الحالي: اللي المستخدم اختاره، وإلا نهاري."""
    if not request.user.is_authenticated:
        return "light"
    theme = getattr(request.user, "theme", "") or "light"
    return theme if theme in ("light", "dark") else "light"


@login_required(login_url="dcp:login")
def _church_shift(request):
    """الوردية الحالية (أو اللي في ?report=) لتسجيلات بجزات الكنسه والصناعى."""
    current = rotation.shift_at(timezone.now())
    report = None
    chosen = request.GET.get("report") or ""
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    return report, current


def _church_quantity(text):
    """الكمية: أرقام صحيحة أكبر من صفر، وإلا None."""
    text = (text or "").strip()
    return int(text) if text.isdigit() and int(text) > 0 else None


def _church_totals():
    """أرقام الشاشات: إنتاج الكنسه، التدوير، التسليم للمخزن، وصرف حمض الفسفوريك من كل مصدر."""
    production_total = ChurchBagProduction.objects.aggregate(total=Sum("quantity"))["total"] or 0
    conversion = ChurchIndustrialConversion.objects.aggregate(
        broom=Sum("broom_quantity"), industrial=Sum("industrial_quantity"),
    )
    broom_in = conversion["broom"] or 0
    industrial_out = conversion["industrial"] or 0
    store_delivered = ChurchIndustrialIssue.objects.aggregate(total=Sum("quantity"))["total"] or 0
    acid = {
        row["source"]: row["total"] or 0
        for row in ChurchAcidIssue.objects.values("source").annotate(total=Sum("quantity"))
    }
    acid_broom = acid.get("broom", 0)
    acid_industrial = acid.get("industrial", 0)
    acid_store_waste = acid.get("store_waste", 0)
    acid_floor = acid.get("floor", 0)
    # هادر المخزن وبجزات أرضية الإنتاج: كل واحد رصيد منفصل لوحده، ولسه مفيش
    # تسجيل بيدخّل عليهم، فالمتاح منهم صفر لحد ما مصدرهم يتحدد.
    store_waste_in = 0
    floor_in = 0
    return {
        "production_total": production_total,
        "broom_in_total": broom_in,
        "industrial_out_total": industrial_out,
        "store_delivered_total": store_delivered,
        "acid_total": sum(acid.values()),
        "acid_broom_total": acid_broom,
        "acid_industrial_total": acid_industrial,
        "acid_store_waste_total": acid_store_waste,
        "acid_floor_total": acid_floor,
        "broom_available": production_total - broom_in - acid_broom,
        "industrial_available": industrial_out - store_delivered - acid_industrial,
        "store_waste_available": store_waste_in - acid_store_waste,
        "floor_available": floor_in - acid_floor,
    }


def _church_balance(source, totals=None):
    """المتاح من الرصيد اللي المصدر ده بيتخصم منه."""
    t = totals or _church_totals()
    return {
        "broom": t["broom_available"],
        "industrial": t["industrial_available"],
        "store_waste": t["store_waste_available"],
        "floor": t["floor_available"],
    }.get(source, 0)


@login_required(login_url="dcp:login")
def church_production(request):
    """بجزات الكنسه والصناعى: تلات مربعات، كل مربع بيفتح صفحته."""
    report, current = _church_shift(request)
    return render(request, "dcp/church_production_hub.html", {
        "report": report,
        "shift": current,
        **_church_totals(),
    })


@login_required(login_url="dcp:login")
def church_production_new(request):
    """إنتاج بجزات الكنسه: كمية على وردية — من غير أرقام طن ولا C.

    بياناته لوحدها، مش مربوطة ببجزات المصنع ولا بدورة الأرقام.
    """
    report, current = _church_shift(request)

    if request.method == "POST":
        quantity = _church_quantity(request.POST.get("quantity"))
        if quantity is None:
            messages.error(request, "الكمية أرقام بس، وأكبر من صفر.")
            return redirect("dcp:church_production_new")
        ChurchBagProduction.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            quantity=quantity,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(request, f"اتسجل إنتاج {quantity} بجزة كنسه على وردية {current['group']}-{current['slot']}.")
        return redirect("dcp:church_production_new")

    shift_rows = list(
        ChurchBagProduction.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchBagProduction.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_production.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **_church_totals(),
    })


@login_required(login_url="dcp:login")
def church_industrial_conversion(request):
    """تدوير بجزات الكنسه لصناعى: الكنسه الداخلة والصناعى الناتج على الوردية."""
    report, current = _church_shift(request)

    if request.method == "POST":
        broom = _church_quantity(request.POST.get("broom_quantity"))
        industrial = _church_quantity(request.POST.get("industrial_quantity"))
        if broom is None or industrial is None:
            messages.error(request, "كمية الكنسه الداخلة وكمية الصناعى الناتجة أرقام بس، وأكبر من صفر.")
            return redirect("dcp:church_industrial_conversion")
        broom_available = _church_totals()["broom_available"]
        if broom > broom_available:
            messages.error(
                request,
                f"مينفعش: المتاح من بجزات الكنسه {broom_available} بجزة بس، والكمية المطلوبة للتدوير {broom}.",
            )
            return redirect("dcp:church_industrial_conversion")
        ChurchIndustrialConversion.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            broom_quantity=broom,
            industrial_quantity=industrial,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request,
            f"اتسجل تدوير {broom} بجزة كنسه → {industrial} بجزة صناعى على وردية {current['group']}-{current['slot']}.",
        )
        return redirect("dcp:church_industrial_conversion")

    shift_rows = list(
        ChurchIndustrialConversion.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchIndustrialConversion.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_industrial_conversion.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_broom": sum(row.broom_quantity for row in shift_rows),
        "shift_industrial": sum(row.industrial_quantity for row in shift_rows),
        "all_broom": sum(row.broom_quantity for row in all_rows),
        "all_industrial": sum(row.industrial_quantity for row in all_rows),
        **_church_totals(),
    })


@login_required(login_url="dcp:login")
def church_industrial_issue(request):
    """تسليم البجزات الصناعى للمخزن: كمية بجزات صناعى بتتسلّم للمخزن على الوردية."""
    report, current = _church_shift(request)

    if request.method == "POST":
        quantity = _church_quantity(request.POST.get("quantity"))
        if quantity is None:
            messages.error(request, "الكمية أرقام بس، وأكبر من صفر.")
            return redirect("dcp:church_industrial_issue")
        available = _church_totals()["industrial_available"]
        if quantity > available:
            messages.error(
                request,
                f"مينفعش: المتاح من بجزات الصناعى {available} بجزة بس، والكمية المطلوبة {quantity}.",
            )
            return redirect("dcp:church_industrial_issue")
        ChurchIndustrialIssue.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            quantity=quantity,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request,
            f"اتسلّم {quantity} بجزة صناعى للمخزن على وردية {current['group']}-{current['slot']}.",
        )
        return redirect("dcp:church_industrial_issue")

    shift_rows = list(
        ChurchIndustrialIssue.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchIndustrialIssue.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_industrial_issue.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **_church_totals(),
    })


@login_required(login_url="dcp:login")
def church_acid_issue(request):
    """صرف البجزات لمصنع حمض الفسفوريك: كمية مع المصدر اللي بتتخصم منه."""
    report, current = _church_shift(request)
    sources = dict(CHURCH_ACID_SOURCES)
    totals = _church_totals()
    # كل مصدر في القايمة جنبه المتاح بتاعه دلوقتي — بيتحدث مع كل تحميل للصفحة.
    source_options = [
        (value, f"{label} · المتاح:\u00a0{_church_balance(value, totals)}")
        for value, label in CHURCH_ACID_SOURCES
    ]

    if request.method == "POST":
        source = (request.POST.get("source") or "").strip()
        quantity = _church_quantity(request.POST.get("quantity"))
        if source not in sources:
            messages.error(request, "اختار المصدر اللي البجزات هتتصرف منه.")
            return redirect("dcp:church_acid_issue")
        if quantity is None:
            messages.error(request, "الكمية أرقام بس، وأكبر من صفر.")
            return redirect("dcp:church_acid_issue")
        available = _church_balance(source, totals)
        if quantity > available:
            messages.error(
                request,
                f"مينفعش: المتاح من {sources[source]} {available} بجزة بس، والكمية المطلوبة {quantity}.",
            )
            return redirect("dcp:church_acid_issue")
        ChurchAcidIssue.objects.create(
            date=current["date"],
            report=report,
            shift_no=current["slot"],
            shift_group=current["group"],
            source=source,
            quantity=quantity,
            note=(request.POST.get("note") or "").strip()[:160],
            created_by=request.user,
        )
        messages.success(
            request,
            f"اتصرف {quantity} بجزة لمصنع حمض الفسفوريك من {sources[source]} على وردية {current['group']}-{current['slot']}.",
        )
        return redirect("dcp:church_acid_issue")

    shift_rows = list(
        ChurchAcidIssue.objects.filter(report=report).select_related("created_by")
        if report is not None else []
    )
    all_rows = list(ChurchAcidIssue.objects.select_related("created_by")[:200])
    return render(request, "dcp/church_acid_issue.html", {
        "report": report,
        "shift": current,
        "shift_rows": shift_rows,
        "all_rows": all_rows,
        "sources": CHURCH_ACID_SOURCES,
        "source_options": source_options,
        "shift_total": sum(row.quantity for row in shift_rows),
        "all_total": sum(row.quantity for row in all_rows),
        **totals,
    })


@login_required(login_url="dcp:login")
def store_warehouse(request):
    """المخزن على مستوى المصنع: أرصدة المخزن وسجل اللي دخل واللي خرج — للعرض بس.

    الداخل: سطور التسليم للمخزن (بجزات وشكاير) + تسليم البجزات الصناعى من
    موديول البجزات. الخارج: مرتجع من المخزن. المرتجع بيلغي سطر التسليم نفسه،
    فالرصيد مش بيتخصم منه مرتين — المرتجع بيظهر في سجل الخارج بس.
    """
    current = rotation.shift_at(timezone.now())

    lines = list(
        DeliveryLine.objects.select_related("bag", "sack_group", "delivery")
        .filter(delivery__destination="STORE")
    )
    bag_lines = [line for line in lines if line.bag_id]
    sack_lines = [line for line in lines if line.sack_group_id]
    sacks_in = sum((line.sack_group.sacks_count or 0) for line in sack_lines)

    church_deliveries = list(ChurchIndustrialIssue.objects.all())
    industrial_in = sum(row.quantity for row in church_deliveries)

    returns = list(WarehouseReturn.objects.select_related("bag", "sack_group", "created_by")[:300])

    entries = []
    for line in bag_lines:
        entries.append({
            "when": line.delivery.delivered_at,
            "date": line.delivery.delivered_at.date(),
            "kind": "بجزة",
            "quantity": 1,
            "reference": f"تسليم البجزات للمخزن — {line.bag.label}",
        })
    for line in sack_lines:
        entries.append({
            "when": line.delivery.delivered_at,
            "date": line.delivery.delivered_at.date(),
            "kind": "شكاير",
            "quantity": line.sack_group.sacks_count or 0,
            "reference": "تسليم الشكاير للمخزن",
        })
    for row in church_deliveries:
        entries.append({
            "when": row.created_at,
            "date": row.date,
            "kind": "بجزات صناعى",
            "quantity": row.quantity,
            "reference": "تسليم البجزات الصناعى للمخزن",
        })
    entries.sort(key=lambda row: row["when"], reverse=True)

    exits = []
    for record in returns:
        exits.append({
            "when": record.returned_at,
            "date": record.returned_at.date(),
            "kind": "مرتجع من المخزن — " + ("بجزة" if record.kind == "bag" else "شكاير"),
            "quantity": 1 if record.kind == "bag" else (record.sacks_count or 0),
            "reference": f"طن {record.ton_number}" + (f" · C {record.c_number}" if record.c_number else ""),
        })
    exits.sort(key=lambda row: row["when"], reverse=True)

    balance_rows = [
        {
            "label": "بجزات الكنسة",
            "source": "مفيش تسجيل لدخول بجزات كنسة المخزن",
            "in_total": 0, "out_total": 0, "balance": 0,
        },
        {
            "label": "بجزات الصناعى",
            "source": "تسليم البجزات الصناعى للمخزن (موديول البجزات)",
            "in_total": industrial_in, "out_total": 0, "balance": industrial_in,
        },
        {
            "label": "الشكائر",
            "source": "تسليم الشكاير للمخزن (مجموعات الشكاير)",
            "in_total": sacks_in, "out_total": 0, "balance": sacks_in,
        },
        {
            "label": "بجزات المصنع",
            "source": "تسليم البجزات للمخزن",
            "in_total": len(bag_lines), "out_total": 0, "balance": len(bag_lines),
        },
    ]
    return render(request, "dcp/store_warehouse.html", {
        "shift": current,
        "balance_rows": balance_rows,
        "total_in": sum(row["in_total"] for row in balance_rows),
        "total_out": sum(row["out_total"] for row in balance_rows),
        "total_balance": sum(row["balance"] for row in balance_rows),
        "entries": entries,
        "exits": exits,
        "bags_recorded": Bag.objects.count(),
        "sack_groups_recorded": SackGroup.objects.count(),
        "returns_count": len(returns),
    })


@login_required(login_url="dcp:login")
def church_waste_store(request):
    """هادر مخزن: صفحة فاضية — المحتوى هيتحدد بعدين."""
    return render(request, "dcp/church_placeholder.html", {"title": "هادر مخزن"})


@login_required(login_url="dcp:login")
def church_waste_production(request):
    """هادر إنتاج: صفحة فاضية — المحتوى هيتحدد بعدين."""
    return render(request, "dcp/church_placeholder.html", {"title": "هادر إنتاج"})


@login_required(login_url="dcp:login")
def entries_page(request):
    """شاشة إدخال البيانات — الخمس شاشات جوه التابعة، مش على الرئيسية."""
    return render(request, "dcp/entries.html", {"current_shift": rotation.shift_at(timezone.now())})



# ---------------------------------------------------------------------------
# إنتاج البجزات — شبكة زي الإكسل
# ---------------------------------------------------------------------------

def _grid_cycle_and_start():
    """الدورة ورقم أول بجزة اللي الشبكة هتفتح بيهم.

    الترقيم بيتقسم زي `production.save_rows` بالظبط: آخر رقم في العدّاد + 1،
    ولو عدّى آخر رقم في الخطوة، الدورة اللي بعدها من 1. يعني لو آخر حفظ وقف
    على 10000، الهيدر بيفتح على الدورة الجديدة من 1 — مش على الدورة القديمة
    برقم عدّى الخطوة.
    """
    counter = CNumberSettings.load()
    step = int(counter.tons_per_step or 10000) or 10000
    base = int(counter.current_number or 1)
    raw = max(
        int(counter.tons_counted or 0) + 1,
        production.next_number(Cycle.get_or_create_number(base)),
    )
    rolls, offset = divmod(raw - 1, step)
    cycle = Cycle.get_or_create_number(base + rolls)
    # لو الدورة الجديدة فيها بجزات مسجلة بالفعل، نكمل بعد آخر رقم فيها.
    return cycle, max(offset + 1, production.next_number(cycle))


@login_required(login_url="dcp:login")
def production_grid(request):
    """شاشة إنتاج البجزات: 10 صفوف، لصق من الإكسل، وحفظ واحد للكل."""
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    if report.cycle_day is None and current.get("cycle_day"):
        report.cycle_day = current["cycle_day"]
        report.save(update_fields=["cycle_day"])

    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    can_edit_note = rotation.can_edit_chemical_note(request.user, report)
    window = rotation.window_text(request.user, report)

    # رقم C = العدّاد: بيتقرأ من الإعداد، مش من آخر دورة اتسجلت.
    last_cycle, start_number = _grid_cycle_and_start()

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect("dcp:production")

        cycle_number = (request.POST.get("cycle") or "").strip()
        try:
            cycle_no = int(cycle_number) if cycle_number else last_cycle.number
        except ValueError:
            messages.error(request, "رقم الدورة مش رقم.")
            return redirect("dcp:production")

        cycle = Cycle.get_or_create_number(cycle_no)
        rows = production.read_rows(request.POST)
        next_step = (request.POST.get("next") or "classify").strip()
        detailed = [row for row in rows if production.row_has_details(row)]

        # زر «التصنيف» بيودّي لشاشة التصنيف على طول. لو الشبكة فاضية من التحاليل،
        # مفيش حاجة جديدة تتحفظ — والوردية اللي فيها بجزات محفوظة لازم تتفتح عشان
        # يكمّل تصنيفها. زر «حفظ» بس هو اللي بيقول له اللي ناقص.
        if not detailed and next_step != "stay":
            return redirect("dcp:production_classify")

        if not detailed:
            messages.error(
                request,
                "مفيش حاجة اتحفظت — مفيش تحاليل في أي صف. اكتب السايلو والتحاليل "
                "(M.C، P2O5، F، Cl، Ca) في الصف الأول على الأقل، وبعدها اضغط التصنيف.",
            )
            return render(request, "dcp/production.html", {
                "rows": rows,
                "cycle_number": cycle_no,
                "last_cycle": last_cycle,
                "shift": current,
                "report": report,
                "can_edit": can_edit,
                "edit_reason": cannot_reason,
                "window": window,
                "next_number": production.next_number(cycle),
                "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
                "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
                "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
                "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
                "silos": SILO_CHOICES,
                "properties": PROPERTIES,
                "max_rows": production.MAX_ROWS,
                "saved_errors": True,
            })

        prepared, problems = production.validate_rows(detailed, cycle, current["date"])
        if problems:
            messages.error(request, "مفيش حاجة اتحفظت — " + production.problems_text(problems))
            return render(request, "dcp/production.html", {
                "rows": rows,
                "cycle_number": cycle_no,
                "last_cycle": last_cycle,
                "shift": current,
                "report": report,
                "can_edit": can_edit,
                "edit_reason": cannot_reason,
                "window": window,
                "next_number": production.next_number(cycle),
                "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
                "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
                "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
                "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
                "silos": SILO_CHOICES,
                "properties": PROPERTIES,
                "max_rows": production.MAX_ROWS,
                "saved_errors": True,
            })

        saved = production.save_rows(report, prepared, cycle, request.user)
        total = sum(len(group.bags.all()) for group in saved)
        # الحفظ ممكن يعدّي من دورة لدورة، فبنقول كل الدورات اللي اتكتبت.
        codes = []
        for group in saved:
            if group.cycle.code not in codes:
                codes.append(group.cycle.code)
        cycle_text = codes[0] if len(codes) == 1 else "دورات " + " و".join(codes)
        if next_step == "stay":
            messages.success(
                request,
                f"اتحفظت {len(saved)} عينة و{total} بجزة على الوردية {report.code} — {cycle_text}.",
            )
            return redirect("dcp:production")
        messages.success(
            request,
            f"اتحفظت {len(saved)} عينة و{total} بجزة على الوردية {report.code} — {cycle_text}. "
            "دلوقتي صنّف كل بجزة.",
        )
        return redirect("dcp:production_classify")

    # عدد الصفوف مبقاش بيتسأل: الشيت بيفتح بـSAMPLES_DEFAULT صف والصفوف بتزيد لوحدها.
    rows = production.prefill_rows(
        production.SAMPLES_DEFAULT, start_number, shift_group=current["group"]
    )
    return render(request, "dcp/production.html", {
        "can_set_cycle": getattr(request.user, "role", "") == "manager",
        "rows": rows,
        "cycle_number": last_cycle.number,
        "last_cycle": last_cycle,
        "shift": current,
        "report": report,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "next_number": start_number,
        "tons_per_step": CNumberSettings.load().tons_per_step or 10000,
        "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
        "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
        "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
        "silos": SILO_CHOICES,
        "properties": PROPERTIES,
        "max_rows": production.MAX_ROWS,
    })


def _report_or_current(request):
    """الوردية المطلوبة من الرابط، وإلا وردية الحساب الحالية."""
    chosen = request.GET.get("report") or ""
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
        if report is not None:
            return report
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    return report



ALL_BAGS_CHEM = (
    ("mc", "MC", "M.C"),
    ("p2o5", "P2O5", "P2O5"),
    ("f_ppm", "F", "F"),
    ("cl", "CL", "Cl"),
    ("bd", "BD", "B.D"),
    ("ca", "CA", "Ca"),
)
ALL_BAGS_PER_PAGE = 120


def _chem_value(value):
    """رقم التحليل زي ما بيتكتب في الخانة — فاضي لو مفيش قيمة."""
    if value is None:
        return ""
    return f"{value.normalize():f}"


def _save_all_bags(request):
    """حفظ شاشة «كل البجزات»: تحاليل الممثلة وملاحظاتها، وعلامات بجزاتها.

    الاتجاه واحد: تعديل الممثلة بينزل على بجزاتها ويعيد تصنيفهم، وتعديل
    البجزة (علامات، ارتفاع، ملاحظة) ما بيلمسش تحاليل العينة.
    """
    page_no = request.POST.get("page") or "1"
    if not page_no.isdigit():
        page_no = "1"

    group_ids = set()
    bag_ids = set()
    for key in request.POST:
        match = re.match(r"^group(\d+)_(mc|p2o5|f_ppm|cl|bd|ca|note)$", key)
        if match:
            group_ids.add(int(match.group(1)))
        match = re.match(r"^bag(\d+)_(im|over|color|pick|open_note|mc|p2o5|f_ppm|cl|bd|ca)$", key)
        if match:
            bag_ids.add(int(match.group(1)))

    problems = []
    saved_samples = 0
    reclassified = 0

    groups = list(SampleGroup.objects.filter(pk__in=group_ids).select_related("report"))
    report_allowed = {}
    for group in groups:
        if group.report_id not in report_allowed:
            report_allowed[group.report_id] = rotation.can_edit(request.user, group.report)
        allowed, reason = report_allowed[group.report_id]
        if not allowed:
            problems.append(f"العينة {group.code}: {reason}")

    # الممثلة اللي تحاليلها اتغيّرت بس: الصفوف اللي زي ما هي ما بتبعتش حاجة،
    # فممثلة ناقصة تحاليل ما بتوقفش الحفظ كل مرة.
    chem_post = {}
    edited_groups = []
    for group in groups:
        if not report_allowed.get(group.report_id, (False, ""))[0]:
            continue
        posted = {
            field: (request.POST.get(f"group{group.pk}_{field}") or "").strip()
            for field, _code, _label in ALL_BAGS_CHEM
        }
        changed = False
        for field, _code, _label in ALL_BAGS_CHEM:
            raw = posted[field].replace(",", ".")
            stored = getattr(group, field)
            if raw == "":
                changed = changed or stored is not None
                continue
            try:
                value = Decimal(raw)
            except (InvalidOperation, ValueError):
                changed = True
                continue
            if stored is None or value != stored:
                changed = True
        allow_note = rotation.can_edit_chemical_note(request.user, group.report)
        note = request.POST.get(f"group{group.pk}_note")
        note_changed = note is not None and allow_note and group.note != note.strip()[:200]
        if not changed and not note_changed:
            continue
        if changed:
            for field, _code, _label in ALL_BAGS_CHEM:
                chem_post[f"group{group.pk}_{field}"] = posted[field]
        if note is not None and allow_note:
            chem_post[f"group{group.pk}_note"] = note
        edited_groups.append(group)

    saved_reports = set()
    for report_id in {group.report_id for group in edited_groups}:
        report = DcpReport.objects.filter(pk=report_id).first()
        if report is None:
            continue
        found = production.save_group_edits(
            report, chem_post,
            allow_note=rotation.can_edit_chemical_note(request.user, report),
            user=request.user,
        )
        if found:
            problems.extend(found)
        else:
            saved_reports.add(report_id)
            saved_samples += sum(1 for group in edited_groups if group.report_id == report_id)
    # النتيجة بتتحسب من جديد بس للممثلة اللي تحاليلها اتحفظت فعلًا.
    for group in edited_groups:
        if group.report_id in saved_reports:
            reclassified += production.reclassify_bags(group)

    # علامات وارتفاع وملاحظات البجزات — للصفوف اللي اتبعتت بس.
    bags = list(
        Bag.objects.filter(pk__in=bag_ids).select_related("report", "group", "cycle")
    )
    allowed_bags = []
    for bag in bags:
        allowed, reason = rotation.can_edit(request.user, bag.report)
        if allowed:
            allowed_bags.append(bag)
        else:
            problems.append(f"البجزة {bag.silo} {bag.number}: {reason}")
    saved_bags, bag_problems = production.save_bags_marks(
        allowed_bags, request.POST, allow_note=True, user=request.user
    )
    problems.extend(bag_problems)

    if saved_bags or saved_samples:
        messages.success(request, f"اتحفظ: {saved_samples} ممثلة، {saved_bags} بجزة.")
    if reclassified:
        messages.info(request, f"{reclassified} بجزة اتغيّر تصنيفها مع تحاليل ممثلتها.")
    for problem in problems[:6]:
        messages.error(request, problem)
    return redirect(f"{reverse('dcp:all_bags')}?page={page_no}")


@login_required(login_url="dcp:login")
def all_bags(request):
    """كل البجزات: شيت واحد بكل بجزات المصنع، بنفس شكل «بجزات الوردية».

    من غير فلتر: كل اللي اتسجل من الأحدث للأقدم. صف العينة الممثلة فوق
    بجزاتها بتحاليلها ونتيجتها وملاحظتها الكيميائية، وكل بجزة صف لوحدها
    بعلاماتها وارتفاعها وملاحظاتها. الاتجاه واحد: العينة ← البجزات.
    """
    if request.method == "POST":
        return _save_all_bags(request)

    qs = Bag.objects.select_related("report", "cycle", "group").order_by("-created_at", "-number")
    totals = qs.aggregate(count=Count("id"), kg=Sum("weight_kg"))
    page = Paginator(qs, ALL_BAGS_PER_PAGE).get_page(request.GET.get("page"))
    page_bags = list(page.object_list)

    can_edit_note = rotation.can_edit_chemical_note(request.user)
    report_allowed = {}

    def allowed_for(report):
        if report.pk not in report_allowed:
            report_allowed[report.pk] = rotation.can_edit(request.user, report)
        return report_allowed[report.pk][0]

    # الارتفاع بيظهر بس لما التصنيف النهائي يطلع أصفر أو أخضر — زي شاشة الوردية.
    for bag in page_bags:
        values = bag.values
        final_class = final_classification(
            values, height_for_pick(bag.height_pick),
            bag.im_mark, bag.over_mark, bag.color_mark,
        )
        bag.yg_branch = final_class in ("Y", "G")
        # «الأبيض» مقفول طول ما البجزة حمرا لأي سبب، إلا لو الأحمر جه من
        # علامة R في IM/OVER/COLOR والكيمياء سليمة.
        bag.white_locked = white_locked(
            values, None, bag.im_mark, bag.over_mark, bag.color_mark,
            bag.classification, bag.classification_override or "",
        )

    rows = []
    orphans = []
    by_group = OrderedDict()
    for bag in page_bags:
        if bag.group_id is None:
            bag.can_edit_row = allowed_for(bag.report)
            orphans.append(bag)
        else:
            by_group.setdefault(bag.group_id, []).append(bag)

    group_ids = list(by_group.keys())
    from dcp.models import ChemistryEdit, NoteEdit
    latest_note = {}
    for edit in NoteEdit.objects.filter(group_id__in=group_ids).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_note.setdefault(edit.group_id, edit)
    chem_edits = {}
    for edit in ChemistryEdit.objects.filter(group_id__in=group_ids).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_edits.setdefault(edit.group_id, []).append(edit)

    for group_id, group_bags in by_group.items():
        group = group_bags[0].group
        chemical, _detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        rows.append({
            "group": group,
            "bags": group_bags,
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "note_edit": latest_note.get(group_id),
            # آخر تعديلين بس: الشاشة دي بتعرض المصنع كله، وتاريخ التعديلات
            # الكامل مكانه شيت الوردية.
            "trail_edits": chem_edits.get(group_id, [])[:2],
            "can_edit": allowed_for(group_bags[0].report),
            "can_edit_note": rotation.can_edit_chemical_note(request.user, group_bags[0].report),
        })

    return render(request, "dcp/all_bags.html", {
        "rows": rows,
        "orphans": orphans,
        "page": page,
        "total_bags": totals["count"] or 0,
        "total_tons": trim_decimal(Decimal(totals["kg"] or 0) / Decimal("1000")),
        "can_edit_any": any(row["can_edit"] for row in rows) or any(bag.can_edit_row for bag in orphans),
    })


@login_required(login_url="dcp:login")
def all_bags_export(request):
    """تنزيل «كل البجزات» كملف إكسل — نفس صفوف الشيت ونفس أعمدةها."""
    content = all_bags_workbook()
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="dcp-all-bags-{timezone.localdate():%Y%m%d}.xlsx"'
    )
    return response


@login_required(login_url="dcp:login")
def all_bags_export_pdf(request):
    """تنزيل «كل البجزات» PDF — صفحة لكل وردية بنفس أعمدة الشيت."""
    reports = (
        DcpReport.objects.filter(bags__isnull=False)
        .distinct()
        .order_by("-date", "-shift_no")
    )
    content = pdf.bags_pdf(list(reports), title="كل البجزات")
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="dcp-all-bags-{timezone.localdate():%Y%m%d}.pdf"'
    )
    return response


@login_required(login_url="dcp:login")
def production_classify(request):
    """الخطوة التانية: تصنيف كل بجزة على حدة، وتحاليل عينتها قدامها."""
    current = rotation.shift_at(timezone.now())
    chosen = request.GET.get("report") or request.POST.get("report") or ""
    report = None
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    can_edit_note = rotation.can_edit_chemical_note(request.user, report)
    window = rotation.window_text(request.user, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect(f"{reverse('dcp:production_classify')}?report={report.pk}")
        count, problems = production.save_classification(
            report, request.POST,
            allow_note=rotation.can_edit_chemical_note(request.user),
            user=request.user,
        )
        if problems:
            messages.error(request, "مفيش حاجة اتحفظت — " + " · ".join(problems[:8]))
            return redirect("dcp:production_classify")
        messages.success(request, f"اتحفظ: اتصنّفت {count} بجزة على الوردية {report.code}.")
        return redirect(f"{reverse('dcp:production_classify')}?report={report.pk}")

    from dcp.models import ChemistryEdit, NoteEdit
    latest_note = {}
    for edit in NoteEdit.objects.filter(
        group__report=report
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        latest_note.setdefault(edit.group_id, edit)
    chem_edits = {}
    for edit in ChemistryEdit.objects.filter(
        group__report=report
    ).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_edits.setdefault(edit.group_id, []).append(edit)

    bags, rows, orphans = _classify_rows(
        report, can_edit, can_edit_note,
        latest_note=latest_note, chem_edits=chem_edits,
    )

    return render(request, "dcp/production_classify.html", {
        "shift": current,
        "report_shift": {
            "group": report.shift_group,
            "slot_label": report.shift_label,
            "date": report.date,
        },
        "report": report,
        "bags": bags,
        "rows": rows,
        "orphans": orphans,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "properties": PROPERTIES,
        "chem_fields": production.CHEM_FIELDS,
        "can_edit_note": can_edit_note,
        "empty": not bags,
    })


def _classify_rows(report, can_edit, can_edit_note, latest_note=None, chem_edits=None):
    """صفوف جدول التصنيف: صف العينة الممثلة وفوقه بجزاتها.

    نفس الدالة بتستخدمها شاشة الإدخال وشاشة العرض في البيانات المسجلة، عشان
    الشكل والأرقام يبقوا واحد بالظبط.
    """
    latest_note = latest_note or {}
    chem_edits = chem_edits or {}
    bags = list(report.bags.select_related("group").order_by("number"))

    for bag in bags:
        # الارتفاع بيظهر بس لما التصنيف النهائي (التحليل + علامات IM/OVER/COLOR)
        # يطلع أصفر أو أخضر. أي لون تاني — R أو W أو B أو G+Y — الخانة «—».
        values = bag.values
        final_class = final_classification(
            values, height_for_pick(bag.height_pick),
            bag.im_mark, bag.over_mark, bag.color_mark,
        )
        bag.yg_branch = final_class in ("Y", "G")
        # «الأبيض» مقفول طول ما البجزة حمرا لأي سبب، إلا لو الأحمر جه من
        # علامة R في IM/OVER/COLOR والكيمياء سليمة.
        bag.white_locked = white_locked(
            values, None, bag.im_mark, bag.over_mark, bag.color_mark,
            bag.classification, bag.classification_override or "",
        )

    # صف العينة وفوقه بجزاتها: تحليل واحد للعينة، وكل بجزة صف لوحدها.
    rows = []
    orphans = []
    by_group = OrderedDict()
    for bag in bags:
        if bag.group_id is None:
            orphans.append(bag)
        else:
            by_group.setdefault(bag.group_id, []).append(bag)

    for group_id, group_bags in by_group.items():
        group = group_bags[0].group
        chemical, _detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        rows.append({
            "group": group,
            "bags": group_bags,
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "note_edit": latest_note.get(group_id),
            "trail_edits": chem_edits.get(group_id, []),
            "can_edit": can_edit,
            "can_edit_note": can_edit_note,
        })

    for bag in orphans:
        bag.can_edit_row = can_edit

    return bags, rows, orphans


# ---------------------------------------------------------------------------
# تقرير مصنع DCP
# ---------------------------------------------------------------------------

@login_required(login_url="dcp:login")
def classify_xlsx(request):
    """تنزيل شيت التصنيف — نفس صفوف الشاشة ونفس أعمدةها."""
    report = _report_or_current(request)
    content = classify_workbook(report)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="dcp-sheet-{report.code}.xlsx"'
    return response


@login_required(login_url="dcp:login")
def classify_pdf(request):
    """تنزيل شيت التصنيف PDF — نفس صفوف الشاشة ونفس أعمدةها."""
    report = _report_or_current(request)
    content = pdf.bags_pdf([report])
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="dcp-sheet-{report.code}.pdf"'
    return response


@login_required(login_url="dcp:login")
def report_current(request):
    """بيانات الوردية: بتفتح على وردية الحساب الحالية من غير ما حد يختار."""
    current = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=current["date"],
        shift_no=current["slot"],
        shift_group=current["group"],
        defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
    )
    return redirect("dcp:report_detail", report.pk)


@login_required(login_url="dcp:login")
def report_list(request):
    reports = DcpReport.objects.select_related("created_by").order_by("-date", "-shift_no")
    q = request.GET
    if q.get("date_from"):
        reports = reports.filter(date__gte=q["date_from"])
    if q.get("date_to"):
        reports = reports.filter(date__lte=q["date_to"])
    return render(request, "dcp/reports.html", {
        "reports": reports[:200],
        "filters": q,
        "can_manage": can_manage(request.user),
    })


@login_required(login_url="dcp:login")
def report_new(request):
    """يفتح وردية. المجموعة والخانة بيتحددوا من الساعة — مش باختيار يدوي."""
    current = rotation.shift_at(timezone.now())

    if request.method == "POST":
        try:
            report, created = DcpReport.objects.get_or_create(
                date=current["date"],
                shift_no=current["slot"],
                shift_group=current["group"],
                defaults={"cycle_day": current.get("cycle_day"),
                          "created_by": request.user},
            )
        except (ValueError, IntegrityError):
            messages.error(request, "الوردية دي مسجّلة قبل كده بنفس اليوم.")
            return render(request, "dcp/report_new.html", {"shift": current})

        if not created:
            messages.info(request, "التقرير موجود، فتحناه لك.")
        return redirect("dcp:report_detail", report_id=report.pk)

    return render(request, "dcp/report_new.html", {"shift": current})


@login_required(login_url="dcp:login")
def report_detail(request, report_id):
    report = get_object_or_404(DcpReport, pk=report_id)
    last_cycle = Cycle.objects.order_by("-number").first() or Cycle.default()
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    window = rotation.window_text(request.user, report)

    if request.method == "POST":
        # كل كتابة على الوردية بتتحقق من الدور والوقت هنا، مش في الواجهة بس.
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect("dcp:report_detail", report_id=report.pk)

        action = request.POST.get("action") or ""

        if action == "update_group":
            return _update_group(request, report)

        if action == "delete_group":
            group = get_object_or_404(SampleGroup, pk=request.POST.get("group_id"), report=report)
            try:
                with transaction.atomic():
                    # البجزات بتمشي مع المجموعة — مفيش بجزة تفضل من غير أب.
                    for bag in list(group.bags.all()):
                        bag.delete()
                    group.delete()
            except ProtectedError:
                messages.error(
                    request,
                    _t("مش ممكن الحذف: في حركات (تحميل أو تجهيز أو تسليم أو شكاير) مربوطة بأرقام البجزات دي."),
                )
                return redirect("dcp:report_detail", report_id=report.pk)
            messages.success(request, "المجموعة اتشالت.")
            return redirect("dcp:report_detail", report_id=report.pk)

        if action == "delete_report":
            try:
                report.delete()
            except ProtectedError:
                messages.error(
                    request,
                    _t("مش ممكن حذف الوردية: في حركات (تحميل أو تجهيز أو تسليم أو شكاير) مربوطة بأرقامها."),
                )
                return redirect("dcp:report_detail", report_id=report.pk)
            messages.success(request, "الوردية اتشالت بكل اللي فيها.")
            return redirect("dcp:reports")

    groups = report.groups.select_related("cycle", "rc_reason", "wc_reason").prefetch_related(
        "bags__rc_reason", "bags__wc_reason", "bags__physical_cause"
    )
    from dcp.models import ChemistryEdit, NoteEdit
    edits_by_group = {}
    for edit in NoteEdit.objects.filter(group__report=report).select_related("edited_by").order_by("-edited_at", "-id"):
        edits_by_group.setdefault(edit.group_id, []).append(edit)
    chem_by_group = {}
    for edit in ChemistryEdit.objects.filter(group__report=report).select_related("edited_by").order_by("-edited_at", "-id"):
        chem_by_group.setdefault(edit.group_id, []).append(edit)
    group_rows = []
    for group in groups:
        trail = edits_by_group.get(group.pk, [])
        chemical, detail = evaluate(group.values, None)
        rc_codes, wc_codes = compose_codes(group.values, None, "", "", "")
        group_rows.append({
            "group": group,
            "bags": list(group.bags.all()),
            "detail": detail,
            "classification": chemical,
            "rc_codes": rc_codes or "—",
            "wc_codes": wc_codes or "—",
            "cells": [
                (field, code, group.values.get(code))
                for field, code, _label, _trail in production.CHEM_FIELDS
            ],
            "note_edit": trail[0] if trail else None,
            "note_edits": trail,
            "chem_edits": chem_by_group.get(group.pk, []),
        })

    orphans = report.bags.filter(group__isnull=True)

    context = {
        "report": report,
        "group_rows": group_rows,
        "orphans": orphans,
        "cycles": Cycle.objects.order_by("number"),
        "last_cycle": last_cycle,
        "next_number": _next_number(last_cycle),
        "silos": SILO_CHOICES,
        "reasons_r": Reason.objects.filter(kind=Reason.KIND_R, is_active=True),
        "reasons_w": Reason.objects.filter(kind=Reason.KIND_W, is_active=True),
        "physical": Reason.objects.filter(kind=Reason.KIND_PHYS, is_active=True),
        "batches": report.batches.all(),
        "can_manage": can_manage(request.user),
        "properties": PROPERTIES,
        "edit_open": can_edit,
        "edit_reason": cannot_reason,
        "edit_window": window,
    }
    return render(request, "dcp/report_detail.html", context)


def _next_number(cycle):
    if cycle is None:
        return 1
    last = Bag.objects.filter(cycle=cycle).aggregate(Max("number"))["number__max"] or 0
    return last + 1


def _dec(value):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return Decimal(value.replace("٫", "."))
    except (InvalidOperation, AttributeError):
        return None



def _update_group(request, report):
    """حفظ بجزات مجموعة واحدة مرة واحدة، مع رسالة باللي ناقص لكل بجزة."""
    group = get_object_or_404(SampleGroup, pk=request.POST.get("group_id"), report=report)
    bags = list(group.bags.all())
    problems = []
    changed = []

    for bag in bags:
        prefix = f"bag-{bag.pk}-"
        silo = (request.POST.get(prefix + "silo") or "").strip()
        pick = (request.POST.get(prefix + "pick") or "").strip().upper()
        physical_id = request.POST.get(prefix + "physical") or None
        override = (request.POST.get(prefix + "override") or "").strip()
        is_im = request.POST.get(prefix + "im") == "on"

        p2o5 = group.p2o5
        yg_branch = p2o5 is not None and p2o5 > Decimal("40.5")
        if yg_branch:
            pick = pick if pick in ("Y", "G") else "Y"
        else:
            pick = ""
        height = height_for_pick(pick)

        bag.silo = silo or bag.silo
        bag.height_pick = pick
        bag.height_cm = None
        bag.physical_cause_id = physical_id
        bag.classification_override = override
        bag.is_im = is_im

        classification = classify_bag(bag)
        bag.classification = classification
        # R-C و W-C بيتحسبوا من الكيمياء، مش من إدخال يدوي.
        bag.rc_codes, bag.wc_codes = compose_codes(
            group.values, height, bag.im_mark, bag.over_mark, bag.color_mark
        )

        missing = missing_reasons(bag, classification)
        if missing:
            problems.append(f"{bag.label}: ناقص " + "، ".join(missing))
        else:
            changed.append(bag)

    if problems:
        messages.error(
            request,
            "الحفظ اترفض — " + " · ".join(problems),
        )
        return redirect("dcp:report_detail", report_id=report.pk)

    with transaction.atomic():
        for bag in changed:
            bag.save()
    messages.success(request, f"بجزات {group.code} اتحفظت ({len(changed)} بجزة).")
    return redirect("dcp:report_detail", report_id=report.pk)


# ---------------------------------------------------------------------------
# حدود المواصفة
# ---------------------------------------------------------------------------

@login_required(login_url="dcp:login")
def spec(request):
    """المواصفة: ورقة المواصفة فوق، وتحتها كارتين — البجزات، وتعبئة الشكاير."""
    can_edit = can_manage(request.user)

    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        if request.POST.get("action") == "sheet":
            upload = request.FILES.get("sheet")
            if upload is None:
                messages.error(request, "اختار صورة الأول.")
                return redirect("dcp:spec")
            if not (upload.content_type or "").startswith("image/"):
                messages.error(request, "الملف لازم يكون صورة.")
                return redirect("dcp:spec")
            SpecSheet.objects.create(
                image=upload.read(),
                content_type=upload.content_type or "image/png",
                uploaded_by=request.user,
            )
            messages.success(request, "صورة المواصفة اتحدّثت.")
            return redirect("dcp:spec")
        # أي تعديل حدود بيتبعت من صفحة البجزات
        return spec_bags(request)

    return render(request, "dcp/spec_hub.html", {
        "can_edit_spec": can_edit,
        "sheet": SpecSheet.latest(),
        "packing_spec": PackingSpec.current(),
    })


@login_required(login_url="dcp:login")
def spec_bags(request):
    """المواصفة: كل الأدوار تقراها، والأدمن والمدير ورئيس القسم بس هما اللي بيغيّروا فيها."""
    can_edit = can_manage(request.user)

    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)

        if request.POST.get("action") == "sheet":
            upload = request.FILES.get("sheet")
            if upload is None:
                messages.error(request, "اختار صورة الأول.")
                return redirect("dcp:spec_bags")
            if not (upload.content_type or "").startswith("image/"):
                messages.error(request, "الملف لازم يكون صورة.")
                return redirect("dcp:spec_bags")
            SpecSheet.objects.create(
                image=upload.read(),
                content_type=upload.content_type or "image/png",
                uploaded_by=request.user,
            )
            messages.success(request, "صورة المواصفة اتحدّثت.")
            return redirect("dcp:spec_bags")

        prop = (request.POST.get("property") or "").strip()
        effective_from = request.POST.get("effective_from") or ""
        min_value = _dec(request.POST.get("min_value"))
        max_value = _dec(request.POST.get("max_value"))

        missing = []
        if prop not in PROPERTY_CODES:
            missing.append("الخاصية")
        if not effective_from:
            missing.append("تاريخ السريان")
        if min_value is None and max_value is None:
            missing.append("حد أدنى أو حد أقصى")
        if min_value is not None and max_value is not None and min_value > max_value:
            missing.append("ترتيب الحدين (الأدنى أكبر من الأقصى)")
        if missing:
            messages.error(request, "ناقص: " + "، ".join(missing))
            return redirect("dcp:spec_bags")

        _limit, created = SpecLimit.objects.update_or_create(
            property=prop,
            effective_from=effective_from,
            defaults={
                "min_value": min_value,
                "max_value": max_value,
                "note": (request.POST.get("note") or "").strip(),
                "created_by": request.user,
            },
        )
        messages.success(
            request,
            ("حد جديد اتسجل" if created else "حد بنفس تاريخ السريان اتحدّث")
            + f" — {PROPERTY_LABELS[prop]} من {effective_from}.",
        )
        return redirect("dcp:spec_bags")

    rows = []
    for code in PROPERTY_CODES:
        history = list(SpecLimit.objects.filter(property=code).order_by("-effective_from"))
        rows.append({
            "code": code,
            "label": PROPERTY_LABELS[code],
            "unit": PROPERTY_UNITS[code],
            "history": history,
            "current": SpecLimit.for_date(code, timezone.localdate()),
        })

    return render(request, "dcp/spec.html", {
        "rows": rows,
        "properties": PROPERTIES,
        "today": timezone.localdate(),
        "can_edit_spec": can_edit,
        "sheet": SpecSheet.latest(),
    })


@login_required(login_url="dcp:login")
def spec_sheet(request):
    """صورة المواصفة المرفوعة (لو فيه)."""
    sheet = SpecSheet.latest()
    if sheet is None:
        return redirect("/static/branding/spec/class-rules.png")
    response = HttpResponse(bytes(sheet.image), content_type=sheet.content_type or "image/png")
    response["Cache-Control"] = "no-cache"
    return response


@login_required(login_url="dcp:login")
def limits(request):
    """الرابط القديم — بيودي على صفحة المواصفة."""
    return redirect("dcp:spec")


# ---------------------------------------------------------------------------
# أسباب R-C و W-C
# ---------------------------------------------------------------------------

@login_required(login_url="dcp:login")
def reasons(request):
    if request.method == "POST":
        if not can_manage(request.user):
            messages.error(request, "قايمة الأسباب بيحدّثها رئيس القسم.")
            return redirect("dcp:reasons")
        kind = (request.POST.get("kind") or "").strip()
        code = (request.POST.get("code") or "").strip()
        label = (request.POST.get("label") or "").strip()
        if kind not in (Reason.KIND_R, Reason.KIND_W, Reason.KIND_PHYS):
            messages.error(request, "ناقص: النوع")
        elif not code:
            messages.error(request, "ناقص: الكود")
        else:
            _obj, created = Reason.objects.update_or_create(
                kind=kind, code=code, defaults={"label": label, "is_active": True}
            )
            messages.success(request, "السبب اتسجل." if created else "السبب اتحدّث.")
        return redirect("dcp:reasons")

    return render(request, "dcp/reasons.html", {
        "groups": [
            ("أسباب الأحمر (R-C)", Reason.objects.filter(kind=Reason.KIND_R).order_by("code")),
            ("أسباب الأبيض (W-C)", Reason.objects.filter(kind=Reason.KIND_W).order_by("code")),
            ("أسباب فيزيائية", Reason.objects.filter(kind=Reason.KIND_PHYS).order_by("code")),
        ],
        "kind_choices": Reason.KIND_CHOICES,
        "can_manage": can_manage(request.user),
    })


@login_required(login_url="dcp:login")
def cnumber_settings(request):
    """إعداد ترقيم رقم C: رقم البداية، الرقم الحالي، وكل كام طن يزيد."""
    counter = CNumberSettings.load()
    if request.method == "POST":
        if not can_manage(request.user):
            messages.error(request, "إعداد الترقيم بيظبطه رئيس القسم.")
            return redirect("dcp:cnumber_settings")
        try:
            start_number = int((request.POST.get("start_number") or "").strip())
            current_number = int((request.POST.get("current_number") or "").strip())
            tons_per_step = int((request.POST.get("tons_per_step") or "").strip())
            tons_counted = Decimal((request.POST.get("tons_counted") or "0").strip() or "0")
        except (ValueError, ArithmeticError):
            messages.error(request, "الأرقام لازم تكون أرقام صحيحة.")
            return redirect("dcp:cnumber_settings")
        if min(start_number, current_number, tons_per_step) < 1:
            messages.error(request, "مفيش أرقام أقل من 1.")
            return redirect("dcp:cnumber_settings")
        if current_number < start_number:
            messages.error(request, "الرقم الحالي مش أقل من رقم البداية.")
            return redirect("dcp:cnumber_settings")
        if tons_counted < 0:
            messages.error(request, "الطن المتراكم مش أقل من صفر.")
            return redirect("dcp:cnumber_settings")
        counter.start_number = start_number
        counter.current_number = current_number
        counter.tons_per_step = tons_per_step
        counter.tons_counted = tons_counted
        counter.save()
        Cycle.get_or_create_number(current_number)
        messages.success(request, f"الترقيم اتظبط على {counter.code}.")
        return redirect("dcp:cnumber_settings")

    total_tons = Bag.objects.aggregate(total=Sum("weight_kg"))["total"] or 0
    remaining = float(counter.tons_per_step) - float(counter.tons_counted or 0)
    # أول رقم بجزة في الخطوة الحالية = الطن المتراكم + 1، ولو الخطوة خلصت يبدأ من 1.
    next_bag = int(counter.tons_counted or 0) + 1
    if next_bag > int(counter.tons_per_step or 10000):
        next_bag = 1
    return render(request, "dcp/cnumber.html", {
        "counter": counter,
        "next_bag": next_bag,
        "remaining": f"{remaining:g}",
        "counted": f"{float(counter.tons_counted or 0):g}",
        "total_tons": f"{float(total_tons) / 1000.0:g}",
        "can_manage": can_manage(request.user),
        "by_number": (
            Bag.objects.values("c_number")
            .annotate(total=Count("id"))
            .order_by("-c_number")[:10]
        ),
    })


# ---------------------------------------------------------------------------
# التحليل
# ---------------------------------------------------------------------------

def _filters(request):
    q = request.GET
    today = timezone.localdate()
    date_from = q.get("date_from") or str(today - timedelta(days=30))
    date_to = q.get("date_to") or str(today)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "cycle": q.get("cycle") or "",
        "shift_no": q.get("shift_no") or "",
        "silo": q.get("silo") or "",
        "classification": q.get("classification") or "",
        "window_days": q.get("window_days") or "30",
    }


def _as_date(value):
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return timezone.localdate()


def _rows_from_db(filters):
    qs = Bag.objects.select_related("group", "report", "cycle", "batch").filter(
        report__date__gte=filters["date_from"],
        report__date__lte=filters["date_to"],
    )
    if filters["cycle"]:
        qs = qs.filter(cycle__number=filters["cycle"])
    if filters["shift_no"]:
        qs = qs.filter(report__shift_no=filters["shift_no"])
    if filters["silo"]:
        qs = qs.filter(silo=filters["silo"])
    if filters["classification"]:
        qs = qs.filter(classification=filters["classification"])

    rows = []
    for bag in qs.order_by("report__date", "report__shift_no", "number"):
        rows.append({
            "date": bag.report.date,
            "shift_no": bag.report.shift_no,
            "shift_group": bag.report.shift_group,
            "silo": bag.silo,
            "group_id": bag.group_id,
            "group_code": bag.group.code if bag.group_id else "",
            "values": bag.group.values if bag.group_id else {},
            "classification": bag.classification,
            "weight_kg": float(bag.weight_kg or 0),
            "batch": bag.batch.code if bag.batch_id else "",
            "number": bag.number,
        })
    return rows


def _demo_rows():
    """بيانات تجريبية للمعاينة بس — مش بتتحفظ في قاعدة البيانات.

    نفس شكل تقرير المصنع: 12 عينة مركبة في الوردية، وكل عينة 5 بجزات.
    """
    rng = random.Random(20261221)
    rows = []
    today = timezone.localdate()
    group_seq = 4800
    for day_offset in range(27, -1, -1):
        day = today - timedelta(days=day_offset)
        for shift_no in (1, 2, 3):
            # المجموعة بتتحدد من دورة الورديات الحقيقية — زي الشغل الفعلي
            shift_start, _shift_end = rotation.shift_bounds(day, shift_no)
            shift_group = rotation.shift_at(shift_start)["group"] if shift_start else "C"
            for _ in range(12):
                group_seq += 1
                # خواص مترابطة زي الكيمياء الحقيقية: الرطوبة بتنزّل P2O5،
                # والكثافة بتطلع مع الرطوبة، والكلور بيعلى مع الرطوبة.
                mc = round(rng.gauss(2.4, 0.35), 2)
                p2o5 = round(41.3 - 1.6 * (mc - 2.4) + rng.gauss(0, 0.28), 2)
                ca = round(26.6 + 0.9 * (p2o5 - 41.3) + rng.gauss(0, 0.30), 2)
                cl = round(abs(0.35 + 0.45 * (mc - 1.8) + rng.gauss(0, 0.07)), 3)
                f_ppm = int(1480 - 210 * (p2o5 - 41.3) + rng.gauss(0, 70))
                bd = round(1.02 + 0.03 * (mc - 2.4) + rng.gauss(0, 0.012), 3)
                values = {"MC": mc, "P2O5": p2o5, "F": f_ppm, "CL": cl, "BD": bd, "CA": ca}
                silo = rng.choice("ABCS")
                height = rng.choice([98, 104, 108, 112])
                classification, _ = evaluate(values, height)
                for k in range(5):
                    rows.append({
                        "date": day,
                        "shift_no": shift_no,
                        "shift_group": shift_group,
                        "silo": silo,
                        "group_id": f"demo-{group_seq}",
                        "group_code": f"{shift_group}({group_seq}){silo}",
                        "values": values,
                        "classification": classification,
                        "weight_kg": 1000.0,
                        "batch": f"B{day.strftime('%d%m')}{shift_no}",
                        "number": group_seq * 5 + k,
                    })
    return rows


class _DemoLimit:
    """حد مواصفة للمعاينة بس."""

    def __init__(self, min_value, max_value, effective_from):
        self.min_value = min_value
        self.max_value = max_value
        self.effective_from = effective_from


DEMO_LIMITS = {
    "MC": _DemoLimit(0, 3, "2026-01-01"),
    "P2O5": _DemoLimit(39, 41.5, "2026-01-01"),
    "F": _DemoLimit(0, 1600, "2026-01-01"),
    "CL": _DemoLimit(0, 1, "2026-01-01"),
    "BD": _DemoLimit(0, 1.1, "2026-01-01"),
    "CA": _DemoLimit(26, 27, "2026-01-01"),
}


def _p_text(p):
    """احتمال بصيغة مقروءة."""
    if p is None:
        return "—"
    if p < 0.001:
        return "أقل من 0.001"
    return f"{p:.3f}"


def build_phase2(ordered_groups):
    """المرحلة التانية: مقارنة الورديات والسيلوهات، الارتباطات، والزمن والميزان."""
    # ---- المقارنة: وردية وسايلو وتصنيف ----
    def _compare(key, labels, order=None):
        out = []
        for code in PROPERTY_CODES:
            labeled = []
            buckets = OrderedDict()
            for group in ordered_groups:
                value = group["values"].get(code)
                if value is None:
                    continue
                label = group.get(key) or ""
                buckets.setdefault(label, []).append(value)
            for label in (order or sorted(buckets.keys())):
                if label in buckets:
                    labeled.append((label, buckets[label]))
            result = stats.compare_groups(labeled)
            anova = result.get("anova")
            kruskal = result.get("kruskal")
            out.append({
                "code": code,
                "label": PROPERTY_LABELS[code],
                "unit": PROPERTY_UNITS[code],
                "result": result,
                "verdict": result["verdict"],
                "primary": ("ANOVA" if result.get("primary") == "anova" else
                            (_t("كروسكال-واليس") if result.get("primary") == "kruskal" else "—")),
                "all_normal": result.get("all_normal"),
                "anova_text": (f"F = {anova['f']:.2f} · df {anova['df1']}/{anova['df2']} · p = {_p_text(anova['p'])}"
                               if anova else "—"),
                "kruskal_text": (f"H = {kruskal['h']:.2f} · df {kruskal['df']} · p = {_p_text(kruskal['p'])}"
                                 if kruskal else "—"),
                "svg": charts.box_svg(
                    [{"label": g["label"], "box": g["box"]} for g in result["groups"]],
                    unit=PROPERTY_UNITS[code],
                ) if result["groups"] else "",
                "anova_p": _p_text(result["anova"]["p"]) if result.get("anova") else "—",
                "kruskal_p": _p_text(result["kruskal"]["p"]) if result.get("kruskal") else "—",
            })
        return out

    shift_order = [code for code, _label in SHIFT_GROUP_CHOICES]
    silo_order = [code for code, _label in SILO_CHOICES]
    class_order = [code for code, _label in CLASS_CHOICES]
    compare_shift = _compare("shift_group", None, shift_order)
    compare_silo = _compare("silo", None, silo_order)
    compare_class = _compare("classification", None, class_order)

    # ---- الارتباطات ----
    series = {}
    for code in PROPERTY_CODES:
        series[code] = [g["values"].get(code) for g in ordered_groups]

    pairs = []
    for i, code_a in enumerate(PROPERTY_CODES):
        for code_b in PROPERTY_CODES[i + 1:]:
            pe = stats.pearson(series[code_a], series[code_b])
            sp = stats.spearman(series[code_a], series[code_b])
            pairs.append({
                "a": PROPERTY_LABELS[code_a],
                "b": PROPERTY_LABELS[code_b],
                "r": pe["r"],
                "r_text": f"{pe['r']:.3f}" if pe["r"] is not None else "—",
                "p_text": _p_text(pe["p"]),
                "rho": sp["rho"],
                "rho_text": f"{sp['rho']:.3f}" if sp["rho"] is not None else "—",
                "rho_p_text": _p_text(sp["p"]),
                "n": pe["n"],
                "strength": stats.strength(pe["r"]),
                "significant": (pe["p"] is not None and pe["p"] < 0.05),
            })
    pairs_sorted = sorted(
        [p for p in pairs if p["r"] is not None],
        key=lambda p: -abs(p["r"]),
    )
    scatters = []
    for pair in pairs_sorted[:3]:
        code_a = next(c for c in PROPERTY_CODES if PROPERTY_LABELS[c] == pair["a"])
        code_b = next(c for c in PROPERTY_CODES if PROPERTY_LABELS[c] == pair["b"])
        scatters.append({
            "a": pair["a"],
            "b": pair["b"],
            "r_text": pair["r_text"],
            "svg": charts.scatter_svg(
                [(x, y) for x, y in zip(series[code_a], series[code_b]) if x is not None and y is not None],
                x_label=pair["a"], y_label=pair["b"],
            ),
        })

    correlations = {
        "pairs": pairs_sorted,
        "all_pairs": len(pairs),
        "scatters": scatters,
        "enough": len(ordered_groups) >= 3,
        "note": "" if len(ordered_groups) >= 3 else "أقل من 3 عينات ممثلة — الارتباط مش محسوب.",
    }

    # ---- الزمن وميزان المواد: اللي ينفع النهارده واللي مستني بيانات ----
    timing = {
        "available": False,
        "have": [
            _t("وقت إنشاء كل بجزة (تاريخ الوردية ووقتها) — بيتسجل من أول يوم."),
        ],
        "needs": [
            _t("وقت التعبئة لكل بجزة (لما البجزة تتفتح للتعبئة)."),
            _t("وقت التسليم للمخزن لكل بجزة أو شكارة."),
            _t("وقت التجهيز لكل بجزة."),
            _t("وقت التحميل لكل بجزة أو شكارة، مع العميل والدولة."),
        ],
        "note": _t("من غير أوقات الحركات الأربعة مفيش زمن دورة يتحسب، ومفيش عمر للرصيد الراكد."),
    }
    balance = {
        "available": False,
        "needs": [
            _t("المسلَّم للمخزن (بجزات وطن)."),
            _t("المعبأ (شكاير وطن)."),
            _t("المحمّل (بجزات وشكاير وطن، بالعميل والدولة)."),
            _t("الكنسة ككمية منفصلة: منتجة، محمّلة، ومسلَّمة لمصنع تاني."),
        ],
        "note": _t("المنتج بيتحسب من البجزات المسجلة. باقي أطراف الميزان محتاجة حركات التسليم والتعبئة والتحميل والكنسة، ودي لسه مش موجودة في البرنامج."),
    }

    return {
        "compare_shift": compare_shift,
        "compare_silo": compare_silo,
        "compare_class": compare_class,
        "correlations": correlations,
        "timing": timing,
        "balance": balance,
    }


def build_analysis(rows, filters, demo=False):
    """يبني كل أقسام التحليل من صفوف البجزات — نفس الكود للبيانات الحقيقية والتجريبية."""
    date_to = _as_date(filters["date_to"])
    limits_for_day = DEMO_LIMITS if demo else SpecLimit.limits_for_date(date_to)

    # العينة الممثلة عينة واحدة: قيمة واحدة لكل مجموعة
    groups = OrderedDict()
    for row in rows:
        key = row["group_id"]
        if key is None or key == "":
            continue
        if key not in groups:
            groups[key] = {
                "date": row["date"],
                "shift_no": row["shift_no"],
                "shift_group": row.get("shift_group") or "",
                "silo": row["silo"],
                "code": row["group_code"],
                "values": row["values"],
                "classification": row.get("classification") or "",
            }

    ordered_groups = sorted(groups.values(), key=lambda g: (g["date"], g["shift_no"], g["code"] or ""))

    property_rows = []
    for code in PROPERTY_CODES:
        values = [g["values"].get(code) for g in ordered_groups]
        values = [v for v in values if v is not None]
        desc = stats.describe(values)
        suff = stats.sufficiency(desc["n"])
        chart = stats.imr(values) if suff["show_stats"] else None
        limit = limits_for_day.get(code)
        property_rows.append({
            "code": code,
            "label": PROPERTY_LABELS[code],
            "unit": PROPERTY_UNITS[code],
            "stats": desc,
            "suff": suff,
            "imr": chart,
            "svg": charts.line_svg(
                [{"name": code, "values": chart["values"], "color": "#1e448d"}] if chart else [],
                labels=[str(g["date"]) for g in ordered_groups][:len(chart["values"])] if chart else None,
                center=chart["center"] if chart else None,
                ucl=chart["ucl"] if chart else None,
                lcl=chart["lcl"] if chart else None,
                sigma_lines=[chart["center"] + 2 * chart["sigma_within"], chart["center"] - 2 * chart["sigma_within"]] if chart and chart.get("sigma_within") else (),
                alerts=chart["alert_points"] if chart else (),
                unit=PROPERTY_UNITS[code],
            ) if chart else "",
            "limit": limit,
        })

    # المطابقة: نسبة التصدير من إجمالي البجزات
    total_bags = len(rows)
    disp_counts = defaultdict(int)
    for row in rows:
        disp_counts[DISPOSITION.get(row["classification"], "")] += 1
    conforming = disp_counts.get("EXP", 0)
    conformance = (conforming / total_bags) if total_bags else None

    # القدرة: على اليوم كله بس، ومن 21 عينة وطالع
    by_day_groups = defaultdict(list)
    for group in ordered_groups:
        by_day_groups[group["date"]].append(group)

    capability_rows = []
    for day, day_groups in sorted(by_day_groups.items(), key=lambda kv: kv[0]):
        n = len(day_groups)
        row = {"date": day, "n": n, "suff": stats.sufficiency(n), "properties": []}
        for code in PROPERTY_CODES:
            values = [g["values"].get(code) for g in day_groups if g["values"].get(code) is not None]
            limit = limits_for_day.get(code)
            cap = None
            if row["suff"]["show_capability"] and limit is not None and values:
                cap = stats.capability(values, limit.min_value, limit.max_value)
            row["properties"].append({
                "code": code,
                "label": PROPERTY_LABELS[code],
                "cap": cap,
            })
        capability_rows.append(row)

    # باريتو التصنيفات
    pareto = stats.pareto([row["classification"] for row in rows])

    # خريطة p لنسبة غير G — لكل يوم
    day_bad = defaultdict(int)
    day_n = defaultdict(int)
    for row in rows:
        day_n[row["date"]] += 1
        if row["classification"] != "G":
            day_bad[row["date"]] += 1
    p_rows = [(str(day), day_bad[day], day_n[day]) for day in sorted(day_n.keys())]
    pchart = stats.p_chart(p_rows)

    # الإنتاج: يوم / وردية / سايلو / باتش
    def _tons(predicate):
        return sum(r["weight_kg"] for r in rows if predicate(r)) / 1000.0

    day_tons = defaultdict(float)
    shift_tons = defaultdict(float)
    silo_tons = defaultdict(float)
    batch_tons = defaultdict(float)
    for row in rows:
        tons = row["weight_kg"] / 1000.0
        day_tons[row["date"]] += tons
        shift_tons[row["shift_no"]] += tons
        silo_tons[row["silo"]] += tons
        batch_tons[row["batch"] or _t("بدون باتش")] += tons

    day_series = sorted(day_tons.items(), key=lambda kv: kv[0])
    fit = stats.trend([v for _d, v in day_series])

    month_tons = defaultdict(float)
    for day, tons in day_tons.items():
        month_tons[day.strftime("%Y-%m")] += tons
    month_rows = sorted(month_tons.items())

    production = {
        "total": _tons(lambda r: True),
        "by_day": [{"label": str(d), "value": v} for d, v in day_series],
        "by_shift": [{"label": str(dict(SHIFT_CHOICES).get(s, s)), "value": shift_tons[s]} for s in (1, 2, 3)],
        "by_silo": [{"label": s, "value": silo_tons[s]} for s, _ in SILO_CHOICES],
        "by_batch": sorted(
            [{"label": b, "value": v} for b, v in batch_tons.items()],
            key=lambda r: -r["value"],
        )[:12],
        "trend_svg": charts.trend_svg([str(d) for d, _v in day_series],
                                      [v for _d, v in day_series], fit["points"], unit="طن"),
        "month_rows": [{"label": m, "value": v} for m, v in month_rows],
        "month_change": None,
    }
    if len(month_rows) >= 2:
        last, prev = month_rows[-1][1], month_rows[-2][1]
        if prev:
            production["month_change"] = (last - prev) / prev

    phase2 = build_phase2(ordered_groups)

    return {
        "groups_count": len(ordered_groups),
        "bags_count": total_bags,
        "properties": property_rows,
        "conformance": conformance,
        "conforming": conforming,
        "disp_counts": dict(disp_counts),
        "disp_labels": DISPOSITION_LABELS,
        "capability_rows": capability_rows,
        "pareto": pareto,
        "pareto_svg": charts.bars_svg(pareto["rows"]),
        "pchart": pchart,
        "pchart_svg": charts.pchart_svg(pchart["rows"], pchart["center"]),
        "production": production,
        "limits": limits_for_day,
        "limits_missing": [c for c in PROPERTY_CODES if c not in limits_for_day],
        "phase2": phase2,
        "produced_tons": production["total"],
        "produced_bags": total_bags,
    }


ENTRY_SCREENS = {
    "loading": {
        "name": "إدخال بيانات التحميل",
        "name_en": "Loading entry",
        "hint": "أرقام البجزات والشكاير اللي بتتحمّل، وبيانات الشحنة والعميل والدولة.",
        "notes": [
            "بيتغذّى منه نموذج التحميل EV-QC-P-10-F-08.",
            "بياخد أرقام كل حاجة: البجزات والشكاير.",
            "بيرفض رقم مش متجهّز، أو متحمّل قبل كده، أو من تصنيف تاني.",
        ],
    },
    "preparation": {
        "name": "التجهيز",
        "name_en": "Preparation",
        "hint": "الشكاير المتجهزة لكل باتش، والمتجهّز مقابل المسلَّم.",
        "notes": [
            "بيغذّي سؤال المتجهّز مقابل المسلَّم والفارق اللي في النص.",
            "محتاج تحديد: الشكارة بتتجهز إمتى، وبأي رقم، وبتربط بأي باتش.",
        ],
    },
    "return_store": {
        "name": "مرتجع من المخزن",
        "name_en": "Return from warehouse",
        "hint": "رجوع بجزات من المخزن — الشكل والحقول لسه بتتحدد.",
        "notes": [
            "الحقول والحركة لسه مش محددة، والشاشة دي مكان فاضي مقصود.",
            "اللي مطلوب فيها هيتحدد بعدين، ومش هيتخترع من نفسه.",
        ],
    },
    "return_customers": {
        "name": "مرتجع من العملاء",
        "name_en": "Return from customers",
        "hint": "رجوع من العملاء — الشكل والحقول لسه بتتحدد.",
        "notes": [
            "الحقول والحركة لسه مش محددة، والشاشة دي مكان فاضي مقصود.",
            "اللي مطلوب فيها هيتحدد بعدين، ومش هيتخترع من نفسه.",
        ],
    },
    "production": {
        "name": "الإنتاج",
        "name_en": "Production",
        "hint": "تقرير مصنع DCP — C-1-10.",
        "notes": [],
    },
    "delivery": {
        "name": "التسليم",
        "name_en": "Delivery",
        "hint": "البجزات المسلَّمة للمخزن، لكل تصنيف وباتش ووردية.",
        "notes": [
            "بيغذّي المسلَّم في ميزان المواد.",
            "محتاج تحديد: التسليم بيتسجل بالبجزة ولا بالشكارة، ومين بيستلم.",
        ],
    },
    "sacks": {
        "name": "الشكاير",
        "name_en": "Sacks",
        "hint": "الشكاير المنتجة والمتعبة والمحمّلة، وعددها لكل باتش وتصنيف.",
        "notes": [
            "بيغذّي أسئلة الشكاير: لكل باتش، ولكل تصنيف، وفي الوردية.",
            "محتاج تحديد: وزن الشكارة، ورقمها، وربطها بالبجزة.",
        ],
    },
}


@login_required(login_url="dcp:login")
def entry_screen(request, slug):
    """شاشات الإدخال: الإنتاج شغال، والباقي بيقول بصراحة إنه لسه ما اتبناش."""
    if slug == "production":
        return redirect("dcp:reports")
    if slug == "return_customers":
        return redirect("dcp:return_customers")
    screen = ENTRY_SCREENS.get(slug)
    if screen is None:
        messages.error(request, "الشاشة دي مش موجودة.")
        return redirect("dcp:home")
    return render(request, "dcp/entry_not_built.html", {
        "entry_name": screen["name"],
        "entry_hint": screen["hint"],
        "entry_notes": screen["notes"],
    })


# ---------------------------------------------------------------------------
# التحميل والتجهيز والتسليم والشكاير
# ---------------------------------------------------------------------------

def _shift_report(moment):
    """الوردية اللي الحركة دي وقعت فيها — من دورة الورديات."""
    shift = rotation.shift_at(moment)
    return DcpReport.objects.filter(
        date=shift["date"], shift_no=shift["slot"], shift_group=shift["group"]
    ).first(), shift


# أقسام قائمة التحميل: ستة أقسام بالترتيب اللي اتحدد، وكل قسم هيتحدد حقوله لوحده.
LOADING_SECTION_LIST = [
    ("bags-export", "بجزات تصدير"),
    ("sacks-export", "شكاير تصدير"),
    ("bulk-export", "بالك تصدير"),
    ("bags-local", "بجزات محلى"),
    ("bags-industrial", "بجزات صناعى"),
    ("sacks-local", "شكاير محلى"),
]


# تقارير المصنع: خمسة تقارير بالترتيب اللي اتحدد، وكل واحد هيتحدد حقوله لوحده.
REPORT_LIST = [
    ("production-bags", "تقرير إنتاج البجزات"),
    ("sacks-delivery-prep", "تقرير تعبئة الشكاير والتسليمات والتجهيزات"),
    ("loadings", "تقرير التحميلات"),
    ("quantities", "تقرير كميات"),
    ("day-analysis", "تقرير تحليل بيانات اليوم"),
]


def _day_shift():
    """اليوم والوردية اللي بيتكتبوا تحت كل تقرير."""
    moment = timezone.now()
    shift = rotation.shift_at(moment)
    return {
        "date": timezone.localdate(moment),
        "group": shift.get("group", ""),
        "slot_label": shift.get("slot_label", ""),
        "start": shift.get("start"),
        "end": shift.get("end"),
    }


@login_required(login_url="dcp:login")
def reports_hub(request):
    """التقارير: خمسة تقارير، كل واحد صفحة لوحده."""
    return render(request, "dcp/reports_hub.html", {
        "reports": REPORT_LIST,
        "day": _day_shift(),
    })


@login_required(login_url="dcp:login")
def reports_section(request, section):
    """تقرير: العنوان واليوم والوردية بس، لحد ما حقوله تتحدد."""
    name = dict(REPORT_LIST).get(section)
    if name is None:
        messages.error(request, "التقرير ده مش موجود.")
        return redirect("dcp:reports")
    if section == "loadings":
        # تقرير التحميلات: نفس الستة أقسام بالترتيب والاسم، وكل قسم تقريره لوحده
        return render(request, "dcp/reports_loading_hub.html", {
            "sections": LOADING_SECTION_LIST,
            "day": _day_shift(),
        })
    return render(request, "dcp/reports_section.html", {
        "section_name": name,
        "day": _day_shift(),
    })


@login_required(login_url="dcp:login")
def reports_loading_section(request, section):
    """تقرير قسم من قائمة التحميل: بيانات القسم في اليوم والوردية، أو صفحة فاضية لحد ما القسم يتبني."""
    name = dict(LOADING_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, "القسم ده مش موجود.")
        return redirect("dcp:reports_section", section="loadings")
    day = _day_shift()
    report, _shift = _shift_report(timezone.now())
    context = {
        "section_name": name,
        "section": section,
        "day": day,
        "slips": [],
        "totals": None,
    }
    if section == "bags-export":
        slips = ExportBagsLoading.objects.filter(section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")
        if report is not None:
            slips = slips.filter(report=report)
        else:
            slips = slips.filter(date=day["date"])
        slips = list(slips.order_by("created_at"))

        loaded_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
        prepared = {}
        for prep in Preparation.objects.filter(
            section="bags_export", instalment_id__in=[slip.instalment_id for slip in slips]
        ).select_related("bag__cycle"):
            prepared.setdefault(prep.instalment_id, []).append({
                "number": prep.bag.number,
                "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
                "weight": trim_decimal(Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")),
                "batch": prep.packing_batch,
                "loaded": prep.bag_id in loaded_ids,
            })
        for slip in slips:
            slip.bag_rows = prepared.get(slip.instalment_id, [])
        context["slips"] = slips
        context["totals"] = {
            "lists": len(slips),
            "containers": sum(slip.containers_total for slip in slips),
            "bags": sum(len(slip.bag_rows) for slip in slips),
            "net": trim_decimal(
                sum((row.net_wt or Decimal("0")) for slip in slips for row in slip.containers.all())
            ),
        }
    return render(request, "dcp/reports_loading_section.html", context)


# فلاتر البيانات المسجلة: مجموعة وردية (A/B/C/D) في يوم، أو الشيفت الحالي، أو اليوم كله،
# وزيادة عليهم مدى تاريخ اختياري (من/إلى) — لسه موجود لحد ما يتقرر فيه.
RECORD_FILTER_VIEWS = [
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
    ("current", _t("الشيفت الحالي")),
    ("day", _t("اليوم كله")),
]


def _records_filter(request):
    """اختيار العرض اللي جاي من الفلتر، والافتراضي الشيفت الحالي النهاردة."""
    today = timezone.localdate()
    now_shift = rotation.shift_at(timezone.now())

    view = (request.GET.get("view") or "current").strip()
    if view not in dict(RECORD_FILTER_VIEWS):
        view = "current"

    def _as_date(name, default):
        raw = (request.GET.get(name) or "").strip()
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return default

    day_value = _as_date("date", today)
    date_from = _as_date("from", today)
    date_to = _as_date("to", today)
    if date_to < date_from:
        date_from, date_to = date_to, date_from

    use_range = (request.GET.get("range") or "").strip() in ("1", "on", "true")

    if use_range:
        params = {"view": view, "range": "1",
                  "from": date_from.isoformat(), "to": date_to.isoformat()}
        matches = Q(report__date__gte=date_from, report__date__lte=date_to)
        mode = "range"
        label = _t("من") + f" {date_from:%d/%m/%Y} " + _t("إلى") + f" {date_to:%d/%m/%Y}"
    elif view == "current":
        day_value = now_shift["date"]
        params = {"view": "current", "date": day_value.isoformat()}
        matches = Q(report__date=day_value, report__shift_no=now_shift["slot"],
                    report__shift_group=now_shift["group"])
        mode = "shift"
        label = (f"{now_shift['group']}-{now_shift['slot']} · {day_value:%d/%m/%Y} · "
                 + _t("الشيفت الحالي"))
    elif view == "day":
        params = {"view": "day", "date": day_value.isoformat()}
        matches = Q(report__date=day_value)
        mode = "day"
        label = f"{day_value:%d/%m/%Y} · " + _t("اليوم كله")
    else:  # A / B / C / D — مجموعة الوردية في اليوم المختار
        params = {"view": view, "date": day_value.isoformat()}
        matches = Q(report__date=day_value, report__shift_group=view)
        mode = "shift"
        label = f"{view} · {day_value:%d/%m/%Y}"

    return {
        "view": view,
        "mode": mode,
        "date": day_value,
        "from": date_from,
        "to": date_to,
        "range_on": use_range,
        "group": view if view in ("A", "B", "C", "D") else "",
        "matches": matches,
        "qs": urlencode(params),
        "label": label,
        "today": today,
    }


# البيانات المسجلة: نفس سبعة أقسام الإدخال بالترتيب والاسم، وكل قسم بيعرض اللي اتسجل فيه.
RECORD_SECTION_LIST = [
    ("production", "إنتاج البجزات"),
    ("sacks", "تعبئة الشكاير"),
    ("delivery", "التسليم للمخزن"),
    ("return-store", "مرتجع من المخزن"),
    ("return-customers", "مرتجع من العملاء"),
    ("preparation", "التجهيز"),
    ("loading", "التحميل"),
]


def _clock(moment):
    """وقت الحركة في جداول البيانات المسجلة — 24 ساعة عشان يبان كامل على الموبايل."""
    return timezone.localtime(moment).strftime("%H:%M") if moment else "—"


RECORD_TAIL_COLUMNS = ["الوردية", "اليوم", "الوقت"]


def _record_tail(when, report):
    """آخر تلات خانات في كل صف: الوردية، اليوم، والوقت آخر حاجة خالص."""
    shift = report.code if report is not None else "—"
    if report is not None and report.date:
        day = report.date.strftime("%d/%m/%Y")
    elif when:
        day = timezone.localtime(when).strftime("%d/%m/%Y")
    else:
        day = "—"
    return [shift, day, _clock(when)]


def _records_rows(section, flt):
    """صفوف القسم المسجلة حسب الفلتر: (العناوين، الصفوف، ملاحظة الفاضي).

    كل صف: [#، بيانات القسم…] وبعده الوردية واليوم، والوقت آخر عمود خالص.
    الوردية واليوم بيظهروا في كل العروض — حتى لو الفلتر يوم كامل أو فترة أيام.
    """

    if section == "production":
        columns = ["#", _t("رقم البجزة"), _t("رقم C"), _t("السايلو"), _t("الوزن (طن)"), _t("التصنيف")]
        rows = []
        bags = Bag.objects.filter(flt["matches"]).select_related("cycle", "report").order_by("report__date", "number")
        for index, bag in enumerate(bags, 1):
            rows.append([
                index,
                bag.number,
                bag.cycle.number if bag.cycle_id else "—",
                bag.silo or "—",
                trim_decimal(Decimal(bag.weight_kg or 0) / Decimal("1000")),
                bag.classification or "—",
            ] + _record_tail(bag.created_at, bag.report))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش بجزات مسجلة في الوردية دي.")

    if section == "sacks":
        columns = ["#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"),
                   _t("عدد الشكاير"), _t("وزن الشيكارة كجم"), _t("باتش التعبئة"), _t("التصنيف")]
        rows = []
        groups = SackGroup.objects.filter(flt["matches"]).select_related(
            "source_bag", "source_bag__cycle", "report").order_by("opened_at")
        for index, group in enumerate(groups, 1):
            source = group.source_bag
            rows.append([
                index,
                source.number if source else "—",
                source.silo if source else "—",
                source.cycle.number if source and source.cycle_id else "—",
                group.sacks_count,
                trim_decimal(group.weight_per_sack_kg),
                group.packing_batch or "—",
                group.classification or "—",
            ] + _record_tail(group.opened_at, group.report if group.report_id else None))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش تعبئة شكاير مسجلة في الوردية دي.")

    if section == "delivery":
        columns = ["#", _t("جهة التسليم"), _t("اللي اتسلّم"), _t("رقم البجزة"),
                   _t("السايلو"), _t("رقم C"), _t("العميل"), _t("الكنسة كجم")]
        rows = []
        deliveries = Delivery.objects.filter(flt["matches"]).select_related("report").prefetch_related(
            "lines__bag__cycle", "lines__sack_group__source_bag__cycle").order_by("delivered_at")
        index = 0
        for delivery in deliveries:
            report = delivery.report if delivery.report_id else None
            lines = list(delivery.lines.all())
            if not lines:
                index += 1
                rows.append([
                    index, delivery.destination_label, "—", "—", "—", "—",
                    delivery.customer.name if delivery.customer_id else "—",
                    trim_decimal(delivery.broom_kg),
                ] + _record_tail(delivery.delivered_at, report))
                continue
            for line in lines:
                index += 1
                if line.bag_id:
                    bag = line.bag
                    kind = _t("بجزة")
                elif line.sack_group_id:
                    bag = line.sack_group.source_bag
                    kind = _t("شكاير")
                else:
                    bag = None
                    kind = "—"
                rows.append([
                    index,
                    delivery.destination_label,
                    kind,
                    bag.number if bag else "—",
                    bag.silo if bag else "—",
                    bag.cycle.number if bag and bag.cycle_id else "—",
                    delivery.customer.name if delivery.customer_id else "—",
                    trim_decimal(delivery.broom_kg),
                ] + _record_tail(delivery.delivered_at, report))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش تسليم مسجل في الوردية دي.")

    if section == "return-store":
        columns = ["#", _t("النوع"), _t("رقم الطن"), _t("رقم C"), _t("الباتش"), _t("عدد الشكاير"), _t("الكمية (طن)")]
        rows = []
        returns = WarehouseReturn.objects.filter(flt["matches"]).select_related("report").order_by("returned_at")
        for index, item in enumerate(returns, 1):
            rows.append([
                index,
                item.get_kind_display(),
                item.ton_number,
                item.c_number or "—",
                item.batch or "—",
                item.sacks_count or "—",
                item.tons if item.kind == "sack" else "—",
            ] + _record_tail(item.returned_at, item.report if item.report_id else None))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش مرتجع من المخزن في الوردية دي.")

    if section == "return-customers":
        columns = ["#", _t("العميل"), _t("تاريخ المرتجع"), _t("الكمية (طن)"), _t("اتصرف"), _t("الباقي"), _t("ملاحظة")]
        rows = []
        returns = CustomerReturn.objects.filter(flt["matches"]).select_related("report").order_by("created_at")
        for index, item in enumerate(returns, 1):
            rows.append([
                index,
                item.customer_name,
                item.returned_on.strftime("%d/%m/%Y") if item.returned_on else "—",
                trim_decimal(item.tons),
                trim_decimal(item.disposed_tons),
                trim_decimal(item.remaining_tons),
                item.note or "—",
            ] + _record_tail(item.created_at, item.report if item.report_id else None))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش مرتجع من العملاء في الوردية دي.")

    if section == "preparation":
        columns = ["#", _t("رقم البجزة"), _t("السايلو"), _t("رقم C"),
                   _t("القسم"), _t("الإخطار"), _t("PI"), _t("باتش التعبئة"), _t("عدد الشكاير")]
        rows = []
        preps = Preparation.objects.filter(flt["matches"]).select_related(
            "bag", "bag__cycle", "notification", "instalment", "report").order_by("prepared_at")
        for index, prep in enumerate(preps, 1):
            rows.append([
                index,
                prep.bag.number if prep.bag_id else "—",
                prep.bag.silo if prep.bag_id else "—",
                prep.bag.cycle.number if prep.bag_id and prep.bag.cycle_id else "—",
                dict(PREPARATION_SECTIONS).get(prep.section, prep.section or "—"),
                prep.notification.number if prep.notification_id else "—",
                prep.instalment.pi if prep.instalment_id else "—",
                prep.packing_batch or "—",
                prep.sacks_count or "—",
            ] + _record_tail(prep.prepared_at, prep.report if prep.report_id else None))
        return columns + RECORD_TAIL_COLUMNS, rows, _t("مفيش تجهيز مسجل في الوردية دي.")

    return [], [], _t("القسم ده لسه بيتحدد.")


@login_required(login_url="dcp:login")
def records_hub(request):
    """البيانات المسجلة: نفس سبعة أقسام الإدخال، وكل قسم بيعرض اللي اتسجل فيه."""
    return render(request, "dcp/records_hub.html", {
        "sections": RECORD_SECTION_LIST,
        "day": _day_shift(),
        "flt": _records_filter(request),
        "filter_action": reverse("dcp:records"),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
    })


def _records_report_q(flt):
    """فلتر الورديات من فلتر الأقسام: نفس الشروط من غير بادئة «report__»."""
    report_q = Q()
    for child in flt["matches"].children:
        if isinstance(child, tuple):
            report_q &= Q(**{child[0].replace("report__", "", 1): child[1]})
    return report_q


def _records_export(request, section, kind):
    """تصدير قسم من البيانات المسجلة — إكسل أو PDF — بنفس الفلتر اللي على الشاشة."""
    name = dict(RECORD_SECTION_LIST).get(section)
    if name is None:
        raise Http404("لا يوجد شيء هنا.")
    flt = _records_filter(request)
    stamp = timezone.localdate().strftime("%Y%m%d")
    base = f"dcp-{section}-{stamp}"

    if section == "production":
        reports = list(
            DcpReport.objects.filter(_records_report_q(flt)).order_by("date", "shift_group", "shift_no")
        )
        if kind == "pdf":
            content = pdf.bags_pdf(reports, title=name)
            content_type = "application/pdf"
            filename = base + ".pdf"
        else:
            content = exports.bags_workbook(reports, title=name)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = base + ".xlsx"
    else:
        columns, rows, _empty = _records_rows(section, flt)
        subtitle = flt["label"].replace(" · ", " — ")
        if kind == "pdf":
            content = pdf.table_pdf(name, columns, rows, subtitle=subtitle)
            content_type = "application/pdf"
            filename = base + ".pdf"
        else:
            content = exports.records_workbook(name, columns, rows, subtitle=subtitle)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            filename = base + ".xlsx"

    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required(login_url="dcp:login")
def records_section_xlsx(request, section):
    return _records_export(request, section, "xlsx")


@login_required(login_url="dcp:login")
def records_section_pdf(request, section):
    return _records_export(request, section, "pdf")


@login_required(login_url="dcp:login")
def records_section(request, section):
    """قسم من البيانات المسجلة: اللي اتسجل في اليوم والوردية، للقراءة بس."""
    name = dict(RECORD_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, "القسم ده مش موجود.")
        return redirect("dcp:records")
    flt = _records_filter(request)
    if section == "loading":
        return render(request, "dcp/records_loading_hub.html", {
            "sections": LOADING_SECTION_LIST,
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": "loading"}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
        })
    if section == "production":
        # إنتاج البجزات: نفس جدول شاشة الإدخال بالظبط (نفس الصفوف والأعمدة
        # والشكل)، بس للعرض من غير تعديل.
        blocks = []
        # فلتر الأقسام مبني على «report__…» (البجزات والشكاير)، وهنا الفلتر
        # على الورديات نفسها، فبنشيل البادئة.
        report_q = Q()
        for child in flt["matches"].children:
            if isinstance(child, tuple):
                report_q &= Q(**{child[0].replace("report__", "", 1): child[1]})
        reports = DcpReport.objects.filter(report_q).order_by("date", "shift_group", "shift_no")
        for report in reports:
            _bags, grid_rows, orphans = _classify_rows(report, False, False)
            if not grid_rows and not orphans:
                continue
            blocks.append({"report": report, "rows": grid_rows, "orphans": orphans})
        return render(request, "dcp/records_production.html", {
            "section_name": name,
            "section": section,
            "day": _day_shift(),
            "flt": flt,
            "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
            "filter_views": RECORD_FILTER_VIEWS,
            "shift_choices": SHIFT_CHOICES,
            "blocks": blocks,
            "empty_note": _t("مفيش بجزات مسجلة في الوردية دي."),
            "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
            "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
        })

    columns, rows, empty = _records_rows(section, flt)
    return render(request, "dcp/records_section.html", {
        "section_name": name,
        "section": section,
        "day": _day_shift(),
        "flt": flt,
        "filter_action": reverse("dcp:records_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "export_xlsx": reverse("dcp:records_section_xlsx", kwargs={"section": section}),
        "export_pdf": reverse("dcp:records_section_pdf", kwargs={"section": section}),
    })


@login_required(login_url="dcp:login")
def records_loading_section(request, section):
    """قسم من أقسام قائمة التحميل في البيانات المسجلة."""
    name = dict(LOADING_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, "القسم ده مش موجود.")
        return redirect("dcp:records_section", section="loading")
    day = _day_shift()
    flt = _records_filter(request)
    columns, rows = [], []
    empty = _t("القسم ده لسه بيتحدد — بياناته هتيجي مع قسم الإدخال بتاعه.")
    if section == "bags-export":
        columns = ["#", _t("الوقت"), _t("الإخطار"), "PI", _t("الحاويات"), "QC Specialist", "QC Chemist"]
        if flt["mode"] != "shift":
            columns.insert(1, _t("التاريخ"))
        slips = ExportBagsLoading.objects.filter(flt["matches"], section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")
        for index, slip in enumerate(slips.order_by("created_at"), 1):
            row = [
                index,
                _clock(slip.created_at),
                slip.notification.number,
                slip.instalment.pi or "—",
                slip.containers_total,
                slip.qc_specialist_name or "—",
                slip.qc_chemist_name or "—",
            ]
            if flt["mode"] != "shift":
                row.insert(1, slip.date.strftime("%d/%m/%Y") if slip.date else "—")
            rows.append(row)
        empty = _t("مفيش تحميل بجزات تصدير مسجل في الوردية دي.")
    return render(request, "dcp/records_section.html", {
        "section_name": name,
        "section": section,
        "day": day,
        "flt": flt,
        "filter_action": reverse("dcp:records_loading_section", kwargs={"section": section}),
        "filter_views": RECORD_FILTER_VIEWS,
        "shift_choices": SHIFT_CHOICES,
        "columns": columns,
        "rows": rows,
        "empty_note": empty,
        "sheet_min": 74 * max(len(columns), 6),
        "loading_section": section,
    })


@login_required(login_url="dcp:login")
def loading_hub(request):
    """قائمة التحميل: الستة أقسام، كل واحد صفحة لوحده."""
    return render(request, "dcp/loading_hub.html", {"sections": LOADING_SECTION_LIST})


# كيميائي الوردية بيتختار من الأدوار دي، من ناس الوردية الحالية
CHEMIST_ROLES = ("chemist", "shift_head", "supervisor")


def _shift_people():
    """ناس الوردية اللي ينفع يكونوا كيميائي: كميائي أو رئيس وردية أو مشرف.

    بيفضّل اللي مجموعته هي مجموعة الوردية الحالية، ولو مفيش ولا واحد
    بيرجّع كل الناس بالأدوار دي عشان الشاشة ما تفضلش فاضية.
    """
    group = rotation.shift_at(timezone.now()).get("group", "")
    people = list(
        User.objects.filter(is_active=True, role__in=CHEMIST_ROLES).order_by("role", "first_name", "username")
    )
    same = [person for person in people if group and person.shift_group == group]
    return same or people


def _person_name(user):
    return (user.get_full_name() or user.username) if user is not None else ""


@login_required(login_url="dcp:login")
def loading_bags_export(request):
    """بجزات تصدير: الإخطار والـ PI بيجيبوا الدفعة والبجزات المتجهّزة، والحاويات بتتكتب."""
    page = reverse("dcp:loading_bags_export")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        pi = (request.POST.get("pi") or "").strip()
        notification = None
        instalment = None
        if not notice_no.isdigit():
            problems.append("رقم الإخطار مطلوب.")
        else:
            notification = SalesNotification.objects.filter(kind="export", number=int(notice_no)).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        containers = []
        touched_rows = False
        first_numbers = request.POST.getlist("row_container")
        second_numbers = request.POST.getlist("row_container2")
        for index, container_no in enumerate(first_numbers):
            container_no = (container_no or "").strip()
            container_no_2 = (
                second_numbers[index] if index < len(second_numbers) else ""
            ).strip()
            gross = (request.POST.get("row_gross_%d" % index) or "").strip()
            net = (request.POST.get("row_net_%d" % index) or "").strip()
            if not (container_no or container_no_2 or gross or net):
                continue
            touched_rows = True
            if not container_no:
                problems.append(f"سطر {index + 1}: رقم الحاوية الأول مطلوب.")
                continue
            try:
                gross_value = Decimal(gross or "0")
                net_value = Decimal(net or "0")
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
                continue
            containers.append({
                "container_no": container_no,
                "container_no_2": container_no_2,
                "gross": gross_value,
                "net": net_value,
            })
        if not containers and not touched_rows:
            problems.append("اكتب حاوية واحدة على الأقل برقمها ووزنها.")

        chemist = None
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            slip = ExportBagsLoading.objects.create(
                section="bags_export",
                notification=notification,
                instalment=instalment,
                report=report,
                qc_specialist=request.user,
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
            )
            for position, container in enumerate(containers):
                ExportBagsContainer.objects.create(
                    loading=slip,
                    container_no=container["container_no"],
                    container_no_2=container["container_no_2"],
                    gross_wt=container["gross"],
                    net_wt=container["net"],
                    position=position,
                )
        messages.success(
            request,
            f"اتسجلت قائمة بجزات تصدير — إخطار {notification.number} · PI {instalment.pi} · "
            f"{len(containers) + sum(1 for row in containers if row['container_no_2'])} حاوية.",
        )
        return redirect(page)

    loaded_bag_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    prepared = {}
    prepared_tons = {}
    for prep in Preparation.objects.filter(section="bags_export").select_related(
        "bag__cycle", "instalment"
    ):
        key = (prep.instalment.pi or "").strip().lower() if prep.instalment_id else ""
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        prepared_tons[prep.instalment_id] = prepared_tons.get(prep.instalment_id, Decimal("0")) + tons
        prepared.setdefault(key, []).append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "batch": prep.packing_batch,
            "loaded": prep.bag_id in loaded_bag_ids,
        })

    # الباقي بيتحسب على التحميل مش على التجهيز:
    # الباقي من الدفعة = كمية الدفعة − اللي اتحمّل منها فعلاً،
    # والباقي من الإخطار = كمية الطلبية − اللي اتحمّل منها.
    loaded_tons = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded_tons[row["instalment_id"]] = loaded_tons.get(row["instalment_id"], Decimal("0")) + tons

    notices = {}
    for notification in SalesNotification.objects.filter(kind="export").prefetch_related("instalments"):
        lines_out = []
        notice_loaded = Decimal("0")
        for line in notification.instalments.all():
            loaded = loaded_tons.get(line.pk, Decimal("0"))
            notice_loaded += loaded
            lines_out.append({
                "pi": line.pi,
                "batch": line.batch_no,
                "quantity": trim_decimal(line.quantity),
                "prepared": trim_decimal(prepared_tons.get(line.pk, Decimal("0"))),
                "loaded": trim_decimal(loaded),
                "remaining": trim_decimal(max(Decimal("0"), line.quantity - loaded)),
            })
        notice_total = notification.total_quantity or Decimal("0")
        notices[str(notification.number)] = {
            "total": trim_decimal(notice_total),
            "loaded": trim_decimal(notice_loaded),
            "remaining": trim_decimal(max(Decimal("0"), notice_total - notice_loaded)),
            "customer": notification.customer_name,
            "country": notification.country,
            "instalments": lines_out,
        }
    return render(request, "dcp/loading_bags_export.html", {
        "section_name": dict(LOADING_SECTION_LIST)["bags-export"],
        "notice_json": json.dumps(notices, ensure_ascii=False),
        "prepared_json": json.dumps(prepared, ensure_ascii=False),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": ExportBagsLoading.objects.filter(section="bags_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")[:6],
    })


@login_required(login_url="dcp:login")
def loading_sacks_export(request):
    """شكاير تصدير: نفس شاشة بجزات التصدير بالظبط — الإخطار والـ PI بيجيبوا الدفعة والشكاير المتجهّزة.

    الفرق الوحيد إن المتجهّز هنا شكاير (قسم sacks_export) وعدد الشكاير بيتعرض مع كل طن.
    """
    page = reverse("dcp:loading_sacks_export")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        pi = (request.POST.get("pi") or "").strip()
        notification = None
        instalment = None
        if not notice_no.isdigit():
            problems.append("رقم الإخطار مطلوب.")
        else:
            notification = SalesNotification.objects.filter(kind="export", number=int(notice_no)).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        containers = []
        touched_rows = False
        first_numbers = request.POST.getlist("row_container")
        second_numbers = request.POST.getlist("row_container2")
        for index, container_no in enumerate(first_numbers):
            container_no = (container_no or "").strip()
            container_no_2 = (
                second_numbers[index] if index < len(second_numbers) else ""
            ).strip()
            gross = (request.POST.get("row_gross_%d" % index) or "").strip()
            net = (request.POST.get("row_net_%d" % index) or "").strip()
            if not (container_no or container_no_2 or gross or net):
                continue
            touched_rows = True
            if not container_no:
                problems.append(f"سطر {index + 1}: رقم الحاوية الأول مطلوب.")
                continue
            try:
                gross_value = Decimal(gross or "0")
                net_value = Decimal(net or "0")
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
                continue
            containers.append({
                "container_no": container_no,
                "container_no_2": container_no_2,
                "gross": gross_value,
                "net": net_value,
            })
        if not containers and not touched_rows:
            problems.append("اكتب حاوية واحدة على الأقل برقمها ووزنها.")

        chemist = None
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            slip = ExportBagsLoading.objects.create(
                section="sacks_export",
                notification=notification,
                instalment=instalment,
                report=report,
                qc_specialist=request.user,
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
            )
            for position, container in enumerate(containers):
                ExportBagsContainer.objects.create(
                    loading=slip,
                    container_no=container["container_no"],
                    container_no_2=container["container_no_2"],
                    gross_wt=container["gross"],
                    net_wt=container["net"],
                    position=position,
                )
        messages.success(
            request,
            f"اتسجلت قائمة شكاير تصدير — إخطار {notification.number} · PI {instalment.pi} · "
            f"{len(containers) + sum(1 for row in containers if row['container_no_2'])} حاوية.",
        )
        return redirect(page)

    loaded_bag_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    prepared = {}
    prepared_tons = {}
    for prep in Preparation.objects.filter(section="sacks_export").select_related(
        "bag__cycle", "instalment"
    ):
        key = (prep.instalment.pi or "").strip().lower() if prep.instalment_id else ""
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        prepared_tons[prep.instalment_id] = prepared_tons.get(prep.instalment_id, Decimal("0")) + tons
        prepared.setdefault(key, []).append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "batch": prep.packing_batch,
            "sacks": prep.sacks_count,
            "loaded": prep.bag_id in loaded_bag_ids,
        })

    # الباقي بيتحسب على التحميل مش على التجهيز:
    # الباقي من الدفعة = كمية الدفعة − اللي اتحمّل منها فعلاً،
    # والباقي من الإخطار = كمية الطلبية − اللي اتحمّل منها.
    loaded_tons = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded_tons[row["instalment_id"]] = loaded_tons.get(row["instalment_id"], Decimal("0")) + tons

    notices = {}
    for notification in SalesNotification.objects.filter(kind="export").prefetch_related("instalments"):
        lines_out = []
        notice_loaded = Decimal("0")
        for line in notification.instalments.all():
            loaded = loaded_tons.get(line.pk, Decimal("0"))
            notice_loaded += loaded
            lines_out.append({
                "pi": line.pi,
                "batch": line.batch_no,
                "quantity": trim_decimal(line.quantity),
                "prepared": trim_decimal(prepared_tons.get(line.pk, Decimal("0"))),
                "loaded": trim_decimal(loaded),
                "remaining": trim_decimal(max(Decimal("0"), line.quantity - loaded)),
            })
        notice_total = notification.total_quantity or Decimal("0")
        notices[str(notification.number)] = {
            "total": trim_decimal(notice_total),
            "loaded": trim_decimal(notice_loaded),
            "remaining": trim_decimal(max(Decimal("0"), notice_total - notice_loaded)),
            "customer": notification.customer_name,
            "country": notification.country,
            "instalments": lines_out,
        }
    return render(request, "dcp/loading_sacks_export.html", {
        "section_name": dict(LOADING_SECTION_LIST)["sacks-export"],
        "notice_json": json.dumps(notices, ensure_ascii=False),
        "prepared_json": json.dumps(prepared, ensure_ascii=False),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": ExportBagsLoading.objects.filter(section="sacks_export").select_related(
            "notification", "instalment"
        ).prefetch_related("containers")[:6],
    })


def _local_prepared(section):
    """الشكاير المتجهّزة في المخزن: تجهيز القسم ده، واللي اتحمّل منها بيتخصم.

    بيرجّع (صفوف، إجماليات): الصفوف للشيت، والإجماليات لرصيد المخزن —
    المتجهّز، اللي اتحمّل، والباقي اللي لسه ما اتحمّلش.
    """
    loaded_ids = set(LoadingLine.objects.values_list("bag_id", flat=True))
    rows, total_tons, total_sacks, loaded_tons, loaded_sacks = [], Decimal("0"), 0, Decimal("0"), 0
    for prep in Preparation.objects.filter(section=section).select_related(
        "bag__cycle", "instalment", "notification"
    ).order_by("prepared_at"):
        tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        sacks = prep.sacks_count or 0
        loaded = prep.bag_id in loaded_ids
        total_tons += tons
        total_sacks += sacks
        if loaded:
            loaded_tons += tons
            loaded_sacks += sacks
        rows.append({
            "number": prep.bag.number,
            "cycle": prep.bag.cycle.number if prep.bag.cycle_id else "",
            "weight": trim_decimal(tons),
            "sacks": sacks,
            "batch": prep.packing_batch,
            "loaded": loaded,
        })
    totals = {
        "prepared_tons": trim_decimal(total_tons),
        "prepared_sacks": total_sacks,
        "loaded_tons": trim_decimal(loaded_tons),
        "loaded_sacks": loaded_sacks,
        "left_tons": trim_decimal(total_tons - loaded_tons),
        "left_sacks": total_sacks - loaded_sacks,
    }
    return rows, totals


@login_required(login_url="dcp:login")
def loading_sacks_local(request):
    """شكاير محلي: زي شكاير تصدير، بس بالعميل ونوع التحميل، والكميات من المتجهّز في المخزن."""
    page = reverse("dcp:loading_sacks_local")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        customer = None
        customer_id = (request.POST.get("customer") or "").strip()
        if customer_id:
            customer = Customer.objects.filter(pk=customer_id, is_active=True).first()
        if customer is None:
            problems.append("اسم العميل مطلوب.")

        # أرقام الطن في شكاير محلي بتيجي من الشكاير المتجهّزة محلي بس.
        prepared_rows, _totals = _local_prepared("sacks_local")
        prepared_numbers = {int(row["number"]) for row in prepared_rows}
        numbers_text = request.POST.get("numbers") or ""
        numbers = [int(n) for n in re.findall(r"\d+", numbers_text)]
        if not numbers:
            problems.append("أرقام الطن مطلوبة.")
        outside = [n for n in numbers if n not in prepared_numbers]
        if outside:
            problems.append("أرقام مش من الشكاير المتجهّزة: " + "، ".join(str(n) for n in outside))

        rows = []
        kinds = request.POST.getlist("row_kind")
        gross_list = request.POST.getlist("row_gross")
        net_list = request.POST.getlist("row_net")
        for index, kind in enumerate(kinds):
            kind = (kind or "").strip()
            gross = (gross_list[index] if index < len(gross_list) else "").strip()
            net = (net_list[index] if index < len(net_list) else "").strip()
            if not (gross or net):
                continue
            if kind not in dict(LOCAL_LOADING_KINDS):
                problems.append(f"سطر {index + 1}: اختار نوع التحميل (فرش أو بالتات).")
                continue
            try:
                gross_value = Decimal(gross or "0")
                net_value = Decimal(net or "0")
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
                continue
            rows.append({"kind": kind, "gross": gross_value, "net": net_value})
        if not rows:
            problems.append("اكتب وزن واحد على الأقل.")

        chemist = None
        chemist_id = (request.POST.get("qc_chemist") or "").strip()
        if chemist_id:
            chemist = next(
                (person for person in _shift_people() if str(person.pk) == chemist_id), None
            )
            if chemist is None:
                problems.append("كيميائي الوردية لازم يكون واحد من ناس الوردية.")

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="sacks_local",
                report=report,
                customer=customer,
                customer_name=customer.name,
                car_number=(request.POST.get("car_number") or "").strip()[:40],
                note=(request.POST.get("numbers") or "").strip()[:160],
                qc_specialist_name=_person_name(request.user),
                qc_chemist=chemist,
                qc_chemist_name=_person_name(chemist),
                qc_chemist_role=chemist.role if chemist else "",
                created_by=request.user,
            )
            for position, row in enumerate(rows):
                LocalLoadingRow.objects.create(
                    loading=loading,
                    loading_type=row["kind"],
                    gross_wt=row["gross"],
                    net_wt=row["net"],
                    position=position,
                )
        messages.success(
            request,
            f"اتسجلت قائمة شكاير محلي — {customer.name} · {len(rows)} سطر.",
        )
        return redirect(page)

    prepared, totals = _local_prepared("sacks_local")
    return render(request, "dcp/loading_sacks_local.html", {
        "section_name": dict(LOADING_SECTION_LIST)["sacks-local"],
        "customers": Customer.objects.filter(is_active=True).order_by("name"),
        "kinds": LOCAL_LOADING_KINDS,
        "prepared_json": json.dumps(prepared, ensure_ascii=False),
        "totals": totals,
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": LocalLoading.objects.filter(section="sacks_local").select_related(
            "customer", "qc_chemist"
        ).prefetch_related("rows")[:6],
    })


def _export_notice_options():
    """إخطارات التصدير لخانة الاختيار: الرقم والباتش والـ PIs اللي جواه."""
    options = []
    for notice in (
        SalesNotification.objects.filter(kind="export")
        .order_by("-number")
        .prefetch_related("instalments")
    ):
        pis = [(line.pi or "").strip() for line in notice.instalments.all()]
        options.append({
            "number": notice.number,
            "batch_no": (notice.batch_no or "").strip(),
            "pis": [pi for pi in pis if pi],
        })
    return options


def _loading_eligible_bags():
    """الأطنان المتاحة لتحميل بجزات محلي وبالك.

    الطن يبقى متاح لو: متسلّم كبجزات (له سطر تسليم بجزة)، ومش متحمّل قبل كده
    (مالوش سطر تحميل)، ومش متجهّز قبل كده كبجزة (مالوش تجهيز خالص).
    """
    delivered = DeliveryLine.objects.filter(bag__isnull=False).values_list("bag_id", flat=True)
    loaded = LoadingLine.objects.values_list("bag_id", flat=True)
    prepared = Preparation.objects.values_list("bag_id", flat=True)
    return (
        Bag.objects.filter(pk__in=list(delivered))
        .exclude(pk__in=list(loaded))
        .exclude(pk__in=list(prepared))
        .select_related("cycle", "report", "batch")
        .order_by("-number")
    )


@login_required(login_url="dcp:login")
def loading_bags_local(request):
    """تحميل بجزات محلي: بالأرقام — والطن لازم يكون متسلّم بجزات ومش متحمّل ولا متجهّز."""
    page = reverse("dcp:loading_bags_local")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        customer = None
        customer_id = (request.POST.get("customer") or "").strip()
        if customer_id:
            customer = Customer.objects.filter(pk=customer_id, is_active=True).first()
        if customer is None:
            problems.append("اسم العميل مطلوب.")

        numbers_text = request.POST.get("numbers") or ""
        eligible = {bag.pk: bag for bag in _loading_eligible_bags()}
        wanted, missing, not_eligible = [], [], []
        for bag in Bag.objects.select_related("cycle").filter(
            number__in=[int(n) for n in re.findall(r"\d+", numbers_text)]
        ):
            wanted.append(bag)
        found_numbers = {bag.number for bag in wanted}
        for number in [int(n) for n in re.findall(r"\d+", numbers_text)]:
            if number not in found_numbers:
                missing.append(number)
        chosen = []
        for bag in wanted:
            if bag.pk not in eligible:
                not_eligible.append(bag.number)
            else:
                chosen.append(bag)
        if not numbers_text.strip():
            problems.append("أرقام الطن مطلوبة.")
        if missing:
            problems.append("أرقام مش موجودة: " + "، ".join(str(n) for n in missing))
        if not_eligible:
            problems.append("أطنان مش متاحة للتحميل: " + "، ".join(str(n) for n in not_eligible))

        rows = []
        kinds = request.POST.getlist("row_kind")
        gross_list = request.POST.getlist("row_gross")
        net_list = request.POST.getlist("row_net")
        for index, kind in enumerate(kinds):
            kind = (kind or "").strip()
            gross = (gross_list[index] if index < len(gross_list) else "").strip()
            net = (net_list[index] if index < len(net_list) else "").strip()
            if not (gross or net):
                continue
            if kind not in dict(LOCAL_LOADING_KINDS):
                problems.append(f"سطر {index + 1}: اختار نوع التحميل (فرش أو بالتات).")
                continue
            try:
                rows.append({"kind": kind, "gross": Decimal(gross or "0"), "net": Decimal(net or "0")})
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الأوزان أرقام بس.")
        if not rows:
            problems.append("اكتب وزن واحد على الأقل.")

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="bags_local",
                report=report,
                customer=customer,
                customer_name=customer.name,
                car_number=(request.POST.get("car_number") or "").strip()[:40],
                qc_specialist_name=_person_name(request.user),
                created_by=request.user,
            )
            for position, row in enumerate(rows):
                LocalLoadingRow.objects.create(
                    loading=loading, loading_type=row["kind"], gross_wt=row["gross"],
                    net_wt=row["net"], position=position,
                )
            # الأطنان بتتعلّم محمّلة، فبتخرج من المتاح على طول.
            record = Loading.objects.create(
                report=report, customer=customer, loading_type="DOMESTIC",
                note=f"تحميل بجزات محلي — {len(chosen)} طن", created_by=request.user,
            )
            for bag in chosen:
                LoadingLine.objects.create(loading=record, bag=bag)
        messages.success(
            request,
            f"اتسجل تحميل بجزات محلي — {customer.name} · {len(chosen)} طن.",
        )
        return redirect(page)

    eligible_rows = [
        {
            "number": bag.number,
            "cycle": bag.cycle.number if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "batch": bag.batch.code if bag.batch_id else "",
            "weight": trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
        }
        for bag in _loading_eligible_bags()
    ]
    return render(request, "dcp/loading_bags_local.html", {
        "section_name": dict(LOADING_SECTION_LIST)["bags-local"],
        "customers": Customer.objects.filter(is_active=True).order_by("name"),
        "kinds": LOCAL_LOADING_KINDS,
        "eligible_json": json.dumps(eligible_rows, ensure_ascii=False),
        "eligible_count": len(eligible_rows),
        "specialist_name": _person_name(request.user),
        "chemists": [
            {"id": person.pk, "label": f"{_person_name(person)} — {person.role_label}"}
            for person in _shift_people()
        ],
        "blank_rows": range(3),
        "recent": LocalLoading.objects.filter(section="bags_local").select_related(
            "customer"
        ).prefetch_related("rows")[:6],
    })


@login_required(login_url="dcp:login")
def loading_bulk(request):
    """تحميل بالك: إخطار تصدير + أرقام الطن.

    الطن يبقى متاح بنفس القاعدة: متسلّم كبجزات، ومش متحمّل، ومش متجهّز قبل كده.
    """
    page = reverse("dcp:loading_bulk")

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        problems = []
        notice_no = (request.POST.get("notice") or "").strip()
        notification = None
        if not notice_no.isdigit():
            problems.append("رقم إخطار التصدير مطلوب.")
        else:
            notification = SalesNotification.objects.filter(
                kind="export", number=int(notice_no)
            ).first()
            if notification is None:
                problems.append(f"إخطار تصدير رقم {notice_no} مش موجود.")

        pi = (request.POST.get("pi") or "").strip()
        instalment = None
        if notification is not None:
            lines = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in lines if (line.pi or "").strip().lower() == pi.lower()), None
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        gross_rows = []
        for index, gross in enumerate(request.POST.getlist("row_gross")):
            gross = (gross or "").strip()
            if not gross:
                continue
            try:
                gross_rows.append(Decimal(gross))
            except InvalidOperation:
                problems.append(f"سطر {index + 1}: الوزن أرقام بس.")
        if not gross_rows:
            problems.append("اكتب Gross واحد على الأقل.")

        numbers_text = request.POST.get("numbers") or ""
        numbers = [int(n) for n in re.findall(r"\d+", numbers_text)]
        eligible = {bag.pk: bag for bag in _loading_eligible_bags()}
        chosen, missing, not_eligible = [], [], []
        for bag in Bag.objects.select_related("cycle").filter(number__in=numbers):
            if bag.pk in eligible:
                chosen.append(bag)
            else:
                not_eligible.append(bag.number)
        found = {bag.number for bag in Bag.objects.filter(number__in=numbers)}
        missing = [n for n in numbers if n not in found]
        if not numbers:
            problems.append("أرقام الطن مطلوبة.")
        if missing:
            problems.append("أرقام مش موجودة: " + "، ".join(str(n) for n in missing))
        if not_eligible:
            problems.append("أطنان مش متاحة للتحميل: " + "، ".join(str(n) for n in not_eligible))
        if notification is not None and instalment is not None:
            batch = (instalment.batch_no or notification.batch_no or "").strip()
            if batch:
                wrong = [bag.number for bag in chosen if (bag.batch.code if bag.batch_id else "") and (bag.batch.code if bag.batch_id else "") != batch]
                if wrong:
                    problems.append("أطنان باتشها مش باتش الإخطار: " + "، ".join(str(n) for n in wrong))

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        report = _shift_report(timezone.now())[0]
        with transaction.atomic():
            loading = LocalLoading.objects.create(
                section="bulk_export",
                report=report,
                notification=notification,
                instalment=instalment,
                note=(
                    f"تحميل بالك — إخطار {notification.number} · PI {instalment.pi}"
                    f" · {len(chosen)} طن"
                ),
                qc_specialist_name=_person_name(request.user),
                created_by=request.user,
            )
            for position, gross in enumerate(gross_rows):
                LocalLoadingRow.objects.create(
                    loading=loading, loading_type="", gross_wt=gross, net_wt=Decimal("0"),
                    position=position,
                )
            record = Loading.objects.create(
                report=report, loading_type="EXPORT",
                note=f"تحميل بالك — إخطار {notification.number}", created_by=request.user,
            )
            for bag in chosen:
                LoadingLine.objects.create(loading=record, bag=bag)
        messages.success(
            request,
            f"اتسجل تحميل بالك — إخطار {notification.number} · PI {instalment.pi}"
            f" · {len(chosen)} طن.",
        )
        return redirect(page)

    eligible_rows = [
        {
            "number": bag.number,
            "cycle": bag.cycle.number if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "batch": bag.batch.code if bag.batch_id else "",
            "weight": trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
        }
        for bag in _loading_eligible_bags()
    ]
    return render(request, "dcp/loading_bulk.html", {
        "section_name": dict(LOADING_SECTION_LIST)["bulk-export"],
        "notices": _export_notice_options(),
        "eligible_json": json.dumps(eligible_rows, ensure_ascii=False),
        "eligible_count": len(eligible_rows),
        "blank_rows": range(3),
        "recent": LocalLoading.objects.filter(section="bulk_export").select_related(
            "notification", "instalment"
        )[:6],
    })


@login_required(login_url="dcp:login")
def loading_section(request, section):
    """قسم تحميل: العنوان بس، لحد ما حقوله تتحدد."""
    name = dict(LOADING_SECTION_LIST).get(section)
    if name is None:
        messages.error(request, "القسم ده مش موجود.")
        return redirect("dcp:loading")
    if section == "sacks-export":
        return redirect("dcp:loading_sacks_export")
    if section == "sacks-local":
        return redirect("dcp:loading_sacks_local")
    if section == "bags-local":
        return redirect("dcp:loading_bags_local")
    if section == "bulk-export":
        return redirect("dcp:loading_bulk")
    return render(request, "dcp/loading_section.html", {"section_name": name})


PREP_SECTIONS = {
    "bags_export": {
        "name": "تجهيز بجزات التصدير", "kind": "export", "sacks": False, "notice": True,
        "hint": "الطن لازم يكون متسلّم بجزات، ومش متجهّز قبل كده، ومش متحمّل، وباتشه باتش الدفعة.",
    },
    "sacks_export": {
        "name": "تجهيز شكاير التصدير", "kind": "export", "sacks": True, "notice": True,
        "hint": "الطن لازم يكون متسلّم شكاير، ومش متجهّز قبل كده، ومش متحمّل، وباتشه باتش الدفعة.",
    },
    "sacks_local": {
        "name": "تجهيز شكاير المحلي", "kind": "local", "sacks": True, "notice": False,
        "hint": "مفيش إخطار ومفيش PI — بتكتب رقم الطن بس، ونوع القفير والباتش وعدد الشكاير بيتقرأوا من سجل تعبئته. الطن لازم يكون متعبّى شكاير ومتسلّم شكاير، ومش متجهّز قبل كده، ومش متحمّل.",
    },
}


def _prep_where(prep):
    """«إخطار تصدير 1042 · PI G115» — فين الطن ده اتجهّز."""
    if prep is None:
        return ""
    parts = []
    if prep.notification_id:
        parts.append(f"{prep.notification.kind_label} {prep.notification.number}")
    if prep.instalment_id and prep.instalment.pi:
        parts.append(f"PI {prep.instalment.pi}")
    if not parts and prep.packing_batch:
        parts.append(f"باتش {prep.packing_batch}")
    return " · ".join(parts)


def _prep_rows_from_post(request):
    """صفوف الشيت: رقم الطن، رقم C، وعدد الشكاير في أقسام الشكاير."""
    numbers = request.POST.getlist("row_ton")
    codes = request.POST.getlist("row_code")
    sacks = request.POST.getlist("row_sacks")
    rows = []
    for index, ton in enumerate(numbers):
        ton = (ton or "").strip()
        if not ton:
            continue
        rows.append({
            "ton": ton,
            "code": (codes[index] if index < len(codes) else "").strip(),
            "sacks": (sacks[index] if index < len(sacks) else "").strip(),
        })
    return rows


def _prep_ton_rows(bags):
    """بيانات الشيت: كل طن وحالته بالنسبة للتجهيز والتحميل."""
    rows = _ton_rows(bags)
    prepared = {
        prep.bag_id: prep
        for prep in Preparation.objects.filter(bag__in=bags).select_related("notification", "instalment")
    }
    loaded = set(LoadingLine.objects.filter(bag__in=bags).values_list("bag_id", flat=True))
    packing = {group.source_bag_id: group for group in SackGroup.objects.filter(source_bag__in=bags)}
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        row = rows.get(key)
        if row is None:
            continue
        prep = prepared.get(bag.pk)
        row["batch"] = bag.batch.code if bag.batch_id else ""
        pack = packing.get(bag.pk)
        row["pack_batch"] = (pack.packing_batch or "") if pack is not None else ""
        row["pack_sacks"] = str(pack.sacks_count or "") if pack is not None else ""
        row["pack_cls"] = (pack.classification or "") if pack is not None else ""
        row["pack_kg"] = trim_decimal(pack.weight_per_sack_kg) if pack is not None else ""
        row["prepared"] = prep is not None
        row["prepared_where"] = _prep_where(prep)
        row["loaded"] = bag.pk in loaded
    return rows


def _prep_tons(preparations):
    """أطنان التجهيز: كل بجزة بوزنها (الطن الافتراضي ١٠٠٠ كجم)."""
    total = Decimal("0")
    for prep in preparations:
        total += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
    return total


def _prep_notice_json():
    """كل الإخطارات ودفعاتها للشيت: الرقم بيجيب العميل والدولة، والـ PI بيجيب الباتش والكميات."""
    data = {}
    for notification in SalesNotification.objects.prefetch_related("instalments"):
        preparations = list(
            Preparation.objects.filter(notification=notification).select_related("bag")
        )
        prepared_by_instalment = {}
        for prep in preparations:
            tons = Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
            prepared_by_instalment[prep.instalment_id] = (
                prepared_by_instalment.get(prep.instalment_id, Decimal("0")) + tons
            )
        prepared_total = sum(prepared_by_instalment.values(), Decimal("0"))
        data[str(notification.number)] = {
            "kind": notification.kind,
            "kind_label": notification.kind_label,
            "customer": notification.customer_name,
            "country": notification.country,
            "notes": notification.notes,
            "total": trim_decimal(notification.total_quantity),
            "prepared": trim_decimal(prepared_total),
            "remaining": trim_decimal(
                max(Decimal("0"), notification.total_quantity - prepared_total)
            ),
            "instalments": [
                {
                    "pi": line.pi,
                    "batch": line.batch_no,
                    "quantity": trim_decimal(line.quantity),
                    "prepared": trim_decimal(prepared_by_instalment.get(line.pk, Decimal("0"))),
                    "remaining": trim_decimal(
                        max(
                            Decimal("0"),
                            line.quantity - prepared_by_instalment.get(line.pk, Decimal("0")),
                        )
                    ),
                }
                for line in notification.instalments.all()
            ],
        }
    return data


@login_required(login_url="dcp:login")
def preparation_entry(request):
    """التجهيز: تلات أقسام — بجزات التصدير، شكاير التصدير، شكاير المحلي."""
    counts = {key: Preparation.objects.filter(section=key).count() for key in PREP_SECTIONS}
    recent = list(
        Preparation.objects.select_related("bag", "created_by", "notification", "instalment")[:12]
    )
    for row in recent:
        row.tons = sacks_tons(row.sacks_count)
        row.focus_id = f"focus-prep-{row.pk}"
        row.where = _prep_where(row)
        row.section_label = dict(PREPARATION_SECTIONS).get(row.section, "التجهيز")
    return render(request, "dcp/preparation.html", {
        "shift": rotation.shift_at(timezone.now()),
        "sections": [
            {"key": key, "name": info["name"], "count": counts.get(key, 0)}
            for key, info in PREP_SECTIONS.items()
        ],
        "rows": recent,
    })


@login_required(login_url="dcp:login")
def preparation_section(request, section):
    """قسم تجهيز: رقم الإخطار والـ PI فوق، والأرقام تحت في الشيت — كله دفعة واحدة."""
    section = (section or "").replace("-", "_")
    info = PREP_SECTIONS.get(section)
    if info is None:
        messages.error(request, "القسم ده مش موجود.")
        return redirect("dcp:preparation")
    page = reverse("dcp:preparation_section", args=[section])

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        wants_notice = info.get("notice", True)
        notice_no = (request.POST.get("notice") or "").strip() if wants_notice else ""
        pi = (request.POST.get("pi") or "").strip() if wants_notice else ""
        problems = []

        notification = None
        instalment = None
        if wants_notice and not notice_no.isdigit():
            problems.append("رقم الإخطار مطلوب.")
        elif wants_notice:
            notification = SalesNotification.objects.filter(
                kind=info["kind"], number=int(notice_no)
            ).first()
            if notification is None:
                problems.append(f"الإخطار رقم {notice_no} مش موجود.")

        if notification is not None:
            instalments = list(notification.instalments.all())
            if not pi:
                problems.append("رقم الـ PI مطلوب.")
            else:
                instalment = next(
                    (line for line in instalments if (line.pi or "").strip().lower() == pi.lower()),
                    None,
                )
                if instalment is None:
                    problems.append(f"PI {pi} مش في الإخطار {notice_no}.")

        rows = _prep_rows_from_post(request)
        if not rows:
            problems.append("مفيش أرقام في الشيت.")

        seen = set()
        prepared_rows = []
        rows_ready = instalment is not None if wants_notice else True
        if rows_ready:
            for row in rows:
                label = row["ton"]
                bag, bag_problem = _bag_from_ton(row["ton"], row["code"])
                if bag is None:
                    problems.append(bag_problem)
                    continue
                if bag.pk in seen:
                    problems.append(f"الطن {label}: مكرر في الشيت.")
                    continue
                seen.add(bag.pk)

                if info["sacks"] and not wants_notice:
                    # المحلي: العدد بيتقرا من سجل تعبئة الطن، مش بيتكتب في الشيت.
                    packed_group = SackGroup.objects.filter(source_bag=bag).first()
                    sacks_count = packed_group.sacks_count if packed_group is not None else 0
                    if sacks_count <= 0:
                        problems.append(f"الطن {label}: مش متعبّى شكاير.")
                        continue
                elif info["sacks"]:
                    try:
                        sacks_count = int(row["sacks"] or "0")
                    except ValueError:
                        sacks_count = 0
                    if sacks_count <= 0:
                        problems.append(f"الطن {label}: عدد الشكاير مطلوب.")
                        continue
                else:
                    sacks_count = 0

                bag_line = DeliveryLine.objects.filter(bag=bag).exists()
                sack_line = DeliveryLine.objects.filter(sack_group__source_bag=bag).exists()
                if info["sacks"] and not sack_line:
                    problems.append(f"الطن {label}: مش متسلّم شكاير.")
                    continue
                if not info["sacks"] and not bag_line:
                    problems.append(f"الطن {label}: مش متسلّم بجزات.")
                    continue

                previous = Preparation.objects.filter(bag=bag).select_related(
                    "notification", "instalment"
                ).first()
                if previous is not None:
                    where = _prep_where(previous)
                    problems.append(f"الطن {label}: متجهّز قبل كده" + (f" في {where}" if where else "") + ".")
                    continue

                loading_line = LoadingLine.objects.filter(bag=bag).select_related("loading").first()
                if loading_line is not None:
                    problems.append(f"الطن {label}: متحمّل قبل كده.")
                    continue

                pack_batch = ""
                if not wants_notice:
                    packed_group = SackGroup.objects.filter(source_bag=bag).first()
                    pack_batch = (packed_group.packing_batch or "").strip() if packed_group else ""
                batch_no = (instalment.batch_no or "").strip() if instalment is not None else pack_batch
                bag_batch = (bag.batch.code if bag.batch_id else "").strip()
                if batch_no and bag_batch and bag_batch.lower() != batch_no.lower():
                    problems.append(
                        f"الطن {label}: باتشه {bag_batch} مش باتش الدفعة {batch_no}."
                    )
                    continue

                prepared_rows.append({"bag": bag, "sacks": sacks_count, "batch": batch_no})

        if problems:
            messages.error(request, "ما اتحفظش — " + " · ".join(problems))
            return redirect(page)

        with transaction.atomic():
            report = _shift_report(timezone.now())[0]
            for row in prepared_rows:
                Preparation.objects.create(
                    bag=row["bag"],
                    section=section,
                    notification=notification,
                    instalment=instalment,
                    packing_batch=row["batch"],
                    sacks_count=row["sacks"],
                    created_by=request.user,
                    report=report,
                )
        what = f"{len(prepared_rows)} طن"
        if info["sacks"]:
            total_sacks = sum(row["sacks"] for row in prepared_rows)
            what = f"{len(prepared_rows)} طن · {total_sacks} شيكارة"
        if notification is not None:
            messages.success(
                request,
                f"اتجهّز {what} على {notification.kind_label} {notification.number}"
                + (f" · PI {instalment.pi}" if instalment is not None and instalment.pi else "") + ".",
            )
        else:
            batches = sorted({row["batch"] for row in prepared_rows if row["batch"]})
            messages.success(
                request,
                f"اتجهّز {what} — {info['name']}"
                + (f" · باتش {' · '.join(batches)}" if batches else "") + ".",
            )
        return redirect(page)

    bags = list(
        Bag.objects.select_related("report", "group", "cycle", "batch").order_by(
            "-cycle__number", "-report__date", "number"
        )
    )
    recent = list(
        Preparation.objects.filter(section=section)
        .select_related("bag", "created_by", "notification", "instalment")[:15]
    )
    for row in recent:
        row.tons = sacks_tons(row.sacks_count)
        row.where = _prep_where(row)
    return render(request, "dcp/preparation_sheet.html", {
        "section": section,
        "shift": rotation.shift_at(timezone.now()),
        "info": info,
        "sections": [{"key": key, "name": value["name"]} for key, value in PREP_SECTIONS.items()],
        "ton_json": json.dumps(_prep_ton_rows(bags), ensure_ascii=False),
        "notice_json": json.dumps(_prep_notice_json(), ensure_ascii=False),
        "rows": recent,
        "blank_rows": range(8),
    })

@login_required(login_url="dcp:login")
def delivery_hub(request):
    if request.method == "POST":
        messages.error(request, _t("التسليم ما اتسجلش. اختار نوع التسليم وافتح النموذج الجديد."))
        return redirect("dcp:delivery")
    return render(request, "dcp/delivery_hub.html", {
        "deliveries": Delivery.objects.select_related("customer").prefetch_related("lines")[:20],
    })


def _delivery_window_note(request, report):
    # وردية لسه ما اتسجلش فيها حاجة = مفيش تقرير، ومفيش نافذة تعديل عليها.
    if report is None:
        return False, _t("الوردية دي لسه ما اتسجلش فيها حاجة — مفيش حاجة تتعدل عليها."), ""
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    return can_edit, cannot_reason, rotation.window_text(request.user, report)


@login_required(login_url="dcp:login")
def delivery_bags_done(request):
    """ما تم تسليمه بجزات في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows = [
        {
            "number": line.bag.number,
            "code": line.bag.cycle.number if line.bag.cycle_id else "",
            "classification": line.bag.classification,
            "when": _delivery_time(line.delivery),
            "focus": f"focus-bag-{line.pk}",
        }
        for line in _delivery_saved_lines(report)
    ]
    return render(request, "dcp/delivery_bags_done.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })


@login_required(login_url="dcp:login")
def delivery_sacks_done(request):
    """ما تم تسليمه شكاير في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows = [
        {
            "number": line.sack_group.source_bag.number,
            "code": line.sack_group.source_bag.cycle.number if line.sack_group.source_bag.cycle_id else "",
            "batch": line.sack_group.packing_batch,
            "sacks": line.sack_group.sacks_count,
            "tons": sacks_tons(line.sack_group.sacks_count, line.sack_group.weight_per_sack_kg),
            "when": _delivery_time(line.delivery),
            "focus": f"focus-sack-{line.pk}",
        }
        for line in _delivery_saved_sacks(report)
    ]
    return render(request, "dcp/delivery_sacks_done.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })


# ---------------------------------------------------------------------------
# مرتجع من المخزن: بيلغي تسليم سطر اتسلّم ويرجّع الكمية مكانها
# ---------------------------------------------------------------------------

RETURN_SECTIONS = {"bags": "bag", "sacks": "sack"}


def return_section_url(section):
    """اسم الرابط بتاع القسم — بجزات ولا شكاير."""
    return "dcp:return_store_bags" if section == "bags" else "dcp:return_store_sacks"


def return_what(record):
    """نص الكمية في المرتجع: بجزة برقمها، أو طن شكاير."""
    if record.kind == "bag":
        return f"{_t('بجزة')} {record.ton_number}"
    return f"{record.tons} {_t('طن شكاير')}"


def _save_warehouse_return(request, line, kind, report=None, batch_key=""):
    """بيسجّل المرتجع ويشيل سطر التسليم في نفس القفل — التسليم بيتلغي فعلًا.

    المرتجع بيتحسب على الوردية اللي اتعمل فيها دلوقتي، مش على وردية التسليم
    الأصلية — عشان يظهر في «ما تم رجوعه» وسجل النشاط في وقته.
    """
    delivery = line.delivery
    user = request.user if getattr(request.user, "is_authenticated", False) else None
    with transaction.atomic():
        if kind == "bag":
            bag = line.bag
            _lock_delivery_tons([bag.pk])
            record = WarehouseReturn.objects.create(
                kind="bag",
                batch_key=batch_key,
                report=report if report is not None else delivery.report,
                delivery_at=delivery.delivered_at,
                ton_number=bag.number,
                c_number=(bag.c_number or bag.cycle.number) if bag.cycle_id else "",
                bag=bag,
                created_by=user,
            )
        else:
            group = line.sack_group
            bag = group.source_bag
            _lock_delivery_tons([bag.pk])
            record = WarehouseReturn.objects.create(
                kind="sack",
                batch_key=batch_key,
                report=report if report is not None else delivery.report,
                delivery_at=delivery.delivered_at,
                ton_number=bag.number,
                c_number=(bag.c_number or bag.cycle.number) if bag.cycle_id else "",
                batch=group.packing_batch,
                sacks_count=group.sacks_count,
                weight_per_sack_kg=group.weight_per_sack_kg,
                sack_group=group,
                created_by=user,
            )
        line.delete()
        # تسليم بقى من غير سطور مش بيفضل معلّق في السجل.
        Delivery.objects.filter(pk=delivery.pk, lines__isnull=True).delete()
    return record


@login_required(login_url="dcp:login")
def return_hub(request):
    """مرتجع المخزن: قسمين — بجزات وطن شكاير."""
    return render(request, "dcp/return_hub.html", {
        "returns": WarehouseReturn.objects.select_related("created_by")[:20],
        # مرتجع العملاء كمية مجرّدة — بتتعرض لوحدها، وما بتتخلطش بعدد البجزات.
        "customer_tons": trim_decimal(_customer_return_stock_tons()),
    })


def _ensure_delivery_report(request):
    """تقرير الوردية الحالية — بيتعمل لوحده زي شاشات الإدخال، عشان المرتجع يتحسب في ورديته."""
    shift = rotation.shift_at(timezone.now())
    report, _created = DcpReport.objects.get_or_create(
        date=shift["date"],
        shift_no=shift["slot"],
        shift_group=shift["group"],
        defaults={"cycle_day": shift.get("cycle_day"), "created_by": request.user},
    )
    return report


def _return_tons(record):
    """وزن المرتجع بالطن — البجزة وزنها من البجزة، والشكاير عدد × وزن الشيكارة."""
    if record.kind == "sack":
        return (Decimal(record.sacks_count or 0) * Decimal(record.weight_per_sack_kg or 25)) / Decimal("1000")
    bag = record.bag
    if bag is not None and bag.weight_kg:
        return Decimal(bag.weight_kg) / Decimal("1000")
    return Decimal("1")


def _tons_text(value):
    """رقم الطن من غير أصفار زيادة: 1 و 1.5 و 0.75."""
    text = format(Decimal(value).normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _return_line(kind, raw_pk):
    """سطر التسليم بالرقم، مع كل اللي بنحتاجه في الشاشة."""
    if not str(raw_pk).isdigit():
        return None
    return DeliveryLine.objects.filter(pk=int(raw_pk)).select_related(
        "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
    ).first()


def _return_line_problem(kind, line):
    """سبب رفض السطر — فاضي يعني ينفع يترجع."""
    if line is None:
        return _t("السطر مش موجود في التسليم.")
    if kind == "bag" and not line.bag_id:
        return _t("السطر ده مش بجزة.")
    if kind == "sack" and not line.sack_group_id:
        return _t("السطر ده مش شكاير.")
    bag = line.bag if kind == "bag" else line.sack_group.source_bag
    if LoadingLine.objects.filter(bag=bag).exists():
        return _t("الطن {number} اتحمّل — ما ينفعش يترجع.").format(number=bag.number)
    return ""


def _return_row(kind, line):
    """بيانات السطر اللي بتتعرض في شاشة التأكيد."""
    if kind == "bag":
        bag = line.bag
        return {
            "line": line.pk,
            "number": bag.number,
            "code": bag.cycle.number if bag.cycle_id else "",
            "batch": "",
            "tons": _tons_text(Decimal(bag.weight_kg or 1000) / Decimal("1000")),
            "delivered": _delivered_label(line.delivery),
        }
    group = line.sack_group
    bag = group.source_bag
    return {
        "line": line.pk,
        "number": bag.number,
        "code": bag.cycle.number if bag.cycle_id else "",
        "batch": group.packing_batch,
        "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
        "delivered": _delivered_label(line.delivery),
    }


def _return_selection(kind, raw_lines, numbers_text=""):
    """المختار من القايمة أو من أرقام مكتوبة — بيرجّع (سطور، مشاكل، مجموع الأطنان)."""
    rows, problems, seen = [], [], set()

    def take(line, label):
        if line is None:
            problems.append(_t("الطن {number} مش في المخزن — مش متسلّم أو رجع قبل كده.").format(number=label))
            return
        if line.pk in seen:
            return
        seen.add(line.pk)
        problem = _return_line_problem(kind, line)
        if problem:
            problems.append(problem)
            return
        rows.append(_return_row(kind, line))

    for raw in raw_lines:
        if str(raw).strip():
            take(_return_line(kind, raw), str(raw).strip())

    numbers = [int(n) for n in re.findall(r"\d+", numbers_text or "")]
    for number in numbers:
        qs = DeliveryLine.objects.filter(bag__number=number) if kind == "bag" else \
            DeliveryLine.objects.filter(sack_group__source_bag__number=number)
        line = qs.select_related(
            "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
        ).first()
        take(line, number)

    total = sum((Decimal(row["tons"].replace(",", ".")) for row in rows), Decimal("0"))
    return rows, problems, total


RETURN_PAGE_SIZE = 100


def _return_stock_lines(kind, search=""):
    """المخزون اللي ينفع يترجع: اتسلّم للمخزن ولسه ما اتحمّلش — من أي وردية.

    التحميل بيتفحص على رقم الطن نفسه (سطر تحميل واحد لكل بجزة)، فسؤال
    «اتحمّل ولا لأ» ليه إجابة قاطعة من البجزة مش من التسليم.
    """
    if kind == "bag":
        lines = DeliveryLine.objects.filter(bag__isnull=False, bag__loading_line__isnull=True)
    else:
        lines = DeliveryLine.objects.filter(
            sack_group__isnull=False, sack_group__source_bag__loading_line__isnull=True
        )
    term = (search or "").strip()
    if term.isdigit():
        number = int(term)
        if kind == "bag":
            lines = lines.filter(Q(bag__number=number) | Q(bag__cycle__number=number))
        else:
            lines = lines.filter(
                Q(sack_group__source_bag__number=number)
                | Q(sack_group__source_bag__cycle__number=number)
                | Q(sack_group__packing_batch__iexact=term)
            )
    elif term:
        if kind == "bag":
            lines = lines.filter(bag__cycle__number__iexact=term)
        else:
            lines = lines.filter(
                Q(sack_group__packing_batch__iexact=term) | Q(sack_group__classification__iexact=term)
            )
    if kind == "bag":
        return lines.select_related("bag__cycle", "delivery__report").order_by("-delivery__delivered_at", "pk")
    return lines.select_related(
        "sack_group__source_bag__cycle", "delivery__report"
    ).order_by("-delivery__delivered_at", "pk")


def _delivered_label(delivery):
    """تاريخ ووردية التسليم الأصلي — الطن داخل المخزن امتى."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    shift_code = delivery.report.code if delivery.report_id else ""
    stamp = f"{moment:%d/%m/%Y}"
    return f"{stamp} · {shift_code}" if shift_code else stamp


@login_required(login_url="dcp:login")
def return_store_section(request, section):
    """قسم المرتجع: كل طن في المخزن لسه ما اتحمّلش جنبه زرار رجّع."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    if request.method == "POST" and report is None:
        report = _ensure_delivery_report(request)
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    search = (request.GET.get("q") or "").strip()

    if request.method == "POST":
        raw = (request.POST.get("line") or "").strip()
        line = None
        if raw.isdigit():
            line = DeliveryLine.objects.filter(pk=int(raw)).select_related(
                "bag__cycle", "delivery__report", "sack_group__source_bag__cycle"
            ).first()
        right_kind = line is not None and (
            (kind == "bag" and line.bag_id) or (kind == "sack" and line.sack_group_id)
        )
        if not right_kind:
            messages.error(request, _t("السطر ده مش موجود في التسليم — ما ينفعش يترجع."))
            return redirect(return_section_url(section))
        bag = line.bag if kind == "bag" else line.sack_group.source_bag
        if LoadingLine.objects.filter(bag=bag).exists():
            messages.error(
                request,
                _t("الطن {number} اتحمّل — ما ينفعش يترجع.").format(number=bag.number),
            )
            return redirect(return_section_url(section))
        if not can_edit:
            messages.error(request, cannot_reason or _t("المرتجع مقفول."))
            return redirect(return_section_url(section))
        record = _save_warehouse_return(request, line, kind, report)
        messages.success(request, _t("اتسجل مرتجع {what} — التسليم اتلغى.").format(what=return_what(record)))
        return redirect("dcp:return_done")

    lines = list(_return_stock_lines(kind, search)[:RETURN_PAGE_SIZE + 1])
    more = len(lines) > RETURN_PAGE_SIZE
    lines = lines[:RETURN_PAGE_SIZE]
    rows = []
    for line in lines:
        if kind == "bag":
            bag = line.bag
            rows.append({
                "line": line.pk, "number": bag.number,
                "code": bag.cycle.number if bag.cycle_id else "",
                "batch": "", "tons": "",
                "delivered": _delivered_label(line.delivery),
                "when": _delivery_time(line.delivery),
            })
        else:
            group = line.sack_group
            bag = group.source_bag
            rows.append({
                "line": line.pk, "number": bag.number,
                "code": bag.cycle.number if bag.cycle_id else "",
                "batch": group.packing_batch,
                "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
                "delivered": _delivered_label(line.delivery),
                "when": _delivery_time(line.delivery),
            })
    total = _return_stock_lines(kind, search).count()
    return render(request, "dcp/return_store.html", {
        "kind": kind,
        "section": section,
        "report": report,
        "shift": current,
        "rows": rows,
        "total": total,
        "more": more,
        "search": search,
        "page_size": RETURN_PAGE_SIZE,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })


@login_required(login_url="dcp:login")
def return_confirm(request, section):
    """تأكيد المرتجع: بنعرض بيانات كل طن مختار قبل ما يترجع."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    report = _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)
    rows, problems, total = _return_selection(
        kind, request.GET.getlist("line"), request.GET.get("numbers") or ""
    )
    if not rows and not problems:
        messages.error(request, _t("ما اخترتش حاجة — علّم على طن أو اكتب رقمه."))
        return redirect(return_section_url(section))
    return render(request, "dcp/return_confirm.html", {
        "kind": kind,
        "section": section,
        "shift": rotation.shift_at(timezone.now()),
        "rows": rows,
        "problems": problems,
        "total": _tons_text(total),
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })


@login_required(login_url="dcp:login")
def return_apply(request, section):
    """تنفيذ المرتجع لكل المختار مرة واحدة — يا كلهم يا ولا واحد."""
    kind = RETURN_SECTIONS.get(section)
    if kind is None:
        messages.error(request, _t("القسم ده مش موجود."))
        return redirect("dcp:return_store")
    if request.method != "POST":
        return redirect(return_section_url(section))

    report = _delivery_report()
    if report is None:
        report = _ensure_delivery_report(request)
    can_edit, cannot_reason, _window = _delivery_window_note(request, report)
    rows, problems, total = _return_selection(kind, request.POST.getlist("line"))
    if problems:
        messages.error(request, _t("ما اترجعش حاجة: ") + " · ".join(problems))
        return redirect(return_section_url(section))
    if not rows:
        messages.error(request, _t("ما اخترتش حاجة — علّم على طن أو اكتب رقمه."))
        return redirect(return_section_url(section))
    if not can_edit:
        messages.error(request, cannot_reason or _t("المرتجع مقفول."))
        return redirect(return_section_url(section))

    batch_key = uuid4().hex[:12]
    try:
        with transaction.atomic():
            for row in rows:
                line = _return_line(kind, row["line"])
                problem = _return_line_problem(kind, line)
                if problem:
                    raise ValueError(problem)
                _save_warehouse_return(request, line, kind, report, batch_key=batch_key)
    except ValueError as error:
        messages.error(request, _t("ما اترجعش حاجة: ") + str(error))
        return redirect(return_section_url(section))

    messages.success(
        request,
        _t("اتسجل مرتجع {tons} طن ({count} سطر) — التسليمات اتلغت.").format(
            tons=_tons_text(total), count=len(rows)
        ),
    )
    target = reverse("dcp:return_done")
    if report is not None:
        target += f"?report={report.pk}"
    return redirect(f"{target}&batch={batch_key}#focus-batch-{batch_key}")


@login_required(login_url="dcp:login")
def return_done(request):
    """اللي رجع من المخزن في الوردية دي — قراءة بس."""
    current = rotation.shift_at(timezone.now())
    report = _report_from_query(request) or _delivery_report()
    records = (
        WarehouseReturn.objects.filter(report=report).select_related("created_by")
        if report is not None else WarehouseReturn.objects.none()
    )
    rows = [
        {
            "pk": record.pk,
            "kind": record.get_kind_display(),
            "number": record.ton_number,
            "code": record.c_number,
            "batch": record.batch,
            "what": record.tons if record.kind == "sack" else "—",
            "delivered": record.delivery_at,
            "when": record.returned_at,
            "who": (record.created_by.get_full_name() or record.created_by.username) if record.created_by else "",
            "batch_key": record.batch_key,
        }
        for record in records
    ]
    return render(request, "dcp/return_done.html", {
        "report": report, "shift": current, "rows": rows,
    })


# ---------------------------------------------------------------------------
# مرتجع من العملاء: كمية بالطن من غير رقم طن ولا رقم C
# ---------------------------------------------------------------------------


def _customer_return_form(request):
    """قيم فورم مرتجع العملاء زي ما المستخدم كتبها — عشان تفضل لو فيه خطأ."""
    return {
        "customer_name": (request.POST.get("customer_name") or "").strip(),
        "returned_on": (request.POST.get("returned_on") or "").strip(),
        "tons": (request.POST.get("tons") or "").strip(),
        "note": (request.POST.get("note") or "").strip(),
    }


def _customer_return_errors(values):
    """أخطاء الفورم — فاضية يعني ينفع يتسجل."""
    errors = []
    if not values["customer_name"]:
        errors.append(_t("اكتب اسم العميل."))
    if not values["returned_on"]:
        errors.append(_t("اختار تاريخ المرتجع."))
    else:
        try:
            date.fromisoformat(values["returned_on"])
        except ValueError:
            errors.append(_t("تاريخ المرتجع مش مفهوم."))
    raw = values["tons"].replace(",", ".")
    if not raw:
        errors.append(_t("اكتب الكمية بالطن."))
    else:
        try:
            tons = Decimal(raw)
        except InvalidOperation:
            errors.append(_t("الكمية لازم تكون رقم."))
        else:
            if tons <= 0:
                errors.append(_t("الكمية لازم تكون أكبر من صفر."))
    return errors


def _customer_return_stock_tons():
    """رصيد مرتجع العملاء: مجموع (الكمية − اللي اتصرف فيه) لكل السطور اللي ما اتمسحتش."""
    total = Decimal("0")
    rows = CustomerReturn.objects.filter(deleted_at__isnull=True).annotate(
        disposed=Sum("disposals__tons", filter=Q(disposals__deleted_at__isnull=True))
    )
    for record in rows:
        total += (record.tons or Decimal("0")) - (record.disposed or Decimal("0"))
    return total


# الأدوار اللي ليها تعديل ومسح مرتجع العملاء على طول.
CUSTOMER_RETURN_EDIT_ROLES = (
    "shift_head", "chemist", "supervisor",          # رئيس وردية / كميائي / مشرف
    "department_head", "manager", "admin",          # رئيس قسم / مدير / أدمن
)

# «أو خلال الوردية»: سؤال مفتوح معاه — أي حد شغّال الوردية، ولا الأدوار التلاتة بس؟
# True = أي حد ورديته مفتوحة للتعديل (السلوك الحالي)، False = الأدوار اللي فوق بس.
# التغيير سطر واحد هنا وخلاص.
CUSTOMER_RETURN_ANYONE_IN_SHIFT = True


def _customer_return_perm(request, record):
    """مين يعدّل أو يمسح مرتجع عميل: الكميائي أو المشرف أو رئيس الوردية (ورئيس القسم والمدير)، أو خلال الوردية."""
    user = request.user
    if not getattr(user, "is_authenticated", False):
        return False, _t("لازم تسجل دخول الأول.")
    if getattr(user, "is_superuser", False) or getattr(user, "role", "") in CUSTOMER_RETURN_EDIT_ROLES:
        return True, ""
    if CUSTOMER_RETURN_ANYONE_IN_SHIFT and record.report_id:
        return rotation.can_edit(user, record.report)
    return False, _t("التعديل والمسح للكميائي أو المشرف أو رئيس الوردية — أو خلال الوردية.")


def _customer_return_who(user):
    if user is None:
        return ""
    return user.get_full_name() or user.username


@login_required(login_url="dcp:login")
def customer_returns(request):
    """مرتجع من العملاء: كمية بالطن بس — بتدخل المخزن ككمية لحد ما يتسجل التصرف."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        values = _customer_return_form(request)
        errors = _customer_return_errors(values)
        if report is None and can_edit is False and not errors:
            report = _ensure_delivery_report(request)
            can_edit, cannot_reason, window = _delivery_window_note(request, report)
        if not errors and not can_edit:
            errors.append(cannot_reason or _t("المرتجع مقفول."))
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            customer = Customer.objects.filter(name__iexact=values["customer_name"]).first()
            record = CustomerReturn.objects.create(
                customer=customer,
                customer_name=customer.name if customer else values["customer_name"],
                returned_on=date.fromisoformat(values["returned_on"]),
                tons=Decimal(values["tons"].replace(",", ".")),
                note=values["note"],
                report=report,
                created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل مرتجع {tons} طن من {customer} — دخل رصيد المخزن ككمية.").format(
                    tons=trim_decimal(record.tons), customer=record.customer_name
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    records = list(
        CustomerReturn.objects.filter(deleted_at__isnull=True)
        .select_related("customer", "created_by", "report")
        .prefetch_related("disposals")
    )
    open_rows = []
    closed_rows = []
    for record in records:
        allowed, _why = _customer_return_perm(request, record)
        row = {
            "pk": record.pk,
            "customer": record.customer_name,
            "when": record.returned_on,
            "tons": trim_decimal(record.tons),
            "remaining": trim_decimal(record.remaining_tons),
            "note": record.note,
            "who": _customer_return_who(record.created_by),
            "created_at": record.created_at,
            "can_change": allowed,
            "edited": record.edited_at is not None,
        }
        if record.is_open:
            open_rows.append(row)
        else:
            closed_rows.append(row)
    return render(request, "dcp/customer_returns.html", {
        "shift": current,
        "report": report,
        "open_rows": open_rows,
        "closed_rows": closed_rows[:20],
        "stock_tons": trim_decimal(_customer_return_stock_tons()),
        "customers": Customer.objects.filter(is_active=True),
        "today": timezone.localdate().isoformat(),
        "values": _customer_return_form(request) if request.method == "POST" else {
            "customer_name": "", "returned_on": timezone.localdate().isoformat(), "tons": "", "note": "",
        },
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
    })


@login_required(login_url="dcp:login")
def customer_return_dispose(request, pk):
    """تسجيل التصرف في كمية من مرتجع العملاء — تصرف أو بيع أو تحميل."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده اتمسح — ما ينفعش يتصرف فيه."))
        return redirect("dcp:return_customers")
    report = _delivery_report()
    can_edit, cannot_reason = _customer_return_perm(request, record)
    window = _delivery_window_note(request, report)[2]
    remaining = record.remaining_tons

    if request.method == "POST":
        raw_tons = (request.POST.get("tons") or "").strip().replace(",", ".")
        kind = (request.POST.get("kind") or "dispose").strip()
        raw_day = (request.POST.get("disposed_on") or "").strip()
        note = (request.POST.get("note") or "").strip()
        errors = []
        if kind not in dict(CUSTOMER_RETURN_DISPOSALS):
            errors.append(_t("اختار نوع التصرف."))
        if not raw_tons:
            errors.append(_t("اكتب الكمية اللي اتصرف فيها."))
        else:
            try:
                tons = Decimal(raw_tons)
            except InvalidOperation:
                errors.append(_t("الكمية لازم تكون رقم."))
                tons = None
            if tons is not None:
                if tons <= 0:
                    errors.append(_t("الكمية لازم تكون أكبر من صفر."))
                elif tons > remaining:
                    errors.append(
                        _t("الباقي في المخزن {left} طن بس — ما ينفعش تصرف أكتر منه.").format(
                            left=trim_decimal(remaining)
                        )
                    )
        if not raw_day:
            errors.append(_t("اختار تاريخ التصرف."))
        else:
            try:
                disposed_on = date.fromisoformat(raw_day)
            except ValueError:
                errors.append(_t("تاريخ التصرف مش مفهوم."))
        if not can_edit:
            errors.append(cannot_reason or _t("المرتجع مقفول."))
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            CustomerReturnDisposal.objects.create(
                customer_return=record,
                kind=kind,
                tons=tons,
                disposed_on=disposed_on,
                note=note,
                created_by=request.user,
            )
            messages.success(
                request,
                _t("اتسجل تصرف {tons} طن من مرتجع {customer} — الباقي {left} طن.").format(
                    tons=trim_decimal(tons),
                    customer=record.customer_name,
                    left=trim_decimal(record.remaining_tons),
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    return render(request, "dcp/customer_return_dispose.html", {
        "record": record,
        "remaining": trim_decimal(remaining),
        "kinds": CUSTOMER_RETURN_DISPOSALS,
        "today": timezone.localdate().isoformat(),
        "shift": rotation.shift_at(timezone.now()),
        "window": window,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "disposals": record.disposals.filter(deleted_at__isnull=True).select_related("created_by"),
    })


@login_required(login_url="dcp:login")
def customer_return_edit(request, pk):
    """تعديل مرتجع عميل اتسجل غلط — الكمية ما تنزلش تحت اللي اتصرف فيه."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده اتمسح — ما ينفعش يتعدل."))
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    disposed = record.disposed_tons

    if request.method == "POST":
        if not allowed:
            messages.error(request, why or _t("مش مسموح لك تعدّل المرتجع ده."))
            return redirect("dcp:return_customers")
        values = _customer_return_form(request)
        errors = _customer_return_errors(values)
        new_tons = None
        if not errors:
            new_tons = Decimal(values["tons"].replace(",", "."))
            if new_tons < disposed:
                errors.append(
                    _t("اتصرف في {disposed} طن من الكمية دي — ما ينفعش تخليها {tons} طن.").format(
                        disposed=trim_decimal(disposed), tons=trim_decimal(new_tons)
                    )
                )
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            customer = Customer.objects.filter(name__iexact=values["customer_name"]).first()
            record.customer = customer
            record.customer_name = customer.name if customer else values["customer_name"]
            record.returned_on = date.fromisoformat(values["returned_on"])
            record.tons = new_tons
            record.note = values["note"]
            record.edited_at = timezone.now()
            record.edited_by = request.user
            record.save(update_fields=[
                "customer", "customer_name", "returned_on", "tons", "note", "edited_at", "edited_by",
            ])
            messages.success(
                request,
                _t("اتعدّل مرتجع {customer} — الكمية بقت {tons} طن، والباقي {left} طن.").format(
                    customer=record.customer_name,
                    tons=trim_decimal(record.tons),
                    left=trim_decimal(record.remaining_tons),
                ),
            )
            return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")

    return render(request, "dcp/customer_return_edit.html", {
        "record": record,
        "disposed": trim_decimal(disposed),
        "remaining": trim_decimal(record.remaining_tons),
        "customers": Customer.objects.filter(is_active=True),
        "values": {
            "customer_name": record.customer_name,
            "returned_on": record.returned_on.isoformat(),
            "tons": trim_decimal(record.tons),
            "note": record.note,
        } if request.method != "POST" else _customer_return_form(request),
        "can_change": allowed,
        "edit_reason": why,
        "shift": rotation.shift_at(timezone.now()),
    })


@login_required(login_url="dcp:login")
def customer_return_delete(request, pk):
    """مسح مرتجع عميل — بيتشال من الرصيد، وحركته تفضل في سجل النشاط."""
    record = get_object_or_404(
        CustomerReturn.objects.select_related("customer", "report"), pk=pk
    )
    if request.method != "POST":
        return redirect("dcp:return_customers")
    if record.deleted_at is not None:
        messages.error(request, _t("المرتجع ده متمسوح خلاص."))
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    if not allowed:
        messages.error(request, why or _t("مش مسموح لك تمسح المرتجع ده."))
        return redirect("dcp:return_customers")
    record.deleted_at = timezone.now()
    record.deleted_by = request.user
    record.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(
        request,
        _t("اتمسح مرتجع {customer} ({tons} طن) — خرج من رصيد المخزن.").format(
            customer=record.customer_name, tons=trim_decimal(record.tons)
        ),
    )
    return redirect("dcp:return_customers")


@login_required(login_url="dcp:login")
def customer_return_disposal_delete(request, pk):
    """مسح تصرف اتسجل غلط — الكمية ترجع للباقي في المخزن."""
    disposal = get_object_or_404(
        CustomerReturnDisposal.objects.select_related("customer_return__report", "customer_return"), pk=pk
    )
    record = disposal.customer_return
    if request.method != "POST":
        return redirect("dcp:return_customers")
    allowed, why = _customer_return_perm(request, record)
    if not allowed:
        messages.error(request, why or _t("مش مسموح لك تمسح التصرف ده."))
        return redirect(reverse("dcp:return_customers") + f"#focus-cr-{record.pk}")
    if disposal.deleted_at is not None:
        messages.error(request, _t("التصرف ده متمسوح خلاص."))
        return redirect(reverse("dcp:customer_return_dispose", args=[record.pk]))
    disposal.deleted_at = timezone.now()
    disposal.deleted_by = request.user
    disposal.save(update_fields=["deleted_at", "deleted_by"])
    messages.success(
        request,
        _t("اتمسح تصرف {tons} طن — الباقي في المخزن {left} طن.").format(
            tons=trim_decimal(disposal.tons), left=trim_decimal(record.remaining_tons)
        ),
    )
    return redirect(reverse("dcp:customer_return_dispose", args=[record.pk]))


def _lock_delivery_tons(ids):
    # Both packing and delivery take the same locks, in the same order.
    list(Bag.objects.select_for_update().filter(pk__in=ids).order_by("pk").values_list("pk", flat=True))


# التسليم: المخزن واحد، ومفيش كنسة ولا ملاحظة ولا عميل على الشاشة.
DELIVERY_BROOM_KG = Decimal("0")
# صفوف البداية في شيت التسليم — الشيت بيزيد لوحده مع كل طن بيتكتب.
DELIVERY_START_ROWS = 3


def _delivery_report():
    """وردية التسليم: نفس وردية المصنع الحالية."""
    return _shift_report(timezone.now())[0]


def _report_from_query(request):
    """التقرير اللي جاي في الرابط (?report=) — من سجل النشاط لما بنقف على حركة قديمة."""
    raw = (request.GET.get("report") or "").strip()
    if not raw.isdigit():
        return None
    return DcpReport.objects.filter(pk=int(raw)).first()


def _delivery_time(delivery):
    """وقت التسليم بالساعة والدقيقة — الوردية نفسها باينة في الهيدر."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    hour = moment.hour % 12 or 12
    return f"{hour}:{moment.minute:02d} {'ص' if moment.hour < 12 else 'م'}"


def _delivery_saved_lines(report):
    """اللي اتسلّم في الوردية دي — بتتعرض فوق في شيت تسليم البجزات."""
    if report is None:
        return []
    return list(
        DeliveryLine.objects.filter(bag__isnull=False, delivery__report=report)
        .select_related(
            "bag__group", "bag__cycle", "bag__report", "bag__rc_reason", "bag__wc_reason",
            "bag__physical_cause", "bag__group__rc_reason", "bag__group__wc_reason",
            "delivery__report",
        )
        .order_by("-delivery__delivered_at", "pk")
    )


def _delivery_saved_sacks(report):
    """مجموعات الشكاير اللي اتسلّمت في الوردية دي — فوق في شيت تسليم الشكائر."""
    if report is None:
        return []
    return list(
        DeliveryLine.objects.filter(sack_group__isnull=False, delivery__report=report)
        .select_related(
            "sack_group__source_bag", "sack_group__source_bag__group",
            "sack_group__source_bag__cycle",
            "sack_group__source_bag__report", "sack_group__source_bag__rc_reason",
            "sack_group__source_bag__wc_reason", "sack_group__source_bag__physical_cause",
            "delivery__report",
        )
        .order_by("-delivery__delivered_at", "pk")
    )


def _delivery_list_rows(kind, report=None, limit=200):
    """سطور التسليم للقوايم اللي تحت الشيت: بجزات أو شكاير.

    الصف بيوري الطن ورقمه C والكمية ومين سلّم وامتى — نفس اللي شاشات
    «ما تم تسليمه» بتوريه، بس في قايمة تحت الشيت مباشرة.
    """
    if kind == "bag":
        qs = DeliveryLine.objects.filter(bag__isnull=False).select_related(
            "bag__cycle", "delivery__created_by", "delivery__report"
        )
    else:
        qs = DeliveryLine.objects.filter(sack_group__isnull=False).select_related(
            "sack_group__source_bag__cycle", "delivery__created_by", "delivery__report"
        )
    if report is not None:
        qs = qs.filter(delivery__report=report)
    qs = qs.order_by("-delivery__delivered_at", "pk")[:limit]
    rows = []
    for line in qs:
        delivery = line.delivery
        if kind == "bag":
            bag = line.bag
            tons = trim_decimal(Decimal(bag.weight_kg or 1000) / Decimal("1000"))
            qty, qty2 = f"{tons} طن", ""
        else:
            group = line.sack_group
            bag = group.source_bag
            qty = f"{group.sacks_count} شيكارة"
            qty2 = f"{sacks_tons(group.sacks_count, group.weight_per_sack_kg)} طن"
        moment = timezone.localtime(delivery.delivered_at) if timezone.is_aware(
            delivery.delivered_at
        ) else delivery.delivered_at
        rows.append({
            "number": bag.number,
            "code": bag.cycle.number if bag.cycle_id else "",
            "qty": qty,
            "qty2": qty2,
            "who": _person_name(delivery.created_by) if delivery.created_by_id else "—",
            "date": f"{moment:%d/%m/%Y}",
            "time": _delivery_time(delivery),
            "shift": delivery.report.code if delivery.report_id else "",
        })
    return rows


def _delivery_ton_rows(bags):
    """بيانات الشيت: نفس بيانات شيت التعبئة، وبزيادة باتش التعبئة لكل طن متعبّى."""
    rows = _ton_rows(bags)
    batches = dict(
        SackGroup.objects.filter(source_bag__in=bags).values_list("source_bag_id", "packing_batch")
    )
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        if key in rows:
            rows[key]["batch"] = batches.get(bag.pk, "")
            # رقم الـ C في الشيت رقم بس — الحرف C مش جزء من الرقم.
            rows[key]["code"] = str(bag.cycle.number) if bag.cycle_id else ""
    return rows


def _bag_from_ton(number_text, code):
    """طن من رقمه + رقم الـ C. (البجزة، مشكلة) — من غير اسم الصف."""
    number_text = (number_text or "").strip()
    code = (code or "").strip()
    if not number_text:
        return None, ""
    if not number_text.isdigit():
        return None, "رقم الطن أرقام بس"
    # الرقم لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
    same_number = Bag.objects.filter(number=int(number_text))
    if code.isdigit():
        bag = (
            same_number.filter(cycle__number=int(code))
            .select_related("report", "group", "cycle")
            .first()
        )
        if bag is None:
            return None, f"الطن {number_text} مش موجود تحت رقم C {code}"
        return bag, ""
    matches = list(same_number.select_related("report", "group", "cycle")[:2])
    if not matches:
        return None, f"الطن {number_text} مش موجود في الدورة"
    if len(matches) > 1:
        return None, f"اكتب رقم C — الرقم {number_text} موجود في أكتر من دورة"
    return matches[0], ""


def _delivery_row_bag(post, index, default_code):
    """طن الصف: (البجزة، مشكلة). نفس قراءة رقم الطن + رقم الـ C في شيت التعبئة."""
    bag, problem = _bag_from_ton(
        post.get(f"row{index}_bag"),
        (post.get(f"row{index}_code") or "").strip() or default_code,
    )
    if problem:
        return None, f"الصف {index + 1}: {problem}"
    return bag, ""


def _delivery_row_indexes(post):
    return sorted({
        int(key.split("_")[0][3:])
        for key in post
        if key.startswith("row") and key.split("_")[0][3:].isdigit()
    })


def _delivery_bags_rows(post):
    """صفوف شيت تسليم البجزات: طن طن، ومفيش طن يتحرك مرتين.

    الطن يا يتعبّى شكاير يا يتسلّم بجزات، مش الاتنين.
    """
    default_code = (post.get("default_code") or "").strip()
    bags, problems, unavailable, seen = [], [], [], set()
    for index in _delivery_row_indexes(post):
        bag, problem = _delivery_row_bag(post, index, default_code)
        if problem:
            problems.append(problem)
            continue
        # رقم C الافتراضي بيملا الصفوف الفاضية كمان، فاللي مالهوش رقم طن بيتعدّى.
        if bag is None:
            continue
        if bag.pk in seen:
            problems.append(f"الصف {index + 1}: الطن {bag.number} مكتوب مرتين")
            continue
        seen.add(bag.pk)
        if SackGroup.objects.filter(source_bag=bag).exists():
            unavailable.append(f"{bag.number} (متعبّى شكاير — مينفعش يتسلّم بجزات)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (اتسلّم بجزات قبل كده)")
            continue
        bags.append(bag)
    return bags, problems, unavailable


def _delivery_sacks_rows(post):
    """صفوف شيت تسليم الشكائر: الشكاير المتعبّاة بس هي اللي بتتسلّم.

    رقم الطن بيتقري من سجل التعبئة، والباتش بييجي منه. طن مش متعبّى = مفيش تسليم.
    """
    default_code = (post.get("default_code") or "").strip()
    groups, problems, unavailable, seen = [], [], [], set()
    for index in _delivery_row_indexes(post):
        bag, problem = _delivery_row_bag(post, index, default_code)
        if problem:
            problems.append(problem)
            continue
        if bag is None:
            continue
        if bag.pk in seen:
            problems.append(f"الصف {index + 1}: الطن {bag.number} مكتوب مرتين")
            continue
        seen.add(bag.pk)
        group = SackGroup.objects.filter(source_bag=bag).select_related("source_bag").first()
        if group is None:
            unavailable.append(f"{bag.number} (لم يتم التعبئة)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (الطن اتسلّم بجزات قبل كده)")
            continue
        if DeliveryLine.objects.filter(sack_group=group).exists():
            unavailable.append(f"{bag.number} (الشكاير دي اتسلّمت قبل كده)")
            continue
        groups.append(group)
    return groups, problems, unavailable


def _delivery_post_problems_text(problems, row_problems, unavailable):
    """رسالة الرفض: مفيش حاجة اتحفظت، وكل سبب مكتوب."""
    text = "مفيش حاجة اتحفظت"
    if unavailable:
        text += " — مش متاحة: " + " · ".join(unavailable[:12])
    if row_problems:
        text += " — " + " · ".join(row_problems[:6])
    if problems:
        text += " — ناقص: " + " · ".join(problems)
    return text


@login_required(login_url="dcp:login")
def delivery_bags_entry(request):
    """تسليم البجزات: شيت زي تعبئة الشكاير، من غير عمود الباتش."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_bags"

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        bags, row_problems, unavailable = _delivery_bags_rows(request.POST)
        if row_problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], row_problems, unavailable))
            return redirect(page)
        if not bags:
            messages.error(request, "مفيش صفوف فيها رقم طن.")
            return redirect(page)

        blocked = _shift_guard(request, bags)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        with transaction.atomic():
            _lock_delivery_tons([bag.pk for bag in bags])
            # إعادة الفحص تحت القفل: تعبئة أو تسليم متزامن مش هيخلي الطن يتحرك مرتين.
            packed_now = sorted(
                SackGroup.objects.filter(source_bag__in=bags).values_list("source_bag__number", flat=True)
            )
            if packed_now:
                messages.error(
                    request,
                    "مفيش حاجة اتحفظت — أطنان اتعبّت شكاير: " + "، ".join(str(n) for n in packed_now),
                )
                return redirect(page)
            delivered_now = sorted(
                DeliveryLine.objects.filter(bag__in=bags).values_list("bag__number", flat=True)
            )
            if delivered_now:
                messages.error(
                    request,
                    "مفيش حاجة اتحفظت — أطنان اتسلّمت قبل كده: " + "، ".join(str(n) for n in delivered_now),
                )
                return redirect(page)
            delivery = Delivery.objects.create(
                destination=DELIVERY_DESTINATIONS[0][0],
                broom_kg=DELIVERY_BROOM_KG,
                note="",
                created_by=request.user,
                report=report,
            )
            for bag in bags:
                DeliveryLine.objects.create(delivery=delivery, bag=bag)
        messages.success(
            request,
            f"التسليم اتسجل: {len(bags)} طن"
            + (f" على الوردية {report.code}." if report is not None else "."),
        )
        return redirect(page)

    saved = _delivery_saved_lines(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_bags.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "list_kind": "bag",
        "shift_rows": _delivery_list_rows("bag", report),
        "all_rows": _delivery_list_rows("bag", None),
        # الشيت بيبدأ بقليل من الصفوف ويزيد لوحده مع كل طن بيتكتب — مفيش عدد ثابت.
        "blank_rows": list(range(len(saved), len(saved) + DELIVERY_START_ROWS)),
        "empty": not Bag.objects.exists(),
        "ton_json": json.dumps(_delivery_ton_rows(bags), ensure_ascii=False),
    })


@login_required(login_url="dcp:login")
def delivery_sacks_entry(request):
    """تسليم الشكائر: نفس شيت تعبئة الشكاير، والباتش بيظهر لوحده من سجل التعبئة."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_sacks"

    if request.method == "POST":
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        groups, row_problems, unavailable = _delivery_sacks_rows(request.POST)
        if row_problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], row_problems, unavailable))
            return redirect(page)
        if not groups:
            messages.error(request, "مفيش صفوف فيها رقم طن.")
            return redirect(page)

        blocked = _shift_guard(request, [group.source_bag for group in groups])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        with transaction.atomic():
            _lock_delivery_tons([group.source_bag_id for group in groups])
            # إعادة الفحص تحت القفل: طن اتسلّم بجزات مش بيخرج شكاير، ومجموعة اتسلّمت مش بتتسلّم تاني.
            if DeliveryLine.objects.filter(bag_id__in=[group.source_bag_id for group in groups]).exists():
                messages.error(request, _t("الشكاير دي من أطنان اتسلّمت بجزات قبل كده."))
                return redirect(page)
            if DeliveryLine.objects.filter(sack_group__in=groups).exists():
                messages.error(request, _t("شكاير متسلّمة قبل كده."))
                return redirect(page)
            delivery = Delivery.objects.create(
                destination=DELIVERY_DESTINATIONS[0][0],
                broom_kg=DELIVERY_BROOM_KG,
                note="",
                created_by=request.user,
                report=report,
            )
            for group in groups:
                DeliveryLine.objects.create(delivery=delivery, sack_group=group)
        messages.success(
            request,
            f"التسليم اتسجل: {len(groups)} طن شكاير"
            + (f" على الوردية {report.code}." if report is not None else "."),
        )
        return redirect(page)

    saved = _delivery_saved_sacks(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_sacks.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "list_kind": "sack",
        "shift_rows": _delivery_list_rows("sack", report),
        "all_rows": _delivery_list_rows("sack", None),
        # الشيت بيبدأ بقليل من الصفوف ويزيد لوحده مع كل طن بيتكتب — مفيش عدد ثابت.
        "blank_rows": list(range(len(saved), len(saved) + DELIVERY_START_ROWS)),
        "empty": not Bag.objects.exists(),
        "ton_json": json.dumps(_delivery_ton_rows(bags), ensure_ascii=False),
    })

# ---------------------------------------------------------------------------
# تعديل التسليم: تغيير رقم الطن ورقم الـ C لسطر اتسلّم، أو شيل السطر نفسه.
# نفس نافذة التعديل بتاعة الوردية — مفيش نافذة جديدة.
# ---------------------------------------------------------------------------


def _delivery_edit_note(can_edit, reason):
    """سطر واحد فوق الشيت بيقول التعديل مفتوح ولا مقفول."""
    return "" if can_edit else (reason or _t("التعديل مقفول."))


def _bag_for_edit(number_text, current_code):
    """طن في شيت التعديل: رقم الطن بس هو اللي بيتكتب، والباقي بيتبعه.

    رقم الـ C بتاع الصف بيفضل الأول؛ لو الرقم مش تحته وبس في دورة واحدة،
    بناخده منها ورقم الـ C بيتغيّر معاه.
    """
    number_text = (number_text or "").strip()
    if not number_text:
        return None, "رقم الطن فاضي"
    if not number_text.isdigit():
        return None, "رقم الطن أرقام بس"
    matches = list(
        Bag.objects.filter(number=int(number_text)).select_related("report", "group", "cycle")[:2]
    )
    if not matches:
        return None, f"الطن {number_text} مش موجود"
    code = str(current_code or "").strip()
    if code.isdigit():
        for bag in matches:
            if bag.cycle_id and str(bag.cycle.number) == code:
                return bag, ""
    if len(matches) > 1:
        return None, f"الطن {number_text} موجود تحت أكتر من رقم C"
    return matches[0], ""


def _delivery_bags_edit_plan(post, lines):
    """(اللي بيتشال، اللي بيتغيّر، مشاكل، مش متاح) — قراءة شيت تعديل البجزات."""
    deleted, moves, problems, unavailable, seen = [], [], [], [], set()
    for line in lines:
        if post.get(f"line{line.pk}_del"):
            deleted.append(line)
            continue
        # صف مش خارج مع الفورم خالص = مش متعدّل، مش صف غلط.
        if f"line{line.pk}_bag" not in post:
            continue
        bag, problem = _bag_for_edit(
            post.get(f"line{line.pk}_bag"),
            line.bag.cycle.number if line.bag.cycle_id else "",
        )
        if problem:
            problems.append(f"الطن {line.bag.number}: {problem}")
            continue
        if bag.pk == line.bag_id:
            continue
        if bag.pk in seen:
            problems.append(f"الطن {bag.number}: مكتوب في أكتر من سطر")
            continue
        if SackGroup.objects.filter(source_bag=bag).exists():
            unavailable.append(f"{bag.number} (متعبّى شكاير — مينفعش يتسلّم بجزات)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exclude(pk=line.pk).exists():
            unavailable.append(f"{bag.number} (اتسلّم بجزات قبل كده)")
            continue
        seen.add(bag.pk)
        moves.append((line, bag))
    return deleted, moves, problems, unavailable


def _delivery_sacks_edit_plan(post, lines):
    """(اللي بيتشال، اللي بيتغيّر، مشاكل، مش متاح) — قراءة شيت تعديل الشكاير."""
    deleted, moves, problems, unavailable, seen = [], [], [], [], set()
    for line in lines:
        if post.get(f"line{line.pk}_del"):
            deleted.append(line)
            continue
        if f"line{line.pk}_bag" not in post:
            continue
        current = line.sack_group.source_bag
        bag, problem = _bag_for_edit(
            post.get(f"line{line.pk}_bag"),
            current.cycle.number if current.cycle_id else "",
        )
        if problem:
            problems.append(f"الطن {current.number}: {problem}")
            continue
        if bag.pk == current.pk:
            continue
        if bag.pk in seen:
            problems.append(f"الطن {bag.number}: مكتوب في أكتر من سطر")
            continue
        group = SackGroup.objects.filter(source_bag=bag).first()
        if group is None:
            unavailable.append(f"{bag.number} (الطن مش متعبّى شكاير)")
            continue
        if DeliveryLine.objects.filter(bag=bag).exists():
            unavailable.append(f"{bag.number} (الطن اتسلّم بجزات قبل كده)")
            continue
        if DeliveryLine.objects.filter(sack_group=group).exclude(pk=line.pk).exists():
            unavailable.append(f"{bag.number} (الشكاير دي اتسلّمت قبل كده)")
            continue
        seen.add(bag.pk)
        moves.append((line, group))
    return deleted, moves, problems, unavailable


def _delivery_edit_save(deleted, moves, field):
    """تنفيذ التعديل تحت قفل الأطنان. (عدد اللي اتغيّر، عدد اللي اتشال)."""
    bags = set()
    for line in deleted:
        if line.bag_id:
            bags.add(line.bag_id)
        elif line.sack_group_id:
            bags.add(line.sack_group.source_bag_id)
    for _line, target in moves:
        bags.add(target.pk if field == "bag" else target.source_bag_id)
    with transaction.atomic():
        _lock_delivery_tons(sorted(bags))
        deliveries = set()
        for line, target in moves:
            deliveries.add(line.delivery_id)
            setattr(line, field, target)
            line.save(update_fields=[field])
        for line in deleted:
            deliveries.add(line.delivery_id)
            line.delete()
        # تسليم بقى من غير سطور مش بيفضل معلّق في السجل.
        if deliveries:
            Delivery.objects.filter(pk__in=deliveries, lines__isnull=True).delete()
    return len(moves), len(deleted)


def _delivery_edit_result(request, changed, removed):
    """رسالة واحدة تقول اللي حصل بالظبط."""
    parts = []
    if changed:
        parts.append(f"اتعدّل {changed}")
    if removed:
        parts.append(f"اتشال {removed}")
    messages.success(request, _t("التسليم اتظبط") + ": " + " · ".join(parts) + ".")


@login_required(login_url="dcp:login")
def delivery_bags_edit(request):
    """تعديل تسليم البجزات: رقم الطن ورقم الـ C لسطر اتسلّم، أو شيله."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_bags_edit"
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason or _t("التعديل مقفول."))
            return redirect(page)
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        lines = _delivery_saved_lines(report)
        deleted, moves, problems, unavailable = _delivery_bags_edit_plan(request.POST, lines)
        if problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], problems, unavailable))
            return redirect(page)
        if not deleted and not moves:
            messages.error(request, _t("مفيش تعديل."))
            return redirect(page)

        blocked = _shift_guard(request, [target for _line, target in moves])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        changed, removed = _delivery_edit_save(deleted, moves, "bag")
        _delivery_edit_result(request, changed, removed)
        return redirect(page)

    saved = _delivery_saved_lines(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_bags_edit.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "edit_note": _delivery_edit_note(can_edit, cannot_reason),
        "empty": not Bag.objects.exists(),
        "ton_json": json.dumps(_delivery_ton_rows(bags), ensure_ascii=False),
    })


@login_required(login_url="dcp:login")
def delivery_sacks_edit(request):
    """تعديل تسليم الشكاير: رقم الطن ورقم الـ C لسطر اتسلّم، أو شيله."""
    current = rotation.shift_at(timezone.now())
    report = _delivery_report()
    page = "dcp:delivery_sacks_edit"
    can_edit, cannot_reason, window = _delivery_window_note(request, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason or _t("التعديل مقفول."))
            return redirect(page)
        blocked = _shift_guard(request)
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        lines = _delivery_saved_sacks(report)
        deleted, moves, problems, unavailable = _delivery_sacks_edit_plan(request.POST, lines)
        if problems or unavailable:
            messages.error(request, _delivery_post_problems_text([], problems, unavailable))
            return redirect(page)
        if not deleted and not moves:
            messages.error(request, _t("مفيش تعديل."))
            return redirect(page)

        blocked = _shift_guard(request, [target.source_bag for _line, target in moves])
        if blocked:
            messages.error(request, blocked)
            return redirect(page)

        changed, removed = _delivery_edit_save(deleted, moves, "sack_group")
        _delivery_edit_result(request, changed, removed)
        return redirect(page)

    saved = _delivery_saved_sacks(report)
    bags = list(
        Bag.objects.select_related(
            "group", "report", "cycle", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/delivery_sacks_edit.html", {
        "report": report,
        "shift": current,
        "saved": saved,
        "saved_when": {line.pk: _delivery_time(line.delivery) for line in saved},
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "edit_note": _delivery_edit_note(can_edit, cannot_reason),
        "empty": not Bag.objects.exists(),
        "ton_json": json.dumps(_delivery_ton_rows(bags), ensure_ascii=False),
    })


# صفوف البداية في شيت تعبئة الشكاير — الشيت بيزيد لوحده مع كل طن بيتكتب.
PACKING_START_ROWS = 3


SACK_KG = Decimal("25")


def sacks_per_bag(bag):
    """الشكارة ٢٥ كجم — عدد الشكاير بيتقرا من وزن البجزة نفسها."""
    weight = bag.weight_kg or Decimal("0")
    return int((Decimal(weight) / SACK_KG).to_integral_value(rounding="ROUND_HALF_UP"))


def sacks_tons_value(count, weight_per_sack_kg=None):
    """طن الشكاير كرقم — للجمع والحساب، مش للعرض."""
    weight = Decimal(str(weight_per_sack_kg or SACK_KG))
    return Decimal(count or 0) * weight / Decimal("1000")


def sacks_tons(count, weight_per_sack_kg=None):
    """طن شكاير: عدد الشكاير × وزن الشيكارة ÷ ١٠٠٠.

    التخزين فضل عدد شكاير زي ما هو — ده عرض بالطن بس.
    """
    return trim_decimal(sacks_tons_value(count, weight_per_sack_kg))


def _delivery_when(delivery):
    """وقت التسليم بالتوقيت المحلي: التاريخ، والوردية لو مسجلة."""
    moment = delivery.delivered_at
    if timezone.is_aware(moment):
        moment = timezone.localtime(moment)
    text = f"{moment:%d/%m/%Y}"
    if delivery.report_id:
        text += f" · وردية {delivery.report.code}"
    return text


def _colour_reason(bag):
    """سبب اللون: بيتقرا من تصنيف البجزة — الأحمر من R-C والأبيض من W-C.

    المصدر بجزة نفسها، ولو فاضية بياخد من العينة الممثلة، عشان الصف يورّي
    السبب اللي التصنيف شايله من غير ما حد يكتبه.
    """
    if bag is None:
        return ""
    group = bag.group if bag.group_id else None
    side = (bag.classification or "").strip().upper()
    if side not in ("R", "W"):
        side = (bag.classification_override or "").strip().upper()
    if side not in ("R", "W"):
        side = (bag.color_mark or "").strip().upper()
    if side not in ("R", "W") and group is not None:
        side = (group.classification or "").strip().upper()
    if side == "R":
        sources = (
            (bag.rc_reason, bag.rc_codes),
            (getattr(group, "rc_reason", None), getattr(group, "rc_codes", "")),
        )
    elif side == "W":
        sources = (
            (bag.wc_reason, bag.wc_codes),
            (getattr(group, "wc_reason", None), getattr(group, "wc_codes", "")),
        )
    else:
        return ""
    for reason, codes in sources:
        if reason is not None:
            text = (reason.label or reason.code or "").strip()
            if text:
                return text
        codes = (codes or "").strip()
        if codes:
            return codes
    cause = bag.physical_cause if bag.physical_cause_id else None
    if cause is not None:
        return (cause.label or cause.code or "").strip()
    return ""


def _ton_rows(bags):
    """كل طن (بجزة) ببياناته: كود العينة، تاريخ الإنتاج، التصنيف، سبب اللون، وحالته."""
    delivered = {}
    for line in (
        DeliveryLine.objects.filter(bag__in=bags)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
    ):
        delivered.setdefault(line.bag_id, line.delivery)
    # الطن اللي خرج شكاير متسلّمة بيسجل تسليم على مجموعة الشكاير مش على البجزة،
    # فحالة الطن لازم تقراه كمان عشان متفضلش «متاح» بعد ما الطن يخرج.
    sack_delivered = {}
    for line in (
        DeliveryLine.objects.filter(sack_group__source_bag__in=bags)
        .select_related("delivery__report", "sack_group")
        .order_by("-delivery__delivered_at")
    ):
        sack_delivered.setdefault(line.sack_group.source_bag_id, line.delivery)
    packed = set(
        SackGroup.objects.filter(source_bag__in=bags).values_list("source_bag_id", flat=True)
    )
    rows = {}
    for bag in bags:
        key = f"{bag.cycle.number}-{bag.number}" if bag.cycle_id else str(bag.number)
        if key in rows:
            continue
        delivery = delivered.get(bag.pk)
        sacks_delivery = None if delivery is not None else sack_delivered.get(bag.pk)
        detail = ""
        if delivery is not None:
            detail = _delivery_when(delivery)
        elif sacks_delivery is not None:
            detail = _delivery_when(sacks_delivery) + " · شكاير"
        rows[key] = {
            # رقم الـ C رقم بس — الحرف C مش جزء من الرقم.
            "code": str(bag.cycle.number) if bag.cycle_id else "",
            "date": bag.report.date.strftime("%d/%m/%y") if bag.report_id else "",
            "cls": bag.classification or "",
            "reason": _colour_reason(bag),
            "status": "متاح" if not detail else "تم التسليم",
            "status_detail": detail,
            "delivered": bool(detail),
            "packed": bag.pk in packed,
        }
        rows.setdefault(f"num-{bag.number}", {"cycles": []})
        rows[f"num-{bag.number}"]["cycles"].append(bag.cycle.number if bag.cycle_id else 0)
    return rows


@login_required(login_url="dcp:login")
def sacks_entry(request):
    """تعبئة الشكاير: رقم رقم تحت بعضه في جدول زي الإكسل.

    كل صف طن (بجزة) بيتعبّى: بيكتب رقم السي ورقم البجزة، والصف بيوري تاريخ
    الإنتاج والتصنيف وسبب اللون وحالة الطن. الطن اللي اتسلّم للمخزن مش بيتعبّى.
    """
    current = rotation.shift_at(timezone.now())
    chosen = request.GET.get("report") or request.POST.get("report") or ""
    report = None
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    can_edit, cannot_reason = rotation.can_edit(request.user, report)
    window = rotation.window_text(request.user, report)

    if request.method == "POST":
        if not can_edit:
            messages.error(request, cannot_reason)
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        indexes = sorted({
            int(key.split("_")[0][3:])
            for key in request.POST
            if key.startswith("row") and key.split("_")[0][3:].isdigit()
        })
        default_code = (request.POST.get("default_code") or "").strip()
        batch_names = _batch_codes()
        problems, unavailable, to_create, to_update = [], [], [], []
        for index in indexes:
            number_text = (request.POST.get(f"row{index}_bag") or "").strip()
            code = (request.POST.get(f"row{index}_code") or "").strip() or default_code
            batch = (request.POST.get(f"row{index}_batch") or "").strip()
            if not number_text and not code and not batch:
                continue
            if not number_text.isdigit():
                problems.append(f"الصف {index + 1}: رقم البجزة أرقام بس")
                continue
            # الرقم لوحده مش كفاية: بيتقري مع رقم الـ C، لأن نفس الرقم بيتكرر في دورة تانية.
            same_number = Bag.objects.filter(number=int(number_text))
            if code.isdigit():
                bag = (
                    same_number.filter(cycle__number=int(code))
                    .select_related("report", "group")
                    .first()
                )
                if bag is None:
                    problems.append(
                        f"الصف {index + 1}: الطن {number_text} مش موجود تحت رقم C {code}"
                    )
                    continue
            else:
                matches = list(same_number.select_related("report", "group")[:2])
                if not matches:
                    problems.append(f"الصف {index + 1}: الطن {number_text} مش موجود في الدورة")
                    continue
                if len(matches) > 1:
                    problems.append(f"الصف {index + 1}: اكتب رقم C — الرقم {number_text} موجود في أكتر من دورة")
                    continue
                bag = matches[0]
            existing = SackGroup.objects.filter(source_bag=bag).first()
            if existing is not None and DeliveryLine.objects.filter(sack_group=existing).exists():
                unavailable.append(f"{number_text} (متسلّم — يتفتح بعد الارتجاع أو تعديل التسليم)")
                continue
            if DeliveryLine.objects.filter(bag=bag).exists():
                unavailable.append(f"{number_text} (متسلّم بجزات — يتفتح بعد الارتجاع أو تعديل التسليم)")
                continue
            if batch:
                if batch not in batch_names:
                    problems.append(f"الصف {index + 1}: الباتش {batch} مش في لستة باتشات الشكائر")
                    continue
            elif batch_names:
                problems.append(f"الصف {index + 1}: الباتش ناقص")
                continue
            if existing is not None:
                to_update.append((existing, batch))
            else:
                to_create.append((bag, batch))

        if unavailable or problems:
            text = "مفيش حاجة اتحفظت"
            if unavailable:
                text += " — أطنان مش متاحة: " + " · ".join(unavailable[:12])
            if problems:
                text += " — " + " · ".join(problems[:6])
            messages.error(request, text)
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")
        if not to_create and not to_update:
            messages.error(request, "مفيش صفوف فيها رقم بجزة.")
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        blocked = _shift_guard(
            request,
            [bag for bag, _batch in to_create] + [g.source_bag for g, _batch in to_update],
        )
        if blocked:
            messages.error(request, blocked)
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        if to_update:
            _lock_delivery_tons([group.source_bag_id for group, _batch in to_update])
            changed = 0
            with transaction.atomic():
                for group, batch in to_update:
                    if DeliveryLine.objects.filter(sack_group=group).exists():
                        continue
                    if group.packing_batch != batch:
                        group.packing_batch = batch
                        group.save(update_fields=["packing_batch"])
                        changed += 1
            if changed:
                messages.success(request, f"اتعدّل: {changed} طن متعبّى على الوردية {report.code}.")
            elif not to_create:
                messages.info(request, "مفيش تغيير في التعبئة.")

        if not to_create:
            return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

        with transaction.atomic():
            ids = [bag.pk for bag, _batch in to_create]
            _lock_delivery_tons(ids)
            if (DeliveryLine.objects.filter(bag_id__in=ids).exists()
                    or SackGroup.objects.filter(source_bag_id__in=ids).exists()):
                messages.error(request, _t("مفيش حاجة اتحفظت. حالة طن اتغيّرت، راجع الشيت وحاول تاني."))
                return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")
            for bag, batch in to_create:
                SackGroup.objects.create(
                    source_bag=bag,
                    sacks_count=sacks_per_bag(bag),
                    packing_batch=batch,
                    classification=bag.classification,
                    created_by=request.user,
                    report=report,
                )
        messages.success(request, f"اتحفظ: {len(to_create)} طن اتعبّى على الوردية {report.code}.")
        return redirect(f"{reverse('dcp:sacks')}?report={report.pk}")

    saved = list(
        SackGroup.objects.filter(report=report)
        .select_related(
            "source_bag__group", "source_bag__report",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
            "source_bag__group__rc_reason", "source_bag__group__wc_reason",
        )
        .order_by("opened_at", "pk")
    )
    # الشكاير المتسلّمة بتتكتب في عمود الحالة على الصف المحفوظ، مش «متعبّى» بس.
    sack_deliveries = {}
    for line in (
        DeliveryLine.objects.filter(sack_group__in=saved)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
    ):
        delivery = line.delivery
        sack_deliveries[line.sack_group_id] = _delivery_when(delivery) + " · شكاير"
    bags = list(
        Bag.objects.select_related(
            "group", "report", "rc_reason", "wc_reason", "physical_cause",
            "group__rc_reason", "group__wc_reason",
        ).order_by("-cycle__number", "-report__date", "number")
    )
    return render(request, "dcp/sacks.html", {
        "report": report,
        "shift": current,
        "can_edit": can_edit,
        "edit_reason": cannot_reason,
        "window": window,
        "saved": saved,
        "batches": _batch_codes(),
        "batches_local": _batch_codes("local"),
        "batches_export": _batch_codes("export"),
        "sack_deliveries": sack_deliveries,
        "blank_rows": list(range(len(saved), len(saved) + PACKING_START_ROWS)),
        "empty": not Bag.objects.exists(),
        "ton_json": json.dumps(_ton_rows(bags), ensure_ascii=False),
    })


def _packing_report(request):
    """وردية تعبئة الشكاير: نفس وردية المصنع، أو اللي في اللينك."""
    current = rotation.shift_at(timezone.now())
    chosen = request.GET.get("report") or ""
    report = None
    if chosen:
        report = DcpReport.objects.filter(pk=chosen).first() if str(chosen).isdigit() else None
    if report is None:
        report, _created = DcpReport.objects.get_or_create(
            date=current["date"],
            shift_no=current["slot"],
            shift_group=current["group"],
            defaults={"cycle_day": current.get("cycle_day"), "created_by": request.user},
        )
    return report, current


def _shift_tons(report):
    """أطنان الوردية: مجموع أوزان بجزاتها ÷ ١٠٠٠."""
    kg = Bag.objects.filter(report=report).aggregate(total=Sum("weight_kg"))["total"] or 0
    return trim_decimal(Decimal(kg) / Decimal("1000"))


def _packing_rows(report):
    """سطور تعبئة الشكاير للوردية: الطن وكوده وتصنيفه وسببه وحالته."""
    rows = []
    for group in (
        SackGroup.objects.filter(report=report)
        .select_related(
            "source_bag__group", "source_bag__report", "created_by",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
            "source_bag__group__rc_reason", "source_bag__group__wc_reason",
        )
        .order_by("opened_at", "pk")
    ):
        bag = group.source_bag
        rows.append({
            "group": group,
            "bag": bag,
            "code": bag.group.code if bag.group_id else "",
            "date": bag.report.date if bag.report_id else None,
            "batch": group.packing_batch,
            "classification": group.classification,
            "reason": _colour_reason(bag),
            "sacks": group.sacks_count,
            "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
            "tons_value": sacks_tons_value(group.sacks_count, group.weight_per_sack_kg),
        })
    return rows


@login_required(login_url="dcp:login")
def packing_spec(request):
    """مواصفة تعبئة الشكاير: كل الأدوار بتقراها، والمدير بس بيغيّر فيها."""
    can_edit = getattr(request.user, "role", "") == "manager"
    spec = PackingSpec.current()
    if request.method == "POST":
        if not can_edit:
            return render(request, "dcp/forbidden.html", status=403)
        spec.batch_rule = (request.POST.get("batch_rule") or "").strip()
        spec.extra_rules = (request.POST.get("extra_rules") or "").strip()
        spec.updated_by = request.user
        spec.save()
        messages.success(request, "مواصفة تعبئة الشكاير اتحفظت.")
        return redirect("dcp:packing_spec")
    return render(request, "dcp/packing_spec.html", {
        "spec": spec,
        "can_edit_spec": can_edit,
    })


@login_required(login_url="dcp:login")
def packing_classify(request):
    """تصنيف أطنان تعبئة الشكاير: نفس الشيت، قراية بس، ومجمّع بالتصنيف."""
    report, current = _packing_report(request)
    if request.method == "POST":
        return _save_sacks_rows(request, back="dcp:packing_classify")
    rows = _packing_rows(report)
    can_edit, edit_note = rotation.can_edit(request.user, report)
    for row in rows:
        # الطن المتسلّم بيتقفل في بيانات الوردية كمان — بيتفتح بالارتجاع أو تعديل التسليم.
        row["status"] = _sacks_status(row["group"])
        row["delivered"] = DeliveryLine.objects.filter(sack_group=row["group"]).exists()
        row["can_edit"] = can_edit and not row["delivered"]
    counts = OrderedDict()
    for row in rows:
        key = row["classification"] or "—"
        bucket = counts.setdefault(
            key, {"label": CLASS_LABELS.get(key, key), "bags": 0, "tons": Decimal("0"), "sacks": 0}
        )
        bucket["bags"] += 1
        bucket["tons"] += row["tons_value"]
        bucket["sacks"] += row["sacks"]
    for bucket in counts.values():
        bucket["tons"] = trim_decimal(bucket["tons"])
    return render(request, "dcp/packing_classify.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "counts": counts,
        "total_tons": _shift_tons(report),
        "total_sacks": sum(row["sacks"] for row in rows),
        "total_sack_tons": trim_decimal(sum((row["tons_value"] for row in rows), Decimal("0"))),
        "can_edit": can_edit,
        "edit_note": edit_note,
        "batches": _batch_codes(),
        "batches_local": _batch_codes("local"),
        "batches_export": _batch_codes("export"),
    })


def _batch_kinds_map():
    """نوع كل كود باتش: المحلي من اللستة، والتصدير من الإخطارات."""
    kinds = {batch.code: batch.kind for batch in PackingBatch.objects.all()}
    for code in _export_batch_codes():
        kinds.setdefault(code, PackingBatch.BATCH_KIND_EXPORT)
    return kinds


@login_required(login_url="dcp:login")
def packing_shift(request):
    """بيانات وردية تعبئة الشكاير: السطور المحفوظة بوقتها ومين سجّلها، والإجماليات."""
    report, current = _packing_report(request)
    rows = _packing_rows(report)
    return render(request, "dcp/packing_shift.html", {
        "report": report,
        "shift": current,
        "rows": rows,
        "batch_kinds": json.dumps(_batch_kinds_map(), ensure_ascii=False),
        "total_tons": _shift_tons(report),
        "total_sacks": sum(row["sacks"] for row in rows),
        "total_sack_tons": trim_decimal(sum((row["tons_value"] for row in rows), Decimal("0"))),
    })


SACKS_DATA_EDIT_DAYS = 3

SACKS_COLUMNS = [
    "البجزة", "الباتش", "رقم C", "تاريخ الإنتاج", "التصنيف", "سبب اللون", "حالة الطن",
    "الوردية", "اليوم", "الوقت",
]


def _sacks_status(group):
    """حالة الطن في «بيانات الشكاير»: متعبّى، أو تم التسليم بوقته."""
    line = (
        DeliveryLine.objects.filter(sack_group=group)
        .select_related("delivery__report")
        .order_by("-delivery__delivered_at")
        .first()
    )
    if line is None or line.delivery is None:
        return "متعبّى"
    return "تم التسليم " + _delivery_when(line.delivery)


CLASSIFY_COLUMNS = [
    "رقم الطن", "رقم C", "الباتش", "تاريخ الإنتاج", "التصنيف", "سبب اللون", "حالة الطن",
]


def _classify_rows_for_export():
    """أطنان الوردية بنفس أعمدة «بيانات الوردية» — للإكسل والـ PDF."""
    rows = []
    groups = (
        SackGroup.objects.select_related(
            "source_bag__group", "source_bag__report", "source_bag__cycle",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
        )
        .order_by("-opened_at", "-pk")
    )
    for group in groups:
        bag = group.source_bag
        report = bag.report
        rows.append([
            bag.number,
            f"{bag.c_number or (bag.cycle.number if bag.cycle_id else '')}C",
            group.packing_batch,
            report.date.strftime("%d/%m/%y") if report else "—",
            CLASS_LABELS.get(group.classification, group.classification or "—"),
            _colour_reason(bag) or "—",
            "متعبّى",
        ])
    return rows


def _sacks_rows_for_export():
    """كل الشكاير بنفس أعمدة الشاشة — للإكسل والـ PDF."""
    rows = []
    groups = (
        SackGroup.objects.select_related(
            "source_bag__group", "source_bag__report", "source_bag__cycle",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
        )
        .order_by("-opened_at", "-pk")
    )
    for group in groups:
        bag = group.source_bag
        report = bag.report
        rows.append([
            bag.number,
            group.packing_batch,
            f"{bag.c_number or (bag.cycle.number if bag.cycle_id else '')}C",
            report.date.strftime("%d/%m/%y") if report else "—",
            CLASS_LABELS.get(group.classification, group.classification or "—"),
            _colour_reason(bag) or "—",
            _sacks_status(group),
            report.shift_label if report else "—",
            report.date.strftime("%d/%m/%y") if report else "—",
            timezone.localtime(group.opened_at).strftime("%H:%M"),
        ])
    return rows


@login_required(login_url="dcp:login")
def packing_sacks_xlsx(request):
    """تصدير «بيانات الشكاير» إكسل — نفس أعمدة الشاشة."""
    rows = _sacks_rows_for_export()
    content = exports.records_workbook(
        "بيانات الشكاير", SACKS_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · تصدير {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="sacks-data.xlsx"'
    return response


@login_required(login_url="dcp:login")
def packing_sacks_pdf(request):
    """تصدير «بيانات الشكاير» PDF — نفس أعمدة الشاشة."""
    rows = _sacks_rows_for_export()
    content = pdf.table_pdf(
        "بيانات الشكاير", SACKS_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="sacks-data.pdf"'
    return response


@login_required(login_url="dcp:login")
def packing_shift_xlsx(request):
    """تصدير «بيانات الوردية» إكسل — نفس أعمدة الشاشة."""
    rows = _classify_rows_for_export()
    content = exports.records_workbook(
        "بيانات الوردية", CLASSIFY_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · تصدير {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="shift-data.xlsx"'
    return response


@login_required(login_url="dcp:login")
def packing_shift_pdf(request):
    """تصدير «بيانات الوردية» PDF — نفس أعمدة الشاشة."""
    rows = _classify_rows_for_export()
    content = pdf.table_pdf(
        "بيانات الوردية", CLASSIFY_COLUMNS, rows,
        subtitle=f"{len(rows)} صف · {timezone.localtime().strftime('%d/%m/%Y %H:%M')}",
    )
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="shift-data.pdf"'
    return response


@login_required(login_url="dcp:login")
def packing_sacks_data(request):
    """بيانات الشكاير: كل الشكاير اللي اتعملت، صف لكل طن اتفتح شكاير.

    نفس شكل «كل البجزات»: صف العناوين والعمود الأول مثبتين، والوردية واليوم
    والوقت آخر الأعمدة. التعديل جوه الصف بيمس الطن ده لوحده، وبنفس قواعد
    شاشة تعديل تعبئة الشكاير (نافذة الوردية + الباتش من اللستة + عدد الشكاير
    في حدود وزن الطن).
    """
    if request.method == "POST":
        return _save_sacks_rows(request, rule="sacks_data")

    groups = (
        SackGroup.objects.select_related(
            "source_bag__group", "source_bag__report", "report", "created_by",
            "source_bag__rc_reason", "source_bag__wc_reason", "source_bag__physical_cause",
            "source_bag__group__rc_reason", "source_bag__group__wc_reason",
        )
        .order_by("-opened_at", "-pk")
    )
    page = Paginator(groups, ALL_BAGS_PER_PAGE).get_page(request.GET.get("page"))
    rows = []
    for group in page.object_list:
        bag = group.source_bag
        report = bag.report
        allowed, _why = _sacks_data_permission(request.user, report)
        if allowed and DeliveryLine.objects.filter(sack_group=group).exists():
            allowed = False
        rows.append({
            "group": group,
            "bag": bag,
            "code": bag.group.code if bag.group_id else "",
            "c_number": bag.c_number or (bag.cycle.number if bag.cycle_id else ""),
            "batch": group.packing_batch,
            "date": report.date if report else None,
            "classification": group.classification,
            "reason": _colour_reason(bag),
            "sacks": group.sacks_count,
            "max_sacks": sacks_per_bag(bag),
            "tons": sacks_tons(group.sacks_count, group.weight_per_sack_kg),
            "shift_label": report.shift_label if report else "",
            "day": report.date if report else None,
            "at": group.opened_at,
            "status": _sacks_status(group),
            "can_edit": allowed,
        })
    total_sacks = sum(r["sacks"] for r in rows)
    return render(request, "dcp/packing_sacks_data.html", {
        "rows": rows,
        "page": page,
        "can_edit_any": any(r["can_edit"] for r in rows),
        "total_sacks": total_sacks,
        "total_tons": trim_decimal(sum((Decimal(str(r["tons"])) for r in rows), Decimal("0"))),
        "total_rows": page.paginator.count,
        "window": rotation.window_text(request.user, page.object_list[0].report)
        if page.object_list and page.object_list[0].source_bag.report_id else "",
        "batches": _batch_codes(),
        "batches_local": _batch_codes("local"),
        "batches_export": _batch_codes("export"),
        "edit_note": "التعديل في بيانات الشكاير لرئيس القسم أو المدير بس، ولمدة 3 أيام من تاريخ الإنتاج."
        if can_manage(request.user)
        else "التعديل في بيانات الشكاير لرئيس القسم أو المدير بس.",
        "edit_days": SACKS_DATA_EDIT_DAYS,
    })


def _batch_codes(kind=None):
    """أكواد الباتشات الكاملة اللي الشاشات بتختار منها.

    المحلي من لستة باتشات الشكائر، والتصدير من الإخطارات نفسها.
    """
    if kind == PackingBatch.BATCH_KIND_EXPORT:
        return _export_batch_codes()
    qs = PackingBatch.objects.all()
    if kind:
        qs = qs.filter(kind=kind)
    return [b.code for b in qs.order_by("name", "number")]


def _sacks_data_permission(user, report):
    """تعديل «بيانات الشكاير»: رئيس القسم والمدير بس، و3 أيام من تاريخ الإنتاج.

    اليوم الأول هو يوم الإنتاج نفسه، فالمدة = يوم الإنتاج + اليومين اللي بعده.
    """
    if not can_manage(user):
        return False, "التعديل في بيانات الشكاير لرئيس القسم أو المدير بس"
    if report is None or report.date is None:
        return False, "الطن ملوش تاريخ إنتاج"
    days = (timezone.localdate() - report.date).days
    if days < 0 or days > SACKS_DATA_EDIT_DAYS - 1:
        return False, f"مدة التعديل {SACKS_DATA_EDIT_DAYS} أيام من تاريخ الإنتاج ({report.date:%d/%m/%Y}) خلصت"
    return True, ""


def _save_sacks_rows(request, back="dcp:packing_sacks_data", rule="shift"):
    """حفظ تعديل الصفوف: رقم الطن والباتش، والطن ده لوحده.

    رقم الطن هو مفتاح الصف، فتغييره معناه إن التعبئة تتنقل للطن الجديد؛
    وبيترفض لو الطن الجديد متعبّى قبل كده أو اتسلّم بجزات.
    """
    indexes = sorted({
        int(key.split("_")[0][3:])
        for key in request.POST
        if key.startswith("row") and key.split("_")[0][3:].isdigit()
    })
    batch_names = _batch_codes()
    problems, changes = [], []

    for group_id in indexes:
        group = (
            SackGroup.objects.select_related("source_bag__report", "source_bag__cycle")
            .filter(pk=group_id)
            .first()
        )
        if group is None:
            continue
        current = group.source_bag
        bag_text = (request.POST.get(f"row{group_id}_bag") or "").strip()
        batch = (request.POST.get(f"row{group_id}_batch") or "").strip()
        target = current
        if bag_text and bag_text != str(current.number):
            target, problem = _bag_for_edit(
                bag_text, current.cycle.number if current.cycle_id else ""
            )
            if problem:
                problems.append(f"الطن {current.number}: {problem}")
                continue
            if SackGroup.objects.filter(source_bag=target).exclude(pk=group.pk).exists():
                problems.append(f"الطن {target.number}: متعبّى شكاير قبل كده")
                continue
            if DeliveryLine.objects.filter(bag=target).exists():
                problems.append(f"الطن {target.number}: اتسلّم بجزات قبل كده")
                continue
        if batch != (group.packing_batch or ""):
            if not batch:
                if batch_names:
                    problems.append(f"الطن {target.number}: الباتش ناقص")
                    continue
            elif batch not in batch_names:
                problems.append(f"الطن {target.number}: الباتش {batch} مش في لستة باتشات الشكائر")
                continue
        if target.pk == current.pk and batch == (group.packing_batch or ""):
            continue
        if (
            DeliveryLine.objects.filter(sack_group=group).exists()
            or DeliveryLine.objects.filter(bag=target).exists()
        ):
            problems.append(
                f"الطن {current.number}: متسلّم — يتفتح بعد الارتجاع أو تعديل التسليم"
            )
            continue
        changes.append((group, target, batch))

    if rule == "sacks_data":
        for group, target, _batch in changes:
            for report in {group.source_bag.report_id: group.source_bag.report,
                           target.report_id: target.report}.values():
                ok, why = _sacks_data_permission(request.user, report)
                if not ok:
                    problems.append(f"الطن {target.number}: {why}")

    if problems:
        messages.error(request, "مفيش حاجة اتحفظت — " + " · ".join(problems[:6]))
        return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")

    blocked = _shift_guard(request, [target for _group, target, _batch in changes])
    if blocked:
        messages.error(request, blocked)
        return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")

    if changes:
        with transaction.atomic():
            _lock_delivery_tons([target.pk for _group, target, _batch in changes])
            for group, target, batch in changes:
                fields = []
                if (group.packing_batch or "") != batch:
                    group.packing_batch = batch
                    fields.append("packing_batch")
                if target.pk != group.source_bag_id:
                    group.source_bag = target
                    group.classification = target.classification
                    fields += ["source_bag", "classification"]
                if fields:
                    group.save(update_fields=fields)
        messages.success(request, f"اتحفظ: {len(changes)} صف.")
    else:
        messages.info(request, "مفيش تغييرات.")
    return redirect(f"{reverse(back)}?page={request.POST.get('page', 1)}")


@login_required(login_url="dcp:login")
def lists_view(request):
    """قوايم التحميل: العملاء والدول — رئيس القسم أو المدير."""
    if not can_manage(request.user):
        messages.error(request, "قوايم التحميل لرئيس القسم أو المدير.")
        return redirect("dcp:home")

    if request.method == "POST":
        action = request.POST.get("action") or ""
        if action == "customer":
            name = (request.POST.get("customer_name") or "").strip()
            code = (request.POST.get("customer_code") or "").strip()
            country_id = request.POST.get("customer_country") or ""
            if not name:
                messages.error(request, "ناقص: اسم العميل")
            else:
                Customer.objects.get_or_create(
                    name=name,
                    defaults={"code": code,
                              "country": Country.objects.filter(pk=country_id).first() if country_id else None},
                )
                messages.success(request, f"العميل {name} اتضاف.")
        elif action == "country":
            name = (request.POST.get("country_name") or "").strip()
            if not name:
                messages.error(request, "ناقص: اسم الدولة")
            else:
                Country.objects.get_or_create(name=name)
                messages.success(request, f"الدولة {name} اتضافت.")
        return redirect("dcp:lists")

    return render(request, "dcp/lists.html", {
        "customers": Customer.objects.select_related("country"),
        "countries": Country.objects.all(),
    })


# حالة خانة التصدير في صفحة باتشات الشكائر. الشغل دلوقتي على المحلي بس،
# والتصدير لسه (كل مساره زي ما هو: الباتشات والأرقام بتتخزن وتتقرا عادي):
#   "hidden" = الخانة مش ظاهرة خالص، والصفحة بتبان خانة واحدة (محلي).
#   "soon"   = الخانة ظاهرة بس مقفولة، وعليها علامة «لسه».
#   "open"   = زي الأول، الخانتين شغالين.
# خانة التصدير مبقتش تتكتب: باتشاتها بتتقرا من الإخطارات. المتغير باقي للتوافق بس.
BATCH_EXPORT_BOX = os.environ.get("DCP_BATCH_EXPORT", "open")
if BATCH_EXPORT_BOX not in ("hidden", "soon", "open"):
    BATCH_EXPORT_BOX = "open"


def _export_loaded_tons():
    """أطنان اتحمّلت فعلاً لكل دفعة: البجزة المتجهّزة على الدفعة ولها سطر تحميل."""
    loaded = {}
    for row in Preparation.objects.filter(
        instalment__isnull=False, bag__loading_line__isnull=False
    ).values("instalment_id", "bag__weight_kg"):
        tons = Decimal(row["bag__weight_kg"] or 1000) / Decimal("1000")
        loaded[row["instalment_id"]] = loaded.get(row["instalment_id"], Decimal("0")) + tons
    return loaded


def _export_batch_rows():
    """باتشات التصدير: بتتقرا من الإخطارات، مش بتتكتب.

    الباتش بيتاخد من الدفعة (SalesInstalment.batch_no)، وإخطار ملهوش دفعات
    بياخد باتشه من الإخطار نفسه. الدفعة اللي خلص تحميلها (الباقي صفر) بتخرج.
    """
    loaded = _export_loaded_tons()
    rows = []
    for notification in (
        SalesNotification.objects.filter(kind="export")
        .prefetch_related("instalments")
        .order_by("-number")
    ):
        instalments = list(notification.instalments.all())
        if instalments:
            for line in instalments:
                code = (line.batch_no or "").strip()
                if not code:
                    continue
                remaining = line.quantity - loaded.get(line.pk, Decimal("0"))
                if remaining <= 0:
                    continue
                rows.append({
                    "code": code,
                    "notice": notification.number,
                    "pi": line.pi or "",
                    "remaining": trim_decimal(remaining),
                })
        else:
            code = (notification.batch_no or "").strip()
            if not code:
                continue
            rows.append({
                "code": code,
                "notice": notification.number,
                "pi": notification.pi or "",
                "remaining": trim_decimal(notification.total_quantity or Decimal("0")),
            })
    return rows


def _export_batch_codes():
    """أكواد التصدير اللي شيت التعبئة بيختار منها، من غير تكرار."""
    codes = []
    for row in _export_batch_rows():
        if row["code"] not in codes:
            codes.append(row["code"])
    return codes


def _batch_rows(kind):
    """صف لكل بادئة: كود الرقم الأول وكود الرقم التاني جنب بعض في نفس الصف."""
    grouped = OrderedDict()
    for batch in PackingBatch.objects.filter(kind=kind).order_by("created_at", "pk"):
        grouped.setdefault(batch.name, []).append(batch)
    rows = []
    for name, batches in grouped.items():
        codes = [batch.code for batch in batches]
        rows.append({
            "name": name,
            "first": codes[0] if codes else "",
            "second": codes[1] if len(codes) > 1 else "",
            "extra": codes[2:],
        })
    return rows


def _batch_boxes():
    """الخانات اللي بتتعرض في الصفحة: المحلي بتتكتب، والتصدير بتتقرا من الإخطارات."""
    return [
        {
            "kind": PackingBatch.BATCH_KIND_LOCAL,
            "title": "محلي",
            "rows": _batch_rows(PackingBatch.BATCH_KIND_LOCAL),
            "box": PackingBoxNumbers.load(PackingBatch.BATCH_KIND_LOCAL),
            "closed": False,
            "editable": True,
        },
        {
            "kind": PackingBatch.BATCH_KIND_EXPORT,
            "title": "تصدير",
            "derived_rows": _export_batch_rows(),
            "closed": False,
            "editable": False,
        },
    ]


@login_required(login_url="dcp:login")
def packing_batches(request):
    """باتشات الشكائر: صفحة فيها خانتين — محلي وتصدير — وكل واحدة بتفتح صفحتها."""
    if not can_manage(request.user):
        messages.error(request, "باتشات الشكائر لرئيس القسم أو المدير.")
        return redirect("dcp:home")
    local_rows = _batch_rows(PackingBatch.BATCH_KIND_LOCAL)
    return render(request, "dcp/packing_batches_home.html", {
        "local_stems": len(local_rows),
        "local_codes": len(_batch_codes(PackingBatch.BATCH_KIND_LOCAL)),
        "export_rows": len(_export_batch_rows()),
    })


@login_required(login_url="dcp:login")
def packing_batches_export(request):
    """خانة التصدير: باتشات بتتقرا من إخطارات التصدير — عرض بس، مفيش كتابة."""
    if not can_manage(request.user):
        messages.error(request, "باتشات الشكائر لرئيس القسم أو المدير.")
        return redirect("dcp:home")
    return render(request, "dcp/packing_batches_export.html", {
        "rows": _export_batch_rows(),
    })


@login_required(login_url="dcp:login")
def packing_batches_local(request):
    """خانة المحلي: لستة الباتشات اللي شيت التعبئة بيختار منها — إضافة وتعديل."""

    if not can_manage(request.user):
        messages.error(request, "باتشات الشكائر لرئيس القسم أو المدير.")
        return redirect("dcp:home")

    kinds = dict(PackingBatch.BATCH_KIND_CHOICES)
    if request.method == "POST":
        action = request.POST.get("action") or ""
        name = (request.POST.get("batch_name") or "").strip()
        kind = request.POST.get("kind") or ""
        if kind not in kinds:
            kind = ""
        number = (request.POST.get("batch_number") or "").strip()
        box = PackingBoxNumbers.load(kind) if kind else None
        if (
            kind == PackingBatch.BATCH_KIND_EXPORT
            and action in ("batch", "box_numbers", "stem_edit", "stem_delete")
        ):
            messages.error(
                request, "خانة التصدير بتتقرا من الإخطارات — مفيش إضافة ولا تعديل فيها."
            )
            return redirect("dcp:packing_batches_local")
        posted = [
            (request.POST.get("number_1") or "").strip(),
            (request.POST.get("number_2") or "").strip(),
        ]
        if action == "box_numbers" and box is not None:
            if any(n and not n.isdigit() for n in posted):
                messages.error(request, "أرقام الخانة أرقام بس.")
            else:
                box.number_1, box.number_2 = posted
                box.save(update_fields=["number_1", "number_2", "updated_at"])
                messages.success(request, f"أرقام {kinds.get(kind, '')} اتحفظت: {' '.join(box.numbers()) or '—'}")
        elif action == "batch":
            numbers = [n for n in posted if n]
            if not name or not numbers:
                messages.error(request, "ناقص: بادئة الباتش ورقمه")
            elif not kind:
                messages.error(request, "النوع مش محدد.")
            elif any(not n.isdigit() for n in numbers):
                messages.error(request, "أرقام الخانة أرقام بس.")
            else:
                # أرقام الخانة بتفضل مكانها، فكل اسم بعد كده بياخدها زي ما هي.
                box.number_1, box.number_2 = posted
                box.save(update_fields=["number_1", "number_2", "updated_at"])
                added, skipped = [], []
                for num in numbers:
                    code = f"{name}{num}"
                    if PackingBatch.code_taken(code):
                        skipped.append(code)
                        continue
                    batch = PackingBatch.objects.create(
                        name=name, number=num, kind=kind, created_by=request.user
                    )
                    added.append(batch.code)
                if added:
                    messages.success(
                        request,
                        f"اتضاف في {kinds.get(kind, '')}: {' · '.join(added)}",
                    )
                if skipped:
                    messages.error(request, f"موجود في اللستة أصلاً: {' · '.join(skipped)}")
        elif action == "stem_delete":
            stem = (request.POST.get("stem") or "").strip()
            batches = list(PackingBatch.objects.filter(kind=kind, name=stem)) if stem else []
            if not batches:
                messages.error(request, "الباتش مش موجود.")
            else:
                codes = [batch.code for batch in batches]
                # الباتش مربوط بأطنان متعبّية بالنص — بنرفض الحذف بدل ما نسيب صفوف معلّقة.
                used = list(
                    SackGroup.objects.filter(packing_batch__in=codes)
                    .select_related("source_bag")
                    .values_list("source_bag__number", flat=True)[:8]
                )
                total = SackGroup.objects.filter(packing_batch__in=codes).count()
                if used:
                    numbers = " · ".join(str(n) for n in used)
                    more = f" وغيرهم ({total} طن)" if total > len(used) else ""
                    messages.error(
                        request,
                        f"الباتش {stem} مستخدم في {total} طن: {numbers}{more} — مش هينشال. "
                        "غيّر باتش الأطنان دي الأول من بيانات الوردية أو بيانات الشكاير.",
                    )
                else:
                    for batch in batches:
                        batch.delete()
                    messages.success(request, f"الباتش {stem} اتشال من اللستة ({' · '.join(codes)}).")
        elif action == "stem_edit":
            old_stem = (request.POST.get("stem") or "").strip()
            new_stem = (request.POST.get("new_stem") or "").strip()
            batches = list(PackingBatch.objects.filter(kind=kind, name=old_stem)) if old_stem else []
            if not batches:
                messages.error(request, "الباتش مش موجود.")
            elif not new_stem:
                messages.error(request, "اكتب اسم الباتش.")
            else:
                taken = [
                    batch.code for batch in batches
                    if PackingBatch.code_taken(f"{new_stem}{batch.number}", exclude_pk=batch.pk)
                ]
                if taken:
                    messages.error(request, f"موجود في اللستة أصلاً: {' · '.join(taken)}")
                elif new_stem == old_stem:
                    messages.info(request, "مفيش تغيير.")
                else:
                    codes = []
                    for batch in batches:
                        batch.name = new_stem
                        batch.save(update_fields=["name"])
                        codes.append(batch.code)
                    messages.success(request, f"الباتش {old_stem} بقى {new_stem}: {' · '.join(codes)}")
        return redirect("dcp:packing_batches_local")

    return render(request, "dcp/packing_batches_local.html", {
        "batches_local": PackingBatch.objects.filter(kind=PackingBatch.BATCH_KIND_LOCAL).order_by("name", "number"),
        "batches_export": PackingBatch.objects.filter(kind=PackingBatch.BATCH_KIND_EXPORT).order_by("name", "number"),
        "batches_none": PackingBatch.objects.filter(kind="").order_by("name"),
        "kind_choices": PackingBatch.BATCH_KIND_CHOICES,
        "export_box": BATCH_EXPORT_BOX,
        "grouped": [_batch_boxes()[0]],
    })


@login_required(login_url="dcp:login")
def listing_view(request):
    """البيانات المسجلة — قايمة مسطحة بشكل شيت المستخدم، للعرض بس."""
    filters = listing.filters_from(request)
    data = listing.build(filters)
    return render(request, "dcp/listing.html", {
        "data": data,
        "filters": filters,
        "needs_cycle": bool(filters.get("number")) and not filters.get("cycle"),
        **listing.filter_choices(),
    })


@login_required(login_url="dcp:login")
def listing_xlsx(request):
    filters = listing.filters_from(request)
    data = listing.build(filters)
    content = listing_workbook(data, filters)
    response = HttpResponse(
        content,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="dcp-listing.xlsx"'
    return response


@login_required(login_url="dcp:login")
def listing_print(request):
    filters = listing.filters_from(request)
    data = listing.build(filters)
    return render(request, "dcp/listing_print.html", {"data": data, "filters": filters})


@login_required(login_url="dcp:login")
def sales_orders(request):
    """إخطارات المبيعات: الصفحة جاهزة، والتفاصيل هتتضاف لما يقول."""
    if not can_manage(request.user):
        messages.error(request, "إخطارات المبيعات لرئيس القسم والمدير.")
        return redirect("dcp:home")
    return render(request, "dcp/sales_orders.html", {})


@login_required(login_url="dcp:login")
def test_data(request):
    """زرع ومسح بيانات إنتاج تجريبية — لرئيس القسم أو المدير بس."""
    if not can_manage(request.user):
        messages.error(request, "بيانات الاختبار لرئيس القسم أو المدير.")
        return redirect("dcp:home")

    result = None
    if request.method == "POST":
        action = request.POST.get("action") or ""
        if action == "seed":
            result = testdata.seed(request.user)
            if result.get("seeded"):
                messages.success(
                    request,
                    f"بيانات الاختبار اتزرعت: {result['reports']} وردية، "
                    f"{result['groups']} عينة، {result['bags']} بجزة.",
                )
            else:
                messages.info(request, result.get("message") or "مفيش تغيير.")
        elif action == "clear":
            result = testdata.clear()
            messages.success(
                request,
                f"بيانات الاختبار اتمسحت: {result['bags']} بجزة و{result['groups']} عينة "
                f"و{result['reports']} وردية.",
            )
        return redirect("dcp:test_data")

    return render(request, "dcp/test_data.html", {
        "state": testdata.summary(),
        "marker": testdata.MARKER,
        "test_date": testdata.TEST_DATE,
        "bags_per_shift": testdata.BAGS_PER_SHIFT,
        "group_size": testdata.GROUP_SIZE,
    })


@login_required(login_url="dcp:login")
def analysis(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    context = {
        "filters": filters,
        "data": data,
        "demo": demo,
        "properties": PROPERTIES,
        "shift_choices": SHIFT_CHOICES,
        "silo_choices": SILO_CHOICES,
        "class_choices": [("G", "G"), ("Y", "Y"), ("GY", "G+Y"), ("B", "B"), ("W", "W"), ("R", "R")],
        "cycles": Cycle.objects.order_by("number"),
        "has_data": bool(rows),
    }
    return render(request, "dcp/analysis.html", context)


@login_required(login_url="dcp:login")
def analysis_xlsx(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    payload = analysis_workbook(data, filters, demo=demo)
    response = HttpResponse(
        payload,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    name = f"dcp-analysis-{filters['date_from']}_{filters['date_to']}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


@login_required(login_url="dcp:login")
def analysis_print(request):
    filters = _filters(request)
    demo = request.GET.get("demo") == "1"
    rows = _demo_rows() if demo else _rows_from_db(filters)
    data = build_analysis(rows, filters, demo=demo)
    return render(request, "dcp/analysis_print.html", {
        "filters": filters, "data": data, "demo": demo, "properties": PROPERTIES,
    })


# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------

SALES_DIFF_FIELDS = [
    ("اخطار رقم", "number"),
    ("التاريخ", "date"),
    ("القطاع", "sector"),
    ("الدولة", "country"),
    ("PI", "pi"),
    ("طلب شراء", "purchase_request"),
    ("اسم العميل", "customer_name"),
    ("كود العميل", "customer_code"),
    ("امر بيع", "sales_order"),
    ("كود التعبئة", "packing_code"),
    ("وصف كود التعبئة", "packing_desc"),
    ("الاستيكر", "sticker"),
    ("رابط الاستيكر", "sticker_url"),
    ("البالتات", "pallets"),
    ("سعة الحاوية", "container_cap"),
    ("الشكائر", "sacks"),
    ("الباجزات", "bags"),
    ("ملاحظات", "notes"),
    ("Batch No", "batch_no"),
    ("Pro Date", "pro_date"),
    ("Exp Date", "exp_date"),
]

SALES_FORM_FIELDS = [
    "number", "date", "country", "pi", "purchase_request", "customer_name",
    "customer_code", "sales_order", "packing_code", "packing_desc", "sticker_url",
    "pallets", "container_cap", "sacks", "bags", "notes", "batch_no", "pro_date",
    "exp_date",
]


def _sales_guard(request):
    """إخطارات المبيعات لرئيس القسم والمدير — زي ما كانت."""
    user = request.user
    if can_manage(user) or getattr(user, "can_enter_notices", False) or getattr(user, "is_superuser", False):
        return None
    messages.error(request, "إخطارات المبيعات محتاجة صلاحية «إدخال وتعديل الإخطارات».")
    return redirect("dcp:home")


def _dec_or_none(text):
    text = (text or "").strip().replace("٫", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except (InvalidOperation, TypeError):
        return None


def _sales_items_from_post(request):
    """سطور الأصناف اللي فيها كمية — السطور الفاضية بتتشال."""
    codes = request.POST.getlist("item_code")
    quantities = request.POST.getlist("item_qty")
    notes = request.POST.getlist("item_note")
    rows = []
    for index in range(len(quantities)):
        quantity = _dec_or_none(quantities[index] if index < len(quantities) else "")
        if quantity is None or quantity <= 0:
            continue
        unit = "TO"
        rows.append({
            "code": (codes[index] if index < len(codes) else "").strip(),
            "quantity": quantity,
            "unit": unit,
            "note": (notes[index] if index < len(notes) else "").strip(),
            "position": len(rows),
        })
    return rows


INSTALMENT_FIELDS = [
    ("pi", "inst_pi"), ("batch_no", "inst_batch"), ("quantity", "inst_qty"),
    ("bags", "inst_bags"), ("sacks", "inst_sacks"), ("pallets", "inst_pallets"),
    ("container_cap", "inst_container"), ("pro_date", "inst_pro"),
    ("exp_date", "inst_exp"), ("note", "inst_note"),
]


def _sales_instalments_from_post(request):
    """سطور الدفعات (PI) اللي فيها كمية أو PI — السطور الفاضية بتتشال."""
    columns = {}
    for field, name in INSTALMENT_FIELDS:
        columns[field] = request.POST.getlist(name)
    count = max((len(values) for values in columns.values()), default=0)
    rows = []
    for index in range(count):
        row = {}
        for field, _name in INSTALMENT_FIELDS:
            values = columns[field]
            row[field] = (values[index] if index < len(values) else "").strip()
        quantity = _dec_or_none(row["quantity"])
        if quantity is None or quantity <= 0:
            if not row["pi"] and not row["batch_no"]:
                continue
            quantity = Decimal("0")
        row["quantity"] = quantity
        if row["pallets"] not in dict(SALES_PALLETS):
            row["pallets"] = ""
        row["position"] = len(rows)
        rows.append(row)
    return rows


def _sales_form_values(request, kind, notification=None):
    """قيم الفورم: من البوست لو فيه خطأ، وإلا من الإخطار، وإلا فاضية."""
    source = request.POST if request.method == "POST" else None
    values = {}
    for field in SALES_FORM_FIELDS:
        if source is not None:
            values[field] = (source.get(field) or "").strip()
        elif notification is not None:
            raw = getattr(notification, field, "")
            values[field] = raw.strftime("%Y-%m-%d") if field == "date" and raw else (raw or "")
        else:
            values[field] = ""
    if source is not None:
        # القيمة جاية من <select> نص: "0" معناها «لا يوجد»، مش قيمة صح.
        values["sticker"] = (source.get("sticker") or "").strip().lower() in ("1", "true", "on", "yes")
    elif notification is not None:
        values["sticker"] = bool(notification.sticker)
    else:
        values["sticker"] = False
    if not values.get("date"):
        values["date"] = timezone.localdate().strftime("%Y-%m-%d")

    rows = []
    if source is not None:
        codes = source.getlist("item_code")
        quantities = source.getlist("item_qty")
        units = source.getlist("item_unit")
        notes = source.getlist("item_note")
        for index in range(len(quantities)):
            rows.append({
                "code": codes[index] if index < len(codes) else "",
                "quantity": quantities[index] if index < len(quantities) else "",
                "unit": units[index] if index < len(units) else "TO",
                "note": notes[index] if index < len(notes) else "",
            })
    elif notification is not None:
        for line in notification.items.all():
            rows.append({
                "code": line.code,
                "quantity": trim_decimal(line.quantity),
                "unit": line.unit,
                "note": line.note,
            })
    if not rows:
        rows = [{"code": SALES_ITEM_CODE, "quantity": "", "unit": "TO", "note": ""}]
    while len(rows) < 3:
        rows.append({"code": "", "quantity": "", "unit": "TO", "note": ""})
    values["items"] = rows

    instalments = []
    if source is not None:
        columns = {field: source.getlist(name) for field, name in INSTALMENT_FIELDS}
        count = max((len(v) for v in columns.values()), default=0)
        for index in range(count):
            row = {}
            for field, _name in INSTALMENT_FIELDS:
                v = columns[field]
                row[field] = (v[index] if index < len(v) else "").strip()
            instalments.append(row)
    elif notification is not None:
        for line in notification.instalments.all():
            instalments.append({
                "pi": line.pi, "batch_no": line.batch_no,
                "quantity": trim_decimal(line.quantity) if line.quantity else "",
                "bags": line.bags, "sacks": line.sacks, "pallets": line.pallets,
                "container_cap": line.container_cap, "pro_date": line.pro_date,
                "exp_date": line.exp_date, "note": line.note,
            })
    while len(instalments) < 3:
        instalments.append({field: "" for field, _name in INSTALMENT_FIELDS})
    values["instalments"] = instalments
    return values


def _sales_snapshot(notification):
    """صورة من قيم الإخطار — بتتقارن قبل وبعد عشان نعرف اللي اتغير."""
    snap = {}
    for label, field in SALES_DIFF_FIELDS:
        value = getattr(notification, field)
        if field == "sticker":
            value = "يوجد" if value else "لا يوجد"
        elif field == "pallets":
            value = dict(SALES_PALLETS).get(value, value or "")
        elif field == "date":
            value = value.strftime("%Y-%m-%d") if value else ""
        else:
            value = value or ""
        snap[label] = str(value).strip()
    snap["الدفعات"] = " · ".join(
        f"PI {line.pi or '—'} · {line.batch_no or '—'} · {line.quantity_label} طن"
        for line in notification.instalments.all()
    )
    snap["الكمية"] = notification.quantity_label
    snap["الأصناف"] = " · ".join(
        f"{line.code or '—'} {line.name} {SALES_UNIT_LABELS.get(line.unit, line.unit)} {line.note}".strip()
        for line in notification.items.all()
    )
    return snap


def _sales_apply(request, kind, notification=None):
    """حفظ الإخطار من البوست. بيرجع (الإخطار، قايمة أخطاء)."""
    values = _sales_form_values(request, kind, notification)
    errors = []

    number = _dec_or_none(values["number"])
    if number is None or number < 1 or number != int(number):
        errors.append("اخطار رقم لازم يكون رقم صحيح.")
        number = None
    elif SalesNotification.objects.filter(kind=kind, number=int(number)).exclude(
        pk=notification.pk if notification else None
    ).exists():
        errors.append(f"اخطار رقم {int(number)} متسجل قبل كده في نفس النوع.")

    parsed_date = None
    if values["date"]:
        try:
            parsed_date = date.fromisoformat(values["date"])
        except ValueError:
            parsed_date = None
    if parsed_date is None:
        errors.append("التاريخ مطلوب.")
        parsed_date = timezone.localdate()

    if not values["customer_name"]:
        errors.append("اسم العميل مطلوب.")

    items = _sales_items_from_post(request)
    if not items:
        errors.append("لازم سطر صنف واحد على الأقل بكمية.")

    instalments = _sales_instalments_from_post(request)
    if not instalments:
        errors.append("لازم دفعة واحدة على الأقل: PI وباتش وكمية.")
    elif len(instalments) > 10:
        errors.append("الحد الأقصى 10 دفعات في الإخطار الواحد.")
    else:
        for number_row, row in enumerate(instalments, start=1):
            if kind == "export" and not row["pi"]:
                errors.append(f"الدفعة {number_row}: PI مطلوب.")
            if not row["batch_no"]:
                errors.append(f"الدفعة {number_row}: الباتش مطلوب.")
            if row["quantity"] <= 0:
                errors.append(f"الدفعة {number_row}: الكمية مطلوبة.")
        seen_pi = set()
        for row in instalments:
            key = (row["pi"] or "").strip().lower()
            if not key:
                continue
            if key in seen_pi:
                errors.append(f"PI {row['pi']} متكرر في نفس الإخطار.")
            seen_pi.add(key)

    if values["sticker"] and not values["sticker_url"]:
        errors.append("اخترت «يوجد» استيكر — حط رابط الاستيكر.")

    if errors:
        return None, errors

    target = notification or SalesNotification(kind=kind, created_by=request.user)
    target.kind = kind
    target.number = int(number)
    target.date = parsed_date
    target.sector = values["sector"] if "sector" in values else SALES_SECTOR
    for field in SALES_FORM_FIELDS:
        if field in ("number", "date"):
            continue
        if field == "pallets":
            setattr(target, field, values[field] if values[field] in dict(SALES_PALLETS) else "")
        else:
            setattr(target, field, values[field])
    target.sticker = bool(values["sticker"])
    if not target.sticker:
        target.sticker_url = ""
    if kind == "local":
        target.country = ""
        target.pi = ""
        target.container_cap = ""
    if notification is None:
        target.created_by = request.user
    target.save()

    # الدفعات بتتحدّث في مكانها لو الـ PI زي ما هو، عشان تجهيز البجزات يفضل مربوظ
    # بالدفعة. اللي بيتشال هو اللي الـ PI بتاعه مش موجود في الفورم.
    existing = {}
    if notification is not None:
        for line in notification.instalments.all():
            existing[(line.pi or "").strip().lower()] = line
    keep = set()
    for row in instalments:
        key = (row["pi"] or "").strip().lower()
        line = existing.get(key)
        if line is None:
            SalesInstalment.objects.create(notification=target, **row)
            continue
        for field, value in row.items():
            setattr(line, field, value)
        line.save()
        keep.add(line.pk)
    if notification is not None:
        notification.instalments.exclude(pk__in=keep).delete()

    # راس الإخطار بياخد قيم أول دفعة — أي شاشة قديمة بتقرا من الراس تفضل شغالة.
    first = target.instalments.first()
    if first is not None:
        target.pi = first.pi
        target.batch_no = first.batch_no
        target.pallets = first.pallets
        target.container_cap = first.container_cap
        target.sacks = first.sacks
        target.bags = first.bags
        target.pro_date = first.pro_date
        target.exp_date = first.exp_date
        target.save(update_fields=["pi", "batch_no", "pallets", "container_cap", "sacks",
                                   "bags", "pro_date", "exp_date"])

    target.items.all().delete()
    for row in items:
        SalesNotificationItem.objects.create(
            notification=target,
            code=row["code"],
            name=SALES_ITEM_NAME,
            quantity=row["quantity"],
            unit=row["unit"],
            note=row["note"],
            position=row["position"],
        )
    return target, []


# تعديل الإخطار: نفس مجموعة الأدوار اللي بتعدّل وتمسح مرتجع العملاء.
SALES_EDIT_ROLES = CUSTOMER_RETURN_EDIT_ROLES


def _sales_edit_perm(user):
    """إدخال الإخطارات وتعديلها: صلاحية «إدخال وتعديل الإخطارات» على الحساب نفسه."""
    if not getattr(user, "is_authenticated", False):
        return False
    return bool(getattr(user, "is_superuser", False) or getattr(user, "can_enter_notices", False))


def _notice_has_loading(notification):
    """الإخطار اللي اتحمّل عليه ما يتعدلش: أي بجزة متجهّزة على دفعاته اتحمّلت، أو قائمة تحميل عليه."""
    bags = Preparation.objects.filter(instalment__notification=notification).values_list(
        "bag_id", flat=True
    )
    return bool(bags) and LoadingLine.objects.filter(bag_id__in=list(bags)).exists()


def _prep_tons_on(instalment):
    """أطنان البجزات المتجهّزة على دفعة، وعددها."""
    preps = list(Preparation.objects.filter(instalment=instalment).select_related("bag"))
    tons = sum((Decimal(prep.bag.weight_kg or 1000) / Decimal("1000") for prep in preps), Decimal("0"))
    return tons, preps


def _sales_transfer_needs(notification, posted_rows):
    """التلات حالات اللي محتاجة تحويل: حذف دفعة، تغيير باتشها، أو تقليل كميتها عن المتجهّز.

    بيرجّع قايمة بالدفعات المتأثرة واللي عليها تجهيز. لو مفيش تجهيز، مفيش تحويل —
    الجزء ده بيتشال عادي.
    """
    posted = {(row["pi"] or "").strip().lower(): row for row in posted_rows}
    needs = []
    for line in notification.instalments.all():
        key = (line.pi or "").strip().lower()
        prepared_tons, preps = _prep_tons_on(line)
        if prepared_tons <= 0:
            continue
        row = posted.get(key)
        reason = ""
        if row is None:
            reason = "removed"
        elif (row["batch_no"] or "").strip() != (line.batch_no or "").strip():
            reason = "batch"
        elif row["quantity"] < prepared_tons:
            reason = "quantity"
        if not reason:
            continue
        needs.append({
            "key": key,
            "pi": line.pi,
            "batch": line.batch_no,
            "prepared": trim_decimal(prepared_tons),
            "count": len(preps),
            "prep_ids": [prep.pk for prep in preps],
            "reason": reason,
            "move_tons": trim_decimal(
                prepared_tons if reason != "quantity" else prepared_tons - row["quantity"]
            ),
        })
    return needs


def _sales_move_prepared_ids(prep_ids, target_instalment, tons_to_move):
    """بينقل تجهيزات محددة (بالأقدم) لدفعة تانية في إخطار تاني."""
    moved = Decimal("0")
    count = 0
    preps = Preparation.objects.filter(pk__in=prep_ids).select_related("bag").order_by("prepared_at")
    for prep in preps:
        if moved >= tons_to_move:
            break
        prep.instalment = target_instalment
        prep.notification = target_instalment.notification
        prep.save(update_fields=["instalment", "notification"])
        moved += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        count += 1
    return moved, count


def _sales_move_prepared(instalment, target_instalment, tons_to_move):
    """بينقل البجزات المتجهّزة على دفعة لدفعة تانية في إخطار تاني — الأقدم الأول."""
    moved = Decimal("0")
    count = 0
    for prep in Preparation.objects.filter(instalment=instalment).select_related("bag").order_by("prepared_at"):
        if moved >= tons_to_move:
            break
        prep.instalment = target_instalment
        prep.notification = target_instalment.notification
        prep.save(update_fields=["instalment", "notification"])
        moved += Decimal(prep.bag.weight_kg or 1000) / Decimal("1000")
        count += 1
    return moved, count


@login_required(login_url="dcp:login")
def sales_notice_open(request):
    """«تعديل إخطار»: بيفتح الإخطار برقمه ونوعه على فورم التعديل."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    if not _sales_edit_perm(request.user):
        messages.error(request, "تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_home")
    kind = (request.POST.get("kind") or "").strip()
    number = (request.POST.get("number") or "").strip()
    if kind not in dict(SALES_KINDS) or not number.isdigit():
        messages.error(request, "اختار النوع واكتب رقم الإخطار.")
        return redirect("dcp:sales_home")
    notification = SalesNotification.objects.filter(kind=kind, number=int(number)).first()
    if notification is None:
        messages.error(request, f"مفيش {dict(SALES_KINDS).get(kind)} بالرقم {number}.")
        return redirect("dcp:sales_home")
    if _notice_has_loading(notification):
        messages.error(request, f"الإخطار {notification.number}: تم التحميل عليه، مينفعش يتعدل.")
        return redirect("dcp:sales_home")
    return redirect("dcp:sales_edit", notification.pk)


def _sales_notice(notification, user, kind, changes=None):
    """إشعار لكل المستخدمين: إضافة أو تعديل، وكل تفاصيله."""
    title = f"{notification.kind_label} رقم {notification.number}"
    summary = " · ".join(
        f"{SALES_ITEM_NAME} — {trim_decimal(line.quantity)} {SALES_UNIT_LABELS.get(line.unit, line.unit)}"
        for line in notification.items.all()
    )
    SalesNotice.objects.create(
        kind=kind,
        title=title,
        customer=notification.customer_name,
        item_summary=summary[:160],
        change_summary=(changes or "")[:400],
        actor=user if getattr(user, "is_authenticated", False) else None,
        created_at=timezone.now(),
    )


def _activity_stream(limit=240):
    """سجل النشاط: كل حركة في النظام كجملة واحدة، الأحدث فوق.

    مبنى من السجلات اللي ليها وقت وصاحب — مفيش جدول جديد.
    """
    items = []

    section_labels = {
        "production": "الإنتاج", "packing": "التعبئة", "delivery": "التسليم",
        "sales": "إخطارات المبيعات", "accounts": "المستخدمين", "other": "النظام",
    }

    def add(when, section, actor, verb, object_text, detail="", url=""):
        label = ""
        if actor is not None and getattr(actor, "is_authenticated", False):
            label = actor.get_full_name() or actor.username
        label = label or "النظام"
        items.append({
            "when": when, "section": section, "section_label": section_labels.get(section, "النظام"),
            "actor_label": label, "initial": label.strip()[:1],
            "verb": verb, "object_text": object_text, "detail": detail, "url": url,
        })

    for report in DcpReport.objects.select_related("created_by").order_by("-created_at")[:40]:
        count = report.bags.count()
        if not count:
            continue
        add(report.created_at, "production", report.created_by, "أنتج",
            f"{trim_decimal(report.tons)} طن بجزات",
            f"{report.date:%d/%m/%Y} · {report.shift_label} · {report.code} · {count} بجزة",
            reverse("dcp:reports"))

    for prep in Preparation.objects.select_related(
        "created_by", "bag", "notification", "instalment"
    ).order_by("-prepared_at")[:20]:
        section_label = dict(PREPARATION_SECTIONS).get(prep.section, "")
        where = _prep_where(prep)
        if prep.sacks_count:
            what = f"{sacks_tons(prep.sacks_count)} طن شكاير"
        else:
            what = "طن بجزات"
        detail = f"بجزة {prep.bag.label}"
        if section_label:
            detail = f"{section_label} · {detail}"
        if where:
            detail += f" · {where}"
        target = reverse("dcp:preparation")
        if prep.section:
            target = reverse("dcp:preparation_section", args=[prep.section])
        add(prep.prepared_at, "packing", prep.created_by, "جهّز", what, detail, target)

    for loading in Loading.objects.select_related("created_by", "customer").order_by("-loaded_at")[:20]:
        add(loading.loaded_at, "delivery", loading.created_by, "حمّل",
            f"{loading.bags_count} بجزة",
            f"{loading.customer} · {loading.get_loading_type_display()}",
            reverse("dcp:records_loading"))

    for delivery in Delivery.objects.select_related("created_by", "customer").order_by("-delivered_at")[:30]:
        lines = list(delivery.lines.all())
        bag_lines = [line for line in lines if line.bag_id]
        sack_lines = [line for line in lines if line.sack_group_id]
        bags = len(bag_lines)
        sack_tons = sum(
            (
                Decimal(line.sack_group.sacks_count or 0) * Decimal(line.sack_group.weight_per_sack_kg or SACK_KG)
                for line in sack_lines
            ),
            Decimal("0"),
        ) / Decimal("1000")
        sack_tons_text = trim_decimal(sack_tons)
        if bags and sack_lines:
            what = f"{bags} بجزة و{sack_tons_text} طن شكاير"
        elif bags:
            what = f"{bags} بجزة"
        else:
            what = f"{sack_tons_text} طن شكاير"
        detail = delivery.destination_label
        if delivery.customer:
            detail = f"{detail} · {delivery.customer}"
        # الرابط بيفتح شيت «ما تم تسليمه» بتاع نفس الوردية، ويقف على الطن اللي اتسلّم.
        if sack_lines:
            target = reverse("dcp:delivery_sacks_done")
            anchor = f"focus-sack-{sack_lines[0].pk}"
        elif bag_lines:
            target = reverse("dcp:delivery_bags_done")
            anchor = f"focus-bag-{bag_lines[0].pk}"
        else:
            target, anchor = reverse("dcp:delivery"), ""
        if delivery.report_id:
            target += f"?report={delivery.report_id}"
        add(delivery.delivered_at, "delivery", delivery.created_by, "سلّم", what, detail,
            f"{target}#{anchor}" if anchor else target)

    # المرتجع الجماعي بيظهر حركة واحدة بعدد الأطنان، والفردي بيفضل سطر لوحده.
    return_groups = OrderedDict()
    for record in WarehouseReturn.objects.select_related("created_by", "bag").order_by("-returned_at")[:60]:
        key = record.batch_key or f"one-{record.pk}"
        return_groups.setdefault(key, []).append(record)
    for key, records in list(return_groups.items())[:20]:
        first = records[0]
        target = reverse("dcp:return_done")
        if first.report_id:
            target += f"?report={first.report_id}"
        if first.batch_key:
            total = sum((_return_tons(record) for record in records), Decimal("0"))
            add(first.returned_at, "delivery", first.created_by, "رجّع",
                _t("{tons} طن · {count} سطر").format(tons=_tons_text(total), count=len(records)),
                _t("مرتجع من المخزن") + " · " + _t("مرتجع جماعي"),
                f"{target}&batch={first.batch_key}#focus-batch-{first.batch_key}")
        else:
            add(first.returned_at, "delivery", first.created_by, "رجّع",
                return_what(first),
                f"{_t('مرتجع من المخزن')} · التسليم كان {first.delivery_at:%Y-%m-%d %H:%M}",
                f"{target}#focus-return-{first.pk}")

    for record in CustomerReturn.objects.select_related(
        "created_by", "edited_by", "deleted_by"
    ).order_by("-created_at")[:20]:
        link = reverse("dcp:return_customers") + f"#focus-cr-{record.pk}"
        what = _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons))
        who = _t("مرتجع من العملاء") + f" · {record.customer_name}"
        add(record.created_at, "delivery", record.created_by, "رجّع", what, who, link)
        if record.edited_at is not None:
            add(record.edited_at, "delivery", record.edited_by, "عدّل",
                _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons)),
                who + " · " + _t("تعديل مرتجع عميل"), link)
        if record.deleted_at is not None:
            add(record.deleted_at, "delivery", record.deleted_by, "مسح",
                _t("{tons} طن · كمية بدون أرقام").format(tons=trim_decimal(record.tons)),
                who + " · " + _t("مسح مرتجع عميل"), link)

    for disposal in CustomerReturnDisposal.objects.select_related(
        "created_by", "deleted_by", "customer_return"
    ).order_by("-created_at")[:20]:
        link = reverse("dcp:return_customers") + f"#focus-cr-{disposal.customer_return_id}"
        who = (
            _t("مرتجع من العملاء")
            + f" · {disposal.customer_return.customer_name} · {disposal.get_kind_display()}"
        )
        add(disposal.created_at, "delivery", disposal.created_by, "تصرف",
            _t("{tons} طن").format(tons=trim_decimal(disposal.tons)), who, link)
        if disposal.deleted_at is not None:
            add(disposal.deleted_at, "delivery", disposal.deleted_by, "مسح",
                _t("تصرف {tons} طن").format(tons=trim_decimal(disposal.tons)),
                who + " · " + _t("مسح تصرف"), link)

    for notification in SalesNotification.objects.select_related("created_by").order_by("-created_at")[:30]:
        add(notification.created_at, "sales", notification.created_by, "أضاف",
            f"{notification.kind_label} رقم {notification.number}",
            f"{notification.customer_name} · {notification.quantity_label}",
            reverse("dcp:sales_print", args=[notification.pk]))

    for notice in SalesNotice.objects.select_related("actor").filter(kind="edit").order_by("-created_at")[:30]:
        add(notice.created_at, "sales", notice.actor, "عدّل", notice.title,
            notice.change_summary or notice.customer, "")

    items.sort(key=lambda item: item["when"], reverse=True)
    return items[:limit]


def _chat_mark_read(room, user):
    ChatRead.objects.update_or_create(
        room=room, user=user, defaults={"last_read_at": timezone.now()}
    )


def _chat_unread(room, user):
    """عدد الرسايل اللي المستخدم لسه ما شفهاش في الغرفة."""
    read = ChatRead.objects.filter(room=room, user=user).first()
    since = read.last_read_at if read else user.date_joined
    return room.messages.filter(created_at__gt=since).exclude(author=user).count()


def _chat_rooms(user):
    """الغرف اللي المستخدم شايفها، ومعاها آخر رسالة وعدد غير المقروء."""
    rooms = [ChatRoom.general()]
    if getattr(user, "shift_group", ""):
        rooms.append(ChatRoom.shift(user.shift_group))
    rooms.extend(
        ChatRoom.objects.filter(kind=ChatRoom.KIND_DM, dm_key__contains=str(user.pk))
    )
    rows = []
    for room in rooms:
        last = room.messages.select_related("author").order_by("-created_at").first()
        rows.append({
            "room": room,
            "last": last,
            "unread": _chat_unread(room, user),
            "title": room.title if room.kind != ChatRoom.KIND_DM else (
                room.partner(user).get_full_name() if room.partner(user) else room.title
            ),
            "subtitle": (
                room.partner(user).role_label if room.kind == ChatRoom.KIND_DM and room.partner(user) else ""
            ),
        })
    return rows


@login_required(login_url="dcp:login")
def chat_home(request):
    """الشات: العام، ورديتي، والرسايل الشخصية."""
    rows = _chat_rooms(request.user)
    general = [row for row in rows if row["room"].kind == ChatRoom.KIND_GENERAL]
    shifts = [row for row in rows if row["room"].kind == ChatRoom.KIND_SHIFT]
    dms = [row for row in rows if row["room"].kind == ChatRoom.KIND_DM]
    return render(request, "dcp/chat_home.html", {
        "general": general,
        "shifts": shifts,
        "dms": dms,
    })


@login_required(login_url="dcp:login")
def chat_room(request, pk):
    """محادثة واحدة: الرسايل، وإرسال رسالة جديدة."""
    room = get_object_or_404(ChatRoom, pk=pk)
    if not room.sees(request.user):
        return render(request, "dcp/forbidden.html", status=403)

    if request.method == "POST":
        text = (request.POST.get("text") or "").strip()
        if text:
            ChatMessage.objects.create(room=room, author=request.user, text=text[:2000])
        _chat_mark_read(room, request.user)
        return redirect("dcp:chat_room", pk=room.pk)

    messages = list(room.messages.select_related("author").order_by("-created_at")[:80])
    messages.reverse()
    _chat_mark_read(room, request.user)

    title = room.title
    subtitle = ""
    if room.kind == ChatRoom.KIND_DM:
        other = room.partner(request.user)
        title = other.get_full_name() or other.username if other else room.title
        subtitle = other.role_label if other else ""
    elif room.kind == ChatRoom.KIND_GENERAL:
        subtitle = f"{get_user_model().objects.filter(is_active=True).count()} عضو"
    else:
        subtitle = f"أعضاء وردية {room.shift_group} بس"

    return render(request, "dcp/chat_room.html", {
        "room": room,
        "messages": messages,
        "chat_title": title,
        "chat_subtitle": subtitle,
        "last_id": messages[-1].pk if messages else 0,
    })


@login_required(login_url="dcp:login")
def chat_poll(request, pk):
    """الرسايل الجديدة بعد رقم معين — للتحميل التلقائي كل ١٢ ثانية."""
    room = get_object_or_404(ChatRoom, pk=pk)
    if not room.sees(request.user):
        return JsonResponse({"messages": []}, status=403)
    after = request.GET.get("after") or "0"
    try:
        after = int(after)
    except ValueError:
        after = 0
    fresh = room.messages.select_related("author").filter(pk__gt=after).order_by("created_at")[:50]
    _chat_mark_read(room, request.user)
    return JsonResponse({
        "messages": [
            {
                "id": message.pk,
                "author": message.author_label,
                "initial": message.initial,
                "text": message.text,
                "time": timezone.localtime(message.created_at).strftime("%I:%M %p").lstrip("0"),
                "mine": message.author_id == request.user.pk,
            }
            for message in fresh
        ]
    })


@login_required(login_url="dcp:login")
def chat_new(request):
    """اختيار شخص لبدء محادثة شخصية."""
    others = get_user_model().objects.filter(is_active=True).exclude(pk=request.user.pk).order_by("first_name", "username")
    if request.method == "POST":
        target = get_object_or_404(get_user_model(), pk=request.POST.get("user_id"))
        if target.pk == request.user.pk:
            return redirect("dcp:chat_new")
        room = ChatRoom.dm(request.user, target)
        return redirect("dcp:chat_room", pk=room.pk)
    return render(request, "dcp/chat_new.html", {"others": others})


@login_required(login_url="dcp:login")
def activity_feed(request):
    """سجل النشاط: كل حركة في النظام كجملة واحدة، الأحدث فوق."""
    stream = _activity_stream()
    paginator = Paginator(stream, 30)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "dcp/activity_feed.html", {
        "activities": page_obj.object_list,
        "page_obj": page_obj,
        "total": paginator.count,
    })


@login_required(login_url="dcp:login")
def sales_home(request):
    """إخطارات المبيعات: أربع بلاطات، كل واحدة بتفتح صفحتها."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    return render(request, "dcp/sales_home.html", {
        "export_count": SalesNotification.objects.filter(kind="export").count(),
        "local_count": SalesNotification.objects.filter(kind="local").count(),
        "can_edit_notice": _sales_edit_perm(request.user),
        "kinds": SALES_KINDS,
    })


@login_required(login_url="dcp:login")
def sales_export_list(request):
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    rows = list(SalesNotification.objects.filter(kind="export").prefetch_related("items", "instalments"))
    for row in rows:
        row.edit_locked = _notice_has_loading(row)
    return render(request, "dcp/sales_export_list.html", {
        "rows": rows, "kind": "export", "can_edit_notice": _sales_edit_perm(request.user),
    })


@login_required(login_url="dcp:login")
def sales_local_list(request):
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    rows = list(SalesNotification.objects.filter(kind="local").prefetch_related("items", "instalments"))
    for row in rows:
        row.edit_locked = _notice_has_loading(row)
    return render(request, "dcp/sales_local_list.html", {
        "rows": rows, "kind": "local", "can_edit_notice": _sales_edit_perm(request.user),
    })


@login_required(login_url="dcp:login")
def sales_new(request, kind):
    """تسجيل إخطار جديد — تصدير أو عميل محلى."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    if kind not in dict(SALES_KINDS):
        return redirect("dcp:sales_home")
    if not _sales_edit_perm(request.user):
        messages.error(request, "إدخال الإخطارات محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_home")

    if request.method == "POST":
        target, errors = _sales_apply(request, kind)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            _sales_notice(target, request.user, "add")
            messages.success(request, f"اتسجل {target.kind_label} رقم {target.number}.")
            return redirect("dcp:sales_export" if kind == "export" else "dcp:sales_local")

    return render(request, "dcp/sales_form.html", {
        "kind": kind,
        "form": _sales_form_values(request, kind),
        "units": SALES_UNITS,
        "pallets": SALES_PALLETS,
        "item_name": SALES_ITEM_NAME,
        "item_code": SALES_ITEM_CODE,
        "is_edit": False,
    })


@login_required(login_url="dcp:login")
def sales_view(request, pk):
    """عرض الإخطار للقراءة بس — نفس لغة شاشة الإدخال: نفس الهيدر والكروت وملخص الإخطار."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    notification = get_object_or_404(SalesNotification, pk=pk)
    items = list(notification.items.all())
    instalments = list(notification.instalments.all())
    pallet_labels = dict(SALES_PALLETS)
    unit_labels = dict(SALES_UNITS)
    item_rows = [
        {
            "code": line.code or "—",
            "name": line.name,
            "quantity": trim_decimal(line.quantity) if line.quantity is not None else "—",
            "unit": unit_labels.get(line.unit, line.unit or "—"),
            "note": line.note or "—",
        }
        for line in items
    ]
    inst_rows = [
        {
            "pi": line.pi or "—",
            "batch": line.batch_no or "—",
            "quantity": line.quantity_label,
            "bags": line.bags or "—",
            "sacks": line.sacks or "—",
            "container": line.container_cap or "—",
            "pro": line.pro_date or "—",
            "exp": line.exp_date or "—",
            "pallets": pallet_labels.get(line.pallets, line.pallets or "—"),
        }
        for line in instalments
    ]
    items_total = sum((line.quantity or 0) for line in items)
    inst_total = sum((line.quantity or 0) for line in instalments)
    return render(request, "dcp/sales_view.html", {
        "n": notification,
        "item_rows": item_rows,
        "inst_rows": inst_rows,
        "items_total": trim_decimal(items_total),
        "inst_total": trim_decimal(inst_total),
        "can_edit": _sales_edit_perm(request.user) and not _notice_has_loading(notification),
        "back_url": "dcp:sales_export" if notification.kind == "export" else "dcp:sales_local",
    })


@login_required(login_url="dcp:login")
def sales_edit(request, pk):
    """تعديل إخطار مسجل — أي تغيير بيطلع إشعار لكل المستخدمين."""
    blocked = _sales_guard(request)
    if blocked:
        return blocked
    notification = get_object_or_404(SalesNotification, pk=pk)
    if not _sales_edit_perm(request.user):
        messages.error(request, "تعديل الإخطار محتاج صلاحية «إدخال وتعديل الإخطارات».")
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    if _notice_has_loading(notification):
        messages.error(request, f"الإخطار {notification.number}: تم التحميل عليه، مينفعش يتعدل.")
        return redirect("dcp:sales_export" if notification.kind == "export" else "dcp:sales_local")
    before = _sales_snapshot(notification)

    if request.method == "POST":
        posted_rows = _sales_instalments_from_post(request)
        needs = _sales_transfer_needs(notification, posted_rows)
        targets = []
        if needs:
            for other in SalesNotification.objects.exclude(pk=notification.pk).prefetch_related("instalments"):
                targets.append({
                    "id": other.pk,
                    "label": f"{other.kind_label} {other.number} — {other.customer_name}",
                    "pis": [line.pi for line in other.instalments.all() if line.pi],
                })
        pending = []
        for need in needs:
            move_notice = (request.POST.get("move_notice_%s" % need["key"]) or "").strip()
            move_pi = (request.POST.get("move_pi_%s" % need["key"]) or "").strip()
            if not move_notice.isdigit() or not move_pi:
                pending.append(need)
                continue
            target_notice = SalesNotification.objects.filter(pk=int(move_notice)).first()
            target_line = None
            if target_notice is not None:
                target_line = next(
                    (line for line in target_notice.instalments.all()
                     if (line.pi or "").strip().lower() == move_pi.strip().lower()),
                    None,
                )
            if target_line is None:
                need["bad_target"] = True
                pending.append(need)
                continue
            need["target_line"] = target_line

        if pending:
            messages.error(
                request,
                "في تجهيز على دفعة اتشالت أو اتغيّر باتشها أو قلت كميتها — اختار إخطار ودفعة تحوّلهم عليهم الأول.",
            )
            return render(request, "dcp/sales_form.html", {
                "kind": notification.kind,
                "form": _sales_form_values(request, notification.kind, notification),
                "units": SALES_UNITS,
                "pallets": SALES_PALLETS,
                "item_name": SALES_ITEM_NAME,
                "item_code": SALES_ITEM_CODE,
                "is_edit": True,
                "notification": notification,
                "transfers": needs,
                "transfer_targets": targets,
            })

        target, errors = _sales_apply(request, notification.kind, notification)
        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            # التحويل بعد الحفظ: البجزات المتجهّزة تتنقل للدفعة اللي اختارها
            moved_notes = []
            for need in needs:
                target_line = need.get("target_line")
                if target_line is None:
                    continue
                moved_tons, moved_count = _sales_move_prepared_ids(
                    need["prep_ids"], target_line, Decimal(str(need["move_tons"]))
                )
                if moved_count:
                    moved_notes.append(
                        f"PI {need['pi']}: اتحوّل {trim_decimal(moved_tons)} طن ({moved_count} بجزة) "
                        f"إلى {target_line.notification.kind_label} {target_line.notification.number} · PI {target_line.pi}"
                    )
            after = _sales_snapshot(target)
            changes = []
            for label in before:
                if before.get(label, "") != after.get(label, ""):
                    changes.append(f"{label} من «{before.get(label) or '—'}» إلى «{after.get(label) or '—'}»")
            _sales_notice(target, request.user, "edit", " · ".join(changes + moved_notes))
            messages.success(request, f"اتحفظ تعديل {target.kind_label} رقم {target.number}.")
            for note in moved_notes:
                messages.success(request, note)
            return redirect("dcp:sales_export" if target.kind == "export" else "dcp:sales_local")

    return render(request, "dcp/sales_form.html", {
        "kind": notification.kind,
        "form": _sales_form_values(request, notification.kind, notification),
        "units": SALES_UNITS,
        "pallets": SALES_PALLETS,
        "item_name": SALES_ITEM_NAME,
        "item_code": SALES_ITEM_CODE,
        "is_edit": True,
        "notification": notification,
    })


@login_required(login_url="dcp:login")
def sales_print(request, pk):
    """نسخة الطباعة A4 — نفس الورقة."""
    notification = get_object_or_404(SalesNotification, pk=pk)
    items = list(notification.items.all())
    sheets = list(notification.instalments.all())
    if not sheets:
        sheets = [SalesInstalment(
            notification=notification, pi=notification.pi, batch_no=notification.batch_no,
            bags=notification.bags, sacks=notification.sacks, pallets=notification.pallets,
            container_cap=notification.container_cap, pro_date=notification.pro_date,
            exp_date=notification.exp_date, quantity=notification.total_quantity,
        )]
    for index, sheet in enumerate(sheets, start=1):
        sheet.number_in_notice = index
    return render(request, "dcp/sales_print.html", {
        "n": notification,
        "sheets": sheets,
        "items": items,
        "pad_rows": range(max(0, 3 - len(items))),
        "printed_at": timezone.localtime().strftime("%I:%M %p").lstrip("0"),
    })


@login_required(login_url="dcp:login")
def sales_notices_seen(request):
    """قفل الإشعارات للمستخدم اللي داس «تم»."""
    if request.method != "POST":
        return JsonResponse({"ok": False}, status=405)
    raw = request.POST.get("ids") or ""
    ids = [int(part) for part in re.split(r"[,\s]+", raw) if part.isdigit()]
    notices = SalesNotice.objects.filter(pk__in=ids)
    for notice in notices:
        SalesNoticeSeen.objects.get_or_create(notice=notice, user=request.user)
    return JsonResponse({"ok": True, "closed": len(ids)})
