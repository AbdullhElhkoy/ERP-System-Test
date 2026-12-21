"""شاشات الشركة: إنشاء الشركة الأولى، صفحة الشركة، المصانع تحتها، وتبديل الشركة.

الشركة هي جذر النظام: قبل ما توجد شركة مفيش أي شاشة تانية بتشتغل (CompanyGateMiddleware)،
وبعد كده كل مصنع وكل شغلة في النظام بتبقى تحت الشركة اللي شغال عليها المستخدم.
"""

from django.contrib import admin, messages
from django.http import Http404
from django.contrib.admin.views.decorators import staff_member_required
from django.db import IntegrityError
from django.db.models import Count
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import get_language

from .middleware import SESSION_KEY, allowed_company_ids
from .models import Company, Plant


def _t(ar, en=None):
    return ar if get_language() == "ar" else (en or ar)


def _next_after_login(request):
    return f"{reverse('company_setup')}?next={request.get_full_path()}"


def _safe_next(request, fallback):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return fallback


def _company_rows(companies):
    """الشركات مع عدد مصانعها — للقائمة المنسدلة ولصفحة الشركة."""
    counts = dict(
        Plant.all_companies.values("company_id")
        .annotate(n=Count("plant_id"))
        .values_list("company_id", "n")
    )
    rows = []
    for company in companies:
        company.plant_total = counts.get(company.pk, 0)
        rows.append(company)
    return rows


@staff_member_required(login_url="/admin/login/")
def company_setup(request):
    """أول تشغيل: الشركة بس. مفيش أي حاجة تانية في الشاشة."""
    adding_another = request.GET.get("new") == "1"
    if Company.objects.exists() and not adding_another:
        return redirect("company_home")
    if adding_another and not request.user.is_superuser:
        raise Http404(_t("إضافة شركة للسوبر يوزر بس", "Only a superuser can add a company"))

    error = ""
    name = ""
    code = ""
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip()
        if not name:
            error = _t("اكتب اسم الشركة", "Enter the company name")
        else:
            if not code:
                code = "".join(ch for ch in name.upper() if ch.isalnum())[:20] or "COMPANY"
            base = code[:20]
            candidate = base
            n = 2
            while Company.objects.filter(code=candidate).exists():
                suffix = f"-{n}"
                candidate = base[: 20 - len(suffix)] + suffix
                n += 1
            company = Company.objects.create(code=candidate, name=name[:150])
            request.session[SESSION_KEY] = company.pk
            messages.success(request, _t(f"اتعملت شركة {company.name}. دلوقتي أضف مصانعها.", f"{company.name} is created. Add its plants now."))
            return redirect("company_home", company_id=company.pk)

    return render(
        request,
        "plants/company_setup.html",
        {
            "title": _t("إنشاء الشركة", "Create the company"),
            "error": error,
            "name": name,
            "code": code,
            "next": _safe_next(request, reverse("company_home")),
        },
    )


@staff_member_required(login_url="/admin/login/")
def company_home(request, company_id=None):
    """صفحة الشركة: الشركة في الأعلى، تحتها مصانعها، وكل شاشة بتفتح تحت المصنع."""
    allowed = allowed_company_ids(request.user)
    company_qs = Company.objects.order_by("name")
    if allowed is not None:
        company_qs = company_qs.filter(pk__in=allowed)
    companies = _company_rows(list(company_qs))
    if not companies:
        return redirect("company_setup")

    current = None
    if company_id is not None:
        current = next((c for c in companies if c.pk == company_id), None)
        if current is None:
            if allowed is not None:
                raise Http404(_t("الشركة دي مش ضمن شركاتك", "That company is not one of yours"))
            return redirect("company_home")
        request.session[SESSION_KEY] = current.pk
    else:
        current = next((c for c in companies if c.pk == request.session.get(SESSION_KEY)), None) or companies[0]

    # الشركة المعروضة هي الشركة الشغالة في نفس الطلب كمان: السايدبار والتوب بار
    # بيقروا من الطلب، فمينفعش يعرضوا شركة تانية غير اللي في الصفحة.
    request.session[SESSION_KEY] = current.pk
    request.company = current
    request.company_plants = list(
        Plant.all_companies.filter(company=current).order_by("plant_name")
    )

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        if action == "add_plant":
            name = (request.POST.get("plant_name") or "").strip()
            product_type = (request.POST.get("product_type") or "").strip()
            if not name:
                messages.error(request, _t("اكتب اسم المصنع", "Enter the plant name"))
            elif Plant.all_companies.filter(plant_name=name).exists():
                messages.error(request, _t("فيه مصنع بالاسم ده بالفعل", "A plant with this name already exists"))
            else:
                plant = Plant.all_companies.create(
                    plant_name=name[:50], product_type=product_type[:50], company=current
                )
                messages.success(
                    request,
                    _t(f"اتضاف مصنع {plant.plant_name} تحت {current.name}", f"{plant.plant_name} is added under {current.name}"),
                )
            return redirect("company_home", company_id=current.pk)
        if action == "rename_company":
            name = (request.POST.get("name") or "").strip()
            if name:
                current.name = name[:150]
                current.save(update_fields=["name"])
                messages.success(request, _t("اسم الشركة اتحدّث", "Company name updated"))
            return redirect("company_home", company_id=current.pk)
        return HttpResponseBadRequest(_t("إجراء غير معروف", "Unknown action"))

    plants = list(Plant.all_companies.filter(company=current).order_by("plant_name"))
    counts = {}
    try:
        from factory.models import ProductionBatch, QualityBatch
        from orders.models import Shipment

        counts = {
            "lots": dict(ProductionBatch.objects.filter(plant__in=plants).values("plant_id").annotate(n=Count("pk")).values_list("plant_id", "n")),
            "batches": dict(QualityBatch.objects.filter(plant__in=plants).values("plant_id").annotate(n=Count("pk")).values_list("plant_id", "n")),
            "shipments": dict(Shipment.objects.filter(plant__in=plants).values("plant_id").annotate(n=Count("pk")).values_list("plant_id", "n")),
        }
    except Exception:
        counts = {}
    for plant in plants:
        plant.lot_total = counts.get("lots", {}).get(plant.plant_id, 0)
        plant.batch_total = counts.get("batches", {}).get(plant.plant_id, 0)
        plant.shipment_total = counts.get("shipments", {}).get(plant.plant_id, 0)

    context = {
        **admin.site.each_context(request),
        "title": current.name,
        "companies": companies,
        "current_company": current,
        "plants": plants,
        "has_many_companies": len(companies) > 1,
    }
    return render(request, "plants/company_home.html", context)


@staff_member_required(login_url="/admin/login/")
def company_switch(request):
    """تبديل الشركة الشغالة: الجلسة بتحمل الشركة، وكل الشاشات بتتبعها."""
    if request.method != "POST":
        return redirect("company_home")
    try:
        company_id = int(request.POST.get("company") or 0)
    except (TypeError, ValueError):
        company_id = 0
    company = Company.objects.filter(pk=company_id).first()
    if company is None:
        return redirect("company_home")
    allowed = allowed_company_ids(request.user)
    if allowed is not None and company.pk not in allowed:
        messages.error(request, _t("مش مسموح تشتغل على الشركة دي", "You are not allowed to work on that company"))
        return redirect("company_home")
    request.session[SESSION_KEY] = company.pk
    messages.success(request, _t(f"شغال دلوقتي على شركة {company.name}", f"Working on {company.name}"))
    target = _safe_next(request, reverse("company_home"))
    # لو جاي من صفحة شركة تانية، اقف على صفحة الشركة الشغالة الجديدة
    if target.startswith("/company/") and not target.startswith("/company/switch"):
        target = reverse("company_home")
    return redirect(target)


@staff_member_required(login_url="/admin/login/")
def plant_detail(request, plant_id):
    """صفحة المصنع: شركته في الأعلى، وتحتها شاشاته العاملة."""
    plant = Plant.objects.filter(pk=plant_id).select_related("company").first()
    if plant is None:
        raise Http404(_t("المصنع ده مش تابع للشركة الشغالة", "That plant is not part of the active company"))
    counts = {}
    try:
        from factory.models import ProductionBatch, QualityBatch
        from orders.models import Shipment
        from lab.models import Sample

        counts = {
            "lots": ProductionBatch.objects.filter(plant=plant).count(),
            "batches": QualityBatch.objects.filter(plant=plant).count(),
            "samples": Sample.objects.filter(plant=plant).count(),
            "shipments": Shipment.objects.filter(plant=plant).count(),
        }
    except Exception:
        counts = {}
    context = {
        **admin.site.each_context(request),
        "title": plant.plant_name,
        "plant": plant,
        "company": plant.company,
        "counts": counts,
    }
    return render(request, "plants/plant_detail.html", context)


@staff_member_required(login_url="/admin/login/")
def company_edit(request, company_id):
    """تعديل بيانات الشركة (الاسم والكود)."""
    company = Company.objects.filter(pk=company_id).first()
    if company is None:
        return redirect("company_home")
    if request.method != "POST":
        return redirect("company_home", company_id=company.pk)
    name = (request.POST.get("name") or "").strip()
    code = (request.POST.get("code") or "").strip()
    if not name:
        messages.error(request, _t("اسم الشركة مطلوب", "The company name is required"))
        return redirect("company_home", company_id=company.pk)
    company.name = name[:150]
    if code and code[:20] != company.code:
        try:
            company.code = code[:20]
            company.save(update_fields=["name", "code"])
        except IntegrityError:
            messages.error(request, _t("الكود مستخدم في شركة تانية", "That code is used by another company"))
            company.refresh_from_db()
            company.name = name[:150]
            company.save(update_fields=["name"])
    else:
        company.save(update_fields=["name"])
    messages.success(request, _t("بيانات الشركة اتحدّثت", "Company details updated"))
    return redirect("company_home", company_id=company.pk)
