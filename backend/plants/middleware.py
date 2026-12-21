"""سياق الشركة: الشركة الحالية، وقفل أول تشغيل قبل ما توجد شركة.

الطلب بيمر على اتنين:
1. CompanyContextMiddleware — بيحدد الشركة الحالية (الجلسة ← الشركة الوحيدة ←
   أول شركة)، ويحطها في thread-local عشان المدراء المقفولين عليها، ويجهّز
   request.company و request.companies و request.company_plants للقوالب.
2. CompanyGateMiddleware — طول ما مفيش أي شركة، مفيش حاجة شغالة غير إنشاء شركة.
"""

from urllib.parse import quote

from django.db import OperationalError, ProgrammingError
from django.shortcuts import redirect

from .tenancy import clear_current_company, set_current_company

SESSION_KEY = "active_company_id"

# مسارات مسموحة قبل وجود شركة: الدخول والخروج، ملفات الاستاتيك، اللغة، وشاشة إنشاء الشركة.
GATE_EXEMPT_PREFIXES = (
    "/company/setup",
    "/admin/login",
    "/admin/logout",
    "/admin/password_reset",
    "/admin/jsi18n",
    "/i18n/",
    "/static/",
    "/media/",
    "/favicon",
)


def allowed_company_ids(user):
    """الشركات اللي المستخدم ليه مصنع فيها — نطاقه من الهيكل التنظيمي.

    None معناها مفيش نطاق (سوبر يوزر، أو مستخدم لسه من غير منصب): زي الأول، كل
    الشركات. أول ما يبقى ليه منصب بمصانع، بيتقفل على شركات مصانعه بس.
    """
    if user is None or not getattr(user, "is_authenticated", False) or user.is_superuser:
        return None
    try:
        from custom_permissions.models import get_viewable_plant_ids
        from .models import Plant
        from .tenancy import all_companies_scope

        with all_companies_scope():
            plant_ids = list(get_viewable_plant_ids(user).values_list("plant_id", flat=True))
            if not plant_ids:
                return None
            return set(
                Plant.all_companies.filter(plant_id__in=plant_ids).values_list("company_id", flat=True)
            )
    except Exception:
        return None


def _companies(user=None):
    from .models import Company

    qs = Company.objects.order_by("name")
    allowed = allowed_company_ids(user)
    if allowed is not None:
        qs = qs.filter(pk__in=allowed)
    return list(qs)


def resolve_company(request):
    """الشركة الحالية للطلب، أو None لو لسه مفيش شركة."""
    companies = _companies(request.user)
    if not companies:
        return None
    by_id = {c.pk: c for c in companies}
    session_id = None
    try:
        session_id = request.session.get(SESSION_KEY)
    except Exception:
        session_id = None
    if session_id in by_id:
        return by_id[session_id]
    company = companies[0] if len(companies) == 1 else None
    if company is None:
        company = companies[0]
    try:
        request.session[SESSION_KEY] = company.pk
    except Exception:
        pass
    return company


class CompanyContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        company = None
        companies = []
        try:
            companies = _companies(request.user)
            company = resolve_company(request)
        except (ProgrammingError, OperationalError):
            # قاعدة البيانات لسه بتتبني (migrate) — الطلب ده مش محتاج شركة.
            company = None
        request.company = company
        request.companies = companies
        request.company_plants = []
        if company is not None:
            from .models import Plant

            request.company_plants = list(
                Plant.objects.all_companies().filter(company=company).order_by("plant_name")
            )
        set_current_company(company.pk if company is not None else None)
        try:
            return self.get_response(request)
        finally:
            clear_current_company()


class CompanyGateMiddleware:
    """مفيش شركة = مفيش نظام. كل حاجة بتتحوّل لشاشة إنشاء الشركة."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or "/"
        if any(path.startswith(prefix) for prefix in GATE_EXEMPT_PREFIXES):
            return self.get_response(request)
        from .models import Company

        try:
            has_company = Company.objects.exists()
        except (ProgrammingError, OperationalError):
            return self.get_response(request)
        if has_company:
            return self.get_response(request)
        return redirect(f"/company/setup/?next={quote(path)}")
