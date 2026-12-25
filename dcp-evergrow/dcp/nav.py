"""شريط التنقل: مكان الصفحة الحالية على شكل مسار بالأسماء العربية.

كل صفحة ليها اسم في القائمة، والقسم اللي بتنتمي له. الصفحة الحالية آخر
جزء في المسار (من غير لينك)، واللي قبلها أقسام بتوصل لبعضها.
"""

# اسم الرابط في urls.py → (اسم القسم, لينك القسم, اسم الصفحة)
PAGES = {
    "home": ("", "", "الرئيسية"),
    # إدخال البيانات
    "entries": ("إدخال البيانات", "/entry/", "الإدخال"),
    "all_bags": ("إدخال البيانات", "/entry/", "كل البجزات"),
    "production": ("إدخال البيانات", "/entry/", "إنتاج البجزات"),
    "church_production": ("إدخال البيانات", "/entry/", "بجزات الكنسه والصناعى"),
    "church_production_new": ("بجزات الكنسه والصناعى", "/entry/church-production/", "إنتاج بجزات الكنسه"),
    "church_industrial_conversion": ("بجزات الكنسه والصناعى", "/entry/church-production/", "تدوير بجزات الكنسة فى صناعى"),
    "church_industrial_issue": ("بجزات الكنسه والصناعى", "/entry/church-production/", "تسليم البجزات الصناعى للمخزن"),
    "church_acid_issue": ("بجزات الكنسه والصناعى", "/entry/church-production/", "صرف البجزات لمصنع حمض الفسفوريك"),
    "church_warehouse": ("بجزات الكنسه والصناعى", "/entry/church-production/", "المخزن"),
    "church_waste_store": ("بجزات الكنسه والصناعى", "/entry/church-production/", "هادر مخزن"),
    "church_waste_production": ("بجزات الكنسه والصناعى", "/entry/church-production/", "هادر إنتاج"),
    "production_classify": ("إدخال البيانات", "/entry/production/", "بجزات الوردية"),
    "loading": ("إدخال البيانات", "/entry/", "التحميل"),
    "loading_bags_export": ("إدخال البيانات", "/entry/loading/", "تحميل بجزات تصدير"),
    "loading_sacks_export": ("التحميل", "/entry/loading/", "شكاير تصدير"),
    "loading_sacks_local": ("التحميل", "/entry/loading/", "شكاير محلي"),
    "loading_bags_local": ("التحميل", "/entry/loading/", "بجزات محلي"),
    "loading_bulk": ("التحميل", "/entry/loading/", "بالك تصدير"),
    "preparation": ("إدخال البيانات", "/entry/", "التجهيز"),
    "delivery": ("إدخال البيانات", "/entry/", "التسليم"),
    "delivery_bags": ("إدخال البيانات", "/entry/delivery/", "تسليم البجزات"),
    "delivery_bags_edit": ("إدخال البيانات", "/entry/delivery/bags/", "تعديل تسليم البجزات"),
    "delivery_bags_done": ("إدخال البيانات", "/entry/delivery/bags/", "تم تسليم البجزات"),
    "delivery_sacks": ("إدخال البيانات", "/entry/delivery/", "تسليم الشكاير"),
    "delivery_sacks_edit": ("إدخال البيانات", "/entry/delivery/sacks/", "تعديل تسليم الشكاير"),
    "delivery_sacks_done": ("إدخال البيانات", "/entry/delivery/sacks/", "تم تسليم الشكاير"),
    "sacks": ("إدخال البيانات", "/entry/", "تعبئة الشكاير"),
    "return_store": ("إدخال البيانات", "/entry/", "مرتجع للمخزن"),
    "return_store_bags": ("إدخال البيانات", "/entry/return-store/", "مرتجع بجزات"),
    "return_store_sacks": ("إدخال البيانات", "/entry/return-store/", "مرتجع شكاير"),
    "return_customers": ("إدخال البيانات", "/entry/", "مرتجع عملاء"),
    # البيانات المسجلة
    "records": ("البيانات المسجلة", "", "البيانات المسجلة"),
    "records_section": ("البيانات المسجلة", "/records/", "قسم"),
    "records_loading": ("البيانات المسجلة", "/records/", "التحميل"),
    # التقارير
    "reports": ("التقارير", "", "التقارير"),
    "reports_section": ("التقارير", "/reports/", "قسم"),
    # تعبئة الشكاير
    "packing_classify": ("تعبئة الشكاير", "", "بيانات الوردية"),
    "packing_shift": ("تعبئة الشكاير", "/packing/classify/", "بيانات الوردية"),
    "packing_sacks_data": ("تعبئة الشكاير", "/packing/classify/", "بيانات الشكاير"),
    "packing_spec": ("تعبئة الشكاير", "/packing/classify/", "مواصفة التعبئة"),
    "packing_batches": ("تعبئة الشكاير", "/packing/classify/", "باتشات الشكائر"),
    "packing_batches_local": ("تعبئة الشكاير", "/packing/classify/", "باتشات الشكائر · محلي"),
    "packing_batches_export": ("تعبئة الشكاير", "/packing/classify/", "باتشات الشكائر · تصدير"),
    # المبيعات والقوائم
    "sales_home": ("المبيعات", "", "المبيعات"),
    "sales_orders": ("المبيعات", "", "المبيعات"),
    "sales_export": ("المبيعات", "/sales/", "تصدير"),
    "sales_local": ("المبيعات", "/sales/", "محلي"),
    "lists_view": ("القوائم", "", "القوائم"),
    # الإعدادات
    "limits": ("الإعدادات", "", "الحدود"),
    "spec": ("الإعدادات", "", "المواصفات"),
    "spec_bags": ("الإعدادات", "/spec/", "مواصفات البجزات"),
    "reasons": ("الإعدادات", "", "الأسباب"),
    "cnumber_settings": ("الإعدادات", "", "رقم C"),
    # عام
    "chat": ("", "", "الشات"),
    "activity_feed": ("", "", "سجل النشاط"),
    "listing": ("", "", "البحث"),
    "own_password": ("", "", "كلمة السر"),
}


SECTION_NAMES = {
    "loading": "التحميل",
    "preparation": "التجهيز",
    "delivery": "التسليم",
    "sacks": "الشكاير",
    "bags": "البجزات",
    "production": "الإنتاج",
    "warehouse": "المخزن",
}


def crumbs(request):
    """مسار الصفحة: من الجذر لحد الصفحة الحالية."""
    match = getattr(request, "resolver_match", None)
    if match is None or not getattr(request.user, "is_authenticated", False):
        return []

    name = match.url_name or ""
    info = PAGES.get(name)
    # الأقسام اللي بتتفتح من نفس الصفحة (/records/<section>/): اسم القسم من اللينك
    if info and info[2] == "قسم":
        slug = (match.kwargs or {}).get("section", "")
        info = (info[0], info[1], SECTION_NAMES.get(slug, slug or "قسم"))
    trail = [("مصنع DCP", "/")]

    if info:
        section, section_url, page = info
        if section:
            # القسم بيتحط لو احنا مش واقفين عليه بالظبط
            if section_url and section_url != request.path:
                trail.append((section, section_url))
            else:
                trail.append((section, None))
        if page and page != section:
            trail.append((page, None))
        elif page and not section:
            trail.append((page, None))
    else:
        # صفحة مش في القائمة: بنعرض آخر جزء من اللينك
        last = [p for p in request.path.split("/") if p]
        trail.append((last[-1] if last else "الصفحة", None))

    # آخر جزء هو الصفحة الحالية: من غير لينك
    return [(label, None if i == len(trail) - 1 else url) for i, (label, url) in enumerate(trail)]


def title(request):
    """عنوان قصير للتاب: آخر جزء في المسار."""
    trail = crumbs(request)
    return trail[-1][0] if trail else ""


def up_url(request):
    """لينك «لأعلى مستوى»: أقرب جزء قبله لينك."""
    trail = crumbs(request)
    for label, url in reversed(trail[:-1]):
        if url:
            return url
    return "/"
