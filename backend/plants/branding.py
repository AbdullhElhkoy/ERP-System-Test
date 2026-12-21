"""براندنج الشركة.

الشعار بييجي من سجل الشركة نفسه (رفع من شاشة الهيكل التنظيمي)، ومش مكتوب في
قوالب الواجهة. الملفات الرسمية لشركة ايفرجرو مرفقة مع النظام كأصول افتراضية
لأي شركة اسمها أو كودها فيه evergrow / ايفرجرو، ولو مفيش شعار مرفوع بنرجّع
اسم الشركة لوحده.
"""

from pathlib import Path

from django.conf import settings
from django.templatetags.static import static

BUNDLED_DIR = Path(settings.BASE_DIR) / "static" / "branding" / "evergrow"

BUNDLED = {
    "logo_wide": "branding/evergrow/evergrow-logo.svg",
    "logo_wide_print": "branding/evergrow/evergrow-logo.svg",
    "logo_mark": "branding/evergrow/evergrow-mark.png",
    "logo_stacked": "branding/evergrow/evergrow-stacked.svg",
    "icon": "branding/evergrow/favicon-32.png",
    "icon_apple": "branding/evergrow/favicon-180.png",
}

EVERGROW_HINTS = ("evergrow", "ايفرجرو", "إيفرجرو", "ايفر جرو")


def matches_bundled_brand(company):
    """هل الشركة دي هي صاحبة الأصول المرفقة مع النظام؟"""
    if company is None:
        return False
    haystack = f"{company.name or ''} {company.code or ''}".lower()
    return any(hint in haystack for hint in EVERGROW_HINTS)


def _file_url(field_file):
    if not field_file:
        return ""
    try:
        return field_file.url
    except ValueError:
        return ""


def brand_for(company):
    """شكل البراند اللي القوالب بتقراه.

    الترتيب: شعار مرفوع على الشركة، وإلا الأصول المرفقة مع النظام لو الشركة هي
    ايفرجرو أو لسه مفيش شركة مسجّلة (يعني النظام نفسه براند ايفرجرو)، وإلا اسم
    الشركة لوحده.
    """
    bundled = matches_bundled_brand(company) or company is None
    wide = _file_url(getattr(company, "logo_wide", None))
    uploaded_mark = _file_url(getattr(company, "logo_mark", None))
    mark = uploaded_mark
    if not wide and bundled:
        wide = static(BUNDLED["logo_wide"])
    if not mark and bundled:
        mark = static(BUNDLED["logo_mark"])
    name = (company.name if company else "") or ""
    return {
        "company": company,
        "name": name,
        "logo_wide_url": wide,
        "logo_print_url": wide,
        "logo_mark_url": mark,
        "logo_stacked_url": uploaded_mark or (static(BUNDLED["logo_stacked"]) if bundled else ""),
        "icon_url": static(BUNDLED["icon"]) if bundled else (mark or ""),
        "icon_apple_url": static(BUNDLED["icon_apple"]) if bundled else (mark or ""),
        "has_logo": bool(wide or mark),
    }


def active_company(request):
    """الشركة الحالية: اللي اتفتحت في الجلسة، أو الشركة الوحيدة لو فيه واحدة بس."""
    from plants.models import Company

    # middleware الشركة بيحط الشركة الحالية على الطلب، وهي المرجع الأول
    company = getattr(request, "company", None)
    if company is not None:
        return company
    company_id = request.session.get("org_company_id") if hasattr(request, "session") else None
    if company_id:
        company = Company.objects.filter(pk=company_id).first()
        if company:
            return company
    companies = list(Company.objects.order_by("pk")[:2])
    if len(companies) == 1:
        return companies[0]
    return None


def brand_context(request):
    """context processor: brand + company + اسم المنتج متاحين في كل قالب.

    brand = براند الشركة اللي بتستخدم النظام (شعارها واسمها)،
    product_name = اسم النظام نفسه. الاتنين منفصلين عن بعض.
    """
    product_name = getattr(settings, "PRODUCT_NAME", "Chem Flow ERP System")
    try:
        company = active_company(request)
        return {
            "brand": brand_for(company),
            "brand_company": company,
            "product_name": product_name,
            "active_company": company,
            "companies": getattr(request, "companies", []) or [],
            "company_plants": getattr(request, "company_plants", []) or [],
        }
    except Exception:  # قاعدة البيانات لسه بتتبني وقت الـ migrate
        return {
            "brand": brand_for(None), "brand_company": None, "product_name": product_name,
            "active_company": None, "companies": [], "company_plants": [],
        }
