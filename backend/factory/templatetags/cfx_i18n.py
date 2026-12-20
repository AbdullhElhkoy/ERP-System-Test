from django import template
from django.utils.translation import get_language

register = template.Library()

AR = {
    "Custom_Permissions": "الأذونات المخصصة", "Employees": "الموظفون", "Factory": "المصنع",
    "HR": "الموارد البشرية", "IT": "تقنية المعلومات", "Lab": "المعمل", "Orders": "الطلبات",
    "Plants": "المصانع", "Quality Control": "مراقبة الجودة", "Shared_Definitions": "التعريفات المشتركة",
    "Warehousing": "المخازن",
    "Column permissions": "أذونات الأعمدة", "Screen columns": "أعمدة الشاشات", "Screens": "الشاشات",
    "Employee assignments": "إسناد الموظفين", "Rotation references": "مراجع الورديات",
    "Shift groups": "مجموعات الورديات", "Shift rotation patterns": "أنماط دوران الورديات",
    "Shift types": "أنواع الورديات", "Attendances": "الحضور", "Contracts": "العقود",
    "Disciplines": "الجزاءات", "Employee Profiles": "ملفات الموظفين", "Leave balances": "أرصدة الأجازات",
    "Leaves": "الأجازات", "Trainings": "التدريبات", "Asset Categories": "فئات الأصول",
    "Asset handovers": "تسليم الأصول", "Employee accounts": "حسابات الموظفين",
    "It assets": "أصول تقنية المعلومات", "It clearances": "مخالصات تقنية المعلومات",
    "Sample groups": "مجموعات العينات", "Sample required tests": "الاختبارات المطلوبة للعينات",
    "Sample test results": "نتائج اختبارات العينات", "Samples": "العينات", "Customers": "العملاء",
    "Order movements": "حركات الطلبات", "Order plant allocation change logs": "سجل تغييرات تخصيص المصانع",
    "Order plant allocations": "تخصيص الطلبات للمصانع", "Quotations": "عروض الأسعار",
    "Sales orders": "أوامر البيع", "Sales price lists": "قوائم أسعار البيع", "Departments": "الأقسام", "Organisation structure": "الهيكل التنظيمي",
    "Org positions": "الوظائف التنظيمية", "Roles": "الأدوار", "Quality decisions": "قرارات الجودة", "Product physical tests": "التحاليل الفيزيائية", "Tank": "تنك", "Tanks": "التناكات", "Tank samples": "عينات التناكات", "Tank sample results": "نتائج عينات التناكات", "Tank sample": "عينة تنك", "Tank sample result": "نتيجة عينة تنك", "Material form": "شكل خامة", "Material forms": "أشكال الخامات", "Product physical test": "تحليل فيزيائي",
    "Quality grades": "درجات الجودة", "Raw Materials": "المواد الخام", "Spare Parts": "قطع الغيار",
    "Final Products": "المنتجات النهائية", "Packaging Materials": "مواد التعبئة والتغليف",
    "New Factory": "مصنع جديد", "Waiting for": "في انتظار", "Settings": "الإعدادات", "Raw materials": "المواد الخام", "Stock": "المخزون", "What came in, what moved, and every quantity available now": "ما دخل، وما تحرك، وكل كمية متاحة الآن", "Suppliers by quality": "الموردون حسب الجودة", "Per supplier and material: rejected, accepted with a deduction, accepted without one": "لكل مورد وخامة: مرفوض، ومقبول بخصم، ومقبول بدون خصم", "Process stages": "مراحل العملية", "Stock sits in the store; only an issue carries the plant's name": "المخزون في المخزن، والصرف وحده يحمل اسم المصنع", "tons available": "طن متاحة", "Site administration": "إدارة الموقع", "Overview": "نظرة عامة", "Show counts": "إظهار الأعداد", "Authentication and Authorization": "المصادقة والتفويض",
    "QualityBatch": "باتشات الجودة",
    "OrderBatchAllocation": "تخصيص الباتشات للطلبيات",
    "Core": "صور المراحل",
    "Stage photos": "صور المراحل",
    "Stage photo": "صورة مرحلة",
    "notification": "إشعار",
    "notifications": "الإشعارات",
    "stage department": "إسناد مرحلة",
    "stage departments": "إسناد المراحل",
    "notification recipient": "مستلم إشعار",
    "notification recipients": "مستلمو الإشعارات",
    "shipment": "شحنة خارجة",
    "shipments": "الشحنات الخارجة",
    "shipment tolerance": "هامش سماحية الوزن",
    "shipment tolerances": "هوامش سماحية الوزن",
}


@register.filter(name="ar")
def ar(value):
    if get_language() != "ar":
        return str(value).replace("_", " ")
    text = str(value)
    if text.startswith("+ "):
        return AR.get(text[2:], text[2:])
    if text in AR:
        return AR[text]
    # English session: app labels arrive as Custom_Permissions / Shared_Definitions
    return text.replace("_", " ")


# ---- Home tile grid: fixed shade per app, one green family -------------------
APP_SHADE = {
    "factory": 1, "auth": 2, "custom_permissions": 3, "employees": 4,
    "hr": 5, "it": 6, "lab": 7, "orders": 8, "packaging": 2,
    "plants": 3, "quality_control": 4, "shared_definitions": 5,
    "warehousing": 6,
}
DEFAULT_SHADE = 1

# One icon per app, drawn inline as single-weight SVG (see shell/appicon.html)
APP_ICON = {
    "factory": "factory", "auth": "lock", "custom_permissions": "key",
    "employees": "users", "hr": "briefcase", "it": "monitor", "lab": "flask",
    "orders": "cart", "packaging": "box", "plants": "building",
    "quality_control": "shield", "shared_definitions": "sliders",
    "warehousing": "warehouse",
}

MODEL_ICON_RULES = [
    (("shift", "rotation", "attendance", "contract", "leave", "training",
      "discipline", "assignment", "employee", "user", "account", "profile",
      "handover", "clearance", "role", "position", "department", "group"),
     "users"),
    (("asset", "screen", "column", "permission"), "monitor"),
    (("stock", "ledger", "balance", "material", "supplier", "product",
      "packaging", "packing", "lot", "delivery", "inventory", "voucher",
      "receiving", "issue", "count", "sample"), "box"),
    (("order", "quotation", "customer", "price", "allocation", "movement"), "cart"),
    (("reading", "result", "analysis", "test", "grade", "decision",
      "conformity", "rule", "definition", "specification", "stage", "ton",
      "conversion", "point", "reason", "setting"), "flask"),
    (("plant", "factory", "location"), "building"),
]


@register.filter(name="shade")
def shade(value):
    return APP_SHADE.get(str(value), DEFAULT_SHADE)


@register.filter(name="appicon")
def appicon(value):
    return APP_ICON.get(str(value), "grid")


@register.filter(name="modelicon")
def modelicon(value):
    text = str(value).lower()
    for keys, icon in MODEL_ICON_RULES:
        if any(k in text for k in keys):
            return icon
    return "grid"


@register.simple_tag(name="app_count")
def app_count(app_label):
    """Record count for the app's main table, or '' when there is no single one."""
    from django.apps import apps as django_apps
    main = {
        "auth": ("auth", "User"),
        "custom_permissions": ("custom_permissions", "Screen"),
        "employees": ("employees", "Employee"),
        "factory": ("plants", "Plant"),
        "hr": ("hr", "Leave"),
        "it": ("it", "ITAsset"),
        "lab": ("lab", "Sample"),
        "orders": ("orders", "SalesOrder"),
        "packaging": ("packaging", "PackagingMaterial"),
        "plants": ("plants", "Plant"),
        "quality_control": ("quality_control", "QualityDecision"),
        "shared_definitions": ("shared_definitions", "QualityGrade"),
        "warehousing": ("raw_materials", "Material"),
    }.get(str(app_label))
    if not main:
        return ""
    try:
        return django_apps.get_model(*main).objects.count()
    except Exception:
        return ""


# ---- Home cards -------------------------------------------------------------
# One entry per module, in the order the user asked for. "url" is the page that
# module already opens today; a module with no page yet is marked soon=True.
# The home page keeps these visible; everything else lives behind "كل الأدوات".
HOME_PRIMARY = ("plants", "raw", "warehousing", "lab", "quality", "reports")

HOME_CARDS = [
    ("plants", "المصانع", "Plants", "المصانع ومصانع الإنتاج",
     "Plants and factory floors", "admin_app:plants", "building", False),
    ("raw", "المواد الخام", "Raw materials", "الاستلام والتحليل والصرف",
     "Receipts, analysis and issue", "warehousing:raw_materials_hub", "box", False),
    ("factory", "المصنع", "Factory", "إدارة المصانع وخطط الإنتاج",
     "Plants, production lines and settings", "admin_app:factory", "factory", False),
    ("warehousing", "المخازن", "Warehouses", "إدارة المخازن والحركة",
     "Raw materials, spare parts and packaging", "warehousing:warehousing_hub", "warehouse", False),
    ("orders", "الطلبات", "Orders", "متابعة الطلبات وتخصيص المصانع",
     "Sales orders, quotations and plant allocation", "admin_app:orders", "cart", False),
    ("purchases", "المشتريات", "Purchases", "إدارة المشتريات والموردين",
     "Deliveries, suppliers and material lots", "warehousing:raw_materials_hub", "box", False),
    ("hr", "الموارد البشرية", "Human Resources", "إدارة الموظفين والورديات",
     "Employees, shifts, leaves and contracts", "admin_app:hr", "users", False),
    ("assets", "الأصول", "Assets", "إدارة الأصول والممتلكات",
     "IT assets, handovers and accounts", "admin_app:it", "monitor", False),
    ("lab", "المعمل", "Laboratory", "إدارة التحاليل والمعمل",
     "Samples, required tests and results", "admin_app:lab", "flask", False),
    ("quality", "مراقبة الجودة", "Quality Control", "متابعة الجودة والاختبارات",
     "Conformity rules and quality decisions", "admin_app:quality_control", "shield", False),
    ("reports", "التقارير", "Reports", "لوحة لكل إدارة ومقارنة بين المصانع",
     "A dashboard per department and the plant comparison", "analytics:departments", "chart", False),
    ("analytics", "التحليلات", "Analytics", "تحليل البيانات والإحصائيات",
     "Production, stock and quality analytics", "analytics:dashboard", "pie", False),
    ("settings", "الإعدادات", "Settings", "إعدادات النظام والتخصيص",
     "Screens, columns and permissions", "admin_app:custom_permissions", "gear", False),
    ("users", "المستخدمون", "Users", "إدارة المستخدمين والصلاحيات",
     "Accounts, groups and access", "admin:auth_user_changelist", "lock", False),
    ("maintenance", "الصيانة", "Maintenance", "إدارة الصيانة وقطع الغيار",
     "Spare parts store and issue vouchers", "warehousing:spare_parts", "wrench", False),
    ("manufacturing", "التصنيع", "Manufacturing", "إدارة خطوط التصنيع",
     "Reaction readings and final product entry", "factory:process_reading_grid", "lines", False),
    ("inventory", "الجرد", "Inventory Count", "جرد المخزون",
     "Stock counts by store", "admin:spare_parts_stockcount_changelist", "clipboard", False),
    ("customers", "العملاء", "Customers", "إدارة العملاء",
     "Customer records and price lists", "admin:orders_customer_changelist", "users", False),
]


def _card_url(name):
    from django.urls import NoReverseMatch, reverse
    if not name:
        return ""
    try:
        if name.startswith("admin_app:"):
            return reverse("admin:app_list", args=[name.split(":", 1)[1]])
        return reverse(name)
    except NoReverseMatch:
        return ""


# الشاشات كلها في صفحة واحدة: مربعات صغيرة، والاسم جواها.
# (المجموعة، اسمها عربي/إنجليزي، [(أيقونة، الاسم العربي، الاسم الإنجليزي، اسم الرابط، وسائط الرابط)])
HOME_TILES = [
    ("plants", "المصانع", "Plants", [
        ("building", "المصانع", "Plants", "admin:plants_plant_changelist"),
        ("users", "الهيكل التنظيمي", "Org tree", "org_tree"),
        ("briefcase", "الوظائف", "Positions", "admin:plants_orgposition_changelist"),
        ("building", "الأقسام", "Departments", "admin:plants_department_changelist"),
    ]),
    ("raw", "المواد الخام", "Raw materials", [
        ("box", "المواد الخام", "Raw materials", "warehousing:raw_materials_hub"),
        ("box", "وصول شاحنة", "Truck arrival", "warehousing:delivery_entry"),
        ("warehouse", "الاستلام", "Receive", "warehousing:store_intake"),
        ("flask", "سحب العينة", "Sample", "warehousing:analysis1_entry"),
        ("shield", "قرار الجودة", "QC decision", "warehousing:deliveries_data"),
        ("sliders", "قسيمة الميزان", "Weighbridge", "warehousing:weighbridge_data"),
        ("warehouse", "بعد الوزن", "After weighing", "warehousing:weighing_entry"),
        ("box", "الصرف", "Issue", "warehousing:issue_entry"),
        ("box", "مخزون الخام", "Raw stock", "warehousing:raw_materials_stock"),
        ("chart", "تقارير المخزن", "Store reports", "warehousing:deliveries_reports"),
        ("shield", "جودة الموردين", "Supplier quality", "warehousing:suppliers_quality"),
        ("gear", "إعدادات المخازن", "Store settings", "warehousing:warehousing_settings"),
    ]),
    ("factory", "المصنع", "Factory", [
        ("factory", "الإنتاج", "Production", "factory:production_hub"),
        ("box", "استلام الخام", "Raw receipt", "factory:plant_receipt"),
        ("flask", "التفاعل", "Reaction", "factory:reaction_entry"),
        ("box", "المنتج", "Product", "factory:product_entry"),
        ("box", "التعبئة", "Packing", "factory:packing_entry"),
        ("lines", "قراءة العملية", "Process readings", "factory:process_reading_grid"),
        ("clipboard", "باتشات الجودة", "Quality batches", "factory:quality_batches"),
        ("clipboard", "قواعد العينات", "Sampling rules", "factory:sampling_rules"),
        ("chart", "تقارير الإنتاج", "Production reports", "factory:production_report"),
        ("clipboard", "بيانات الإنتاج", "Production data", "factory:production_data"),
    ]),
    ("warehousing", "المخازن", "Warehouses", [
        ("warehouse", "المخازن", "Warehouses", "warehousing:warehousing_hub"),
        ("box", "مواد التعبئة", "Packaging", "warehousing:packaging_materials"),
        ("wrench", "قطع الغيار", "Spare parts", "warehousing:spare_parts"),
        ("box", "المنتج النهائي", "Final products", "warehousing:final_product"),
        ("box", "بيانات التعبئة", "Packaging data", "warehousing:packaging_data"),
        ("wrench", "بيانات قطع الغيار", "Spare parts data", "warehousing:spare_parts_data"),
        ("box", "بيانات المنتج", "Final products data", "warehousing:final_products_data"),
    ]),
    ("orders", "الطلبات", "Orders", [
        ("cart", "طلبيات البيع", "Sales orders", "orders:sales_orders"),
        ("cart", "طلبيات التصدير", "Export orders", "orders:export_orders"),
        ("box", "تخصيص الباتشات", "Allocation", "orders:batch_allocation"),
        ("clipboard", "التحضير", "Preparation", "orders:shipment_preparation"),
        ("cart", "التحميل", "Loading", "orders:shipment_loading"),
        ("clipboard", "المستندات", "Documents", "orders:shipment_documents"),
        ("chart", "تقارير التحميل", "Loading reports", "orders:shipping_report"),
    ]),
    ("purchases", "المشتريات", "Purchases", [
        ("users", "الموردون", "Suppliers", "admin:raw_materials_supplier_changelist"),
        ("shield", "جودة الموردين", "Supplier quality", "warehousing:suppliers_quality"),
        ("box", "شحنات الخام", "Raw deliveries", "warehousing:deliveries_data"),
        ("chart", "تقارير المخزن", "Store reports", "warehousing:deliveries_reports"),
    ]),
    ("hr", "الموارد البشرية", "Human Resources", [
        ("users", "لوحة الموارد البشرية", "HR board", "hr:dashboard"),
        ("users", "الموظفون", "Employees", "admin:hr_hremployeeprofile_changelist"),
        ("clipboard", "الحضور", "Attendance", "admin:hr_attendance_changelist"),
        ("clipboard", "الأجازات", "Leaves", "admin:hr_leave_changelist"),
        ("clipboard", "العقود", "Contracts", "admin:hr_contract_changelist"),
        ("sliders", "الورديات", "Shifts", "admin:employees_shifttype_changelist"),
    ]),
    ("assets", "الأصول", "Assets", [
        ("monitor", "لوحة الأصول", "Assets board", "it:dashboard"),
        ("monitor", "أصول تقنية المعلومات", "IT assets", "admin:it_itasset_changelist"),
        ("key", "حسابات الموظفين", "Employee accounts", "admin:it_employeeaccount_changelist"),
    ]),
    ("lab", "المعمل", "Laboratory", [
        ("flask", "سحب العينات", "Sampling", "lab:lab_sampling"),
        ("flask", "العينات", "Samples", "admin:lab_sample_changelist"),
        ("clipboard", "مجموعات العينات", "Sample groups", "admin:lab_samplegroup_changelist"),
        ("clipboard", "نتائج الاختبارات", "Test results", "admin:lab_sampletestresult_changelist"),
    ]),
    ("quality", "مراقبة الجودة", "Quality Control", [
        ("shield", "قرارات الجودة", "Decisions", "quality_control:quality_decisions"),
        ("clipboard", "عدم المطابقة", "NCR", "quality_control:ncr_list"),
        ("chart", "تقارير الجودة", "Quality reports", "quality_control:quality_report"),
        ("shield", "درجات الجودة", "Quality grades", "admin:shared_definitions_qualitygrade_changelist"),
    ]),
    ("reports", "التقارير", "Reports", [
        ("chart", "لوحات الإدارات", "Departments", "analytics:departments"),
        ("chart", "مقارنة المصانع", "Plant comparison", "analytics:cross_plant"),
        ("warehouse", "لوحة المخزن", "Store board", "analytics:department", ["store"]),
        ("sliders", "لوحة الميزان", "Weighbridge board", "analytics:department", ["scale"]),
        ("flask", "لوحة المعمل", "Lab board", "analytics:department", ["lab"]),
        ("shield", "لوحة الجودة", "Quality board", "analytics:department", ["quality"]),
        ("factory", "لوحة الإنتاج", "Production board", "analytics:department", ["production"]),
        ("cart", "لوحة التحميل", "Loading board", "analytics:department", ["loading"]),
        ("chart", "تقارير التحميل", "Loading reports", "orders:shipping_report"),
        ("chart", "تقارير الجودة", "Quality reports", "quality_control:quality_report"),
        ("chart", "تقارير الإنتاج", "Production reports", "factory:production_report"),
    ]),
    ("analytics", "التحليلات", "Analytics", [
        ("pie", "نظرة عامة", "Overview", "analytics:dashboard"),
        ("chart", "تحليلات الإنتاج", "Production analytics", "analytics:production"),
        ("chart", "تحليلات المخزون", "Stock analytics", "analytics:stock"),
        ("chart", "تحليل الصرف", "Issue analysis", "analytics:stock_issues"),
        ("lines", "ضبط العملية", "Process control", "analytics:spc"),
        ("shield", "تحليلات الجودة", "Quality analytics", "analytics:quality"),
    ]),
    ("settings", "الإعدادات", "Settings", [
        ("gear", "إعدادات المخازن", "Store settings", "warehousing:warehousing_settings"),
        ("box", "أشكال الخامات", "Material forms", "warehousing:material_forms_settings"),
        ("wrench", "إعدادات قطع الغيار", "Spare parts settings", "warehousing:spare_parts_settings"),
        ("box", "إعدادات التعبئة", "Packaging settings", "warehousing:packaging_settings"),
        ("box", "إعدادات المنتج", "Final product settings", "warehousing:final_products_settings"),
        ("clipboard", "قواعد العينات", "Sampling rules", "factory:sampling_rules"),
    ]),
    ("users", "المستخدمون", "Users", [
        ("lock", "المستخدمون", "Users", "admin:auth_user_changelist"),
        ("users", "المجموعات", "Groups", "admin:auth_group_changelist"),
        ("key", "الأذونات", "Permissions", "admin:app_list", ["custom_permissions"]),
        ("briefcase", "الأدوار", "Roles", "admin:plants_role_changelist"),
    ]),
    ("maintenance", "الصيانة", "Maintenance", [
        ("wrench", "قطع الغيار", "Spare parts", "warehousing:spare_parts"),
        ("wrench", "بيانات قطع الغيار", "Spare parts data", "warehousing:spare_parts_data"),
        ("gear", "إعدادات قطع الغيار", "Spare parts settings", "warehousing:spare_parts_settings"),
    ]),
]


@register.simple_tag(name="home_tiles")
def home_tiles():
    """مجموعات المربعات: كل شاشة في مربع، والاسم جواه."""
    from django.urls import NoReverseMatch, reverse

    arabic = get_language() == "ar"
    groups = []
    for key, ar_name, en_name, items in HOME_TILES:
        tiles = []
        for item in items:
            icon, ar_label, en_label, url_name = item[:4]
            args = item[4] if len(item) > 4 else []
            try:
                url = reverse(url_name, args=args)
            except NoReverseMatch:
                continue
            tiles.append({
                "icon": icon,
                "label": ar_label if arabic else en_label,
                "alt": en_label if arabic else ar_label,
                "url": url,
            })
        if tiles:
            groups.append({
                "key": key,
                "name": ar_name if arabic else en_name,
                "tiles": tiles,
                "count": len(tiles),
            })
    return groups


@register.simple_tag(name="home_cards")
def home_cards():
    """Module cards for the admin home, labels resolved for the active language."""
    arabic = get_language() == "ar"
    cards = []
    for key, ar_name, en_name, ar_desc, en_desc, url, icon, soon in HOME_CARDS:
        cards.append({
            "key": key,
            "primary": key in HOME_PRIMARY,
            "name": ar_name if arabic else en_name,
            "alt": en_name if arabic else ar_name,
            "desc": ar_desc if arabic else en_desc,
            "url": _card_url(url),
            "icon": icon,
            "soon": soon,
        })
    return cards


@register.filter(name="num")
def num(value, digits=1):
    """Plain number with a dot decimal separator, whatever the active locale."""
    if value in (None, ""):
        return ""
    try:
        return ("%." + str(int(digits)) + "f") % float(value)
    except (TypeError, ValueError):
        return value


@register.filter(name="plant_entries")
def plant_entries(models):
    """Sidebar: the per-plant entries of an app, nested under one heading."""
    return [m for m in models if m.get("object_name") == "Plant"]


@register.filter(name="non_plant_entries")
def non_plant_entries(models):
    return [m for m in models if m.get("object_name") != "Plant"]

PROD_EN = {
"المصنع يستلم الخام المصروف له، يسجّل التفاعل، ثم المنتج النهائي، ثم التعبئة": "The plant receives the raw material issued to it, records the reaction, then the finished product, then packing",
"أطنان لكل درجة": "Tons per grade",
"أطنان لكل نوع تعبئة": "Tons per packing type",
"استلام المصنع": "Plant receipt",
"استلام صرف جديد": "Receive a new issue",
"استلام وفتح دفعة": "Receive and open a batch",
"الإنتاج": "Production",
"الاختبار": "Test",
"التحليل": "Analysis",
"التعبئة": "Packing",
"التنك": "Tank",
"الحالة": "State",
"الخامة": "Material",
"الدرجة": "Grade",
"الدرجة الموحّدة": "Unified grade",
"الدفعة": "Batch",
"الدفعة والقراءة": "Batch and reading",
"الرئيسية": "Home",
"الصرف": "Issue",
"الكمية (طن)": "Quantity (tons)",
"الكمية المستلمة (طن)": "Received quantity (tons)",
"المرحلة": "Stage",
"المنتج": "Product",
"المنتج (طن)": "Product (tons)",
"المنتج النهائي": "Finished product",
"المنتج من السيلو بوزنه وبدرجته الموحّدة، بعد قراءة التفاعل.": "The product from the silo with its weight and unified grade, after the reaction reading.",
"النتيجة": "Result",
"الوحدة": "Unit",
"الوزن (طن)": "Weight (tons)",
"بيانات الإنتاج": "Production data",
"تاريخ الاستلام": "Received at",
"تسجيل التعبئة": "Record packing",
"تسجيل المنتج": "Record the product",
"تسجيل المنتج النهائي": "Record the finished product",
"تعذر الاتصال": "Could not connect",
"جاهزة": "Ready",
"جاهزة للتسجيل": "Ready to record",
"جاهزة للتعبئة": "Ready for packing",
"جاهزة للقراءة": "Ready for the reading",
"حفظ القراءة": "Save the reading",
"دفعات": "Batches",
"دفعة": "batch",
"رجوع": "Back",
"طن": "tons",
"عدد الشكاير": "Bags",
"قراءات": "Readings",
"قراءة التفاعل": "Reaction reading",
"قراءة على التنك لكل دفعة استلمها المصنع، بنتائج اختبارات التفاعل.": "A reading on the tank for every batch the plant received, with the reaction test results.",
"كل دفعة بتاريخها وكميتها ودرجتها وتعبئتها، وتحليلها فوق الجدول": "Every batch with its date, quantity, grade and packing, with the analysis above the table",
"كود الطن": "Ton code",
"لا تملك صلاحية هذه المرحلة من الإنتاج. راجع مشرف المصنع لإسناد دورك.": "You do not have permission for this production stage. Ask the plant supervisor to assign your role.",
"لا توجد تعبئة مسجلة بعد.": "No packing recorded yet.",
"لا توجد درجات مسجلة بعد.": "No grades recorded yet.",
"لا توجد دفعات إنتاج بعد.": "No production batches yet.",
"لا توجد دفعات بعد.": "No batches yet.",
"لا توجد دفعات في الطريق الآن.": "No batches on the way right now.",
"لا يوجد مصنع مسجّل بعد. أضف مصنعًا أولًا من المصانع.": "No plant recorded yet. Add a plant first.",
"مراحل الإنتاج": "Production stages",
"معبأ": "Packed",
"معبأ (طن)": "Packed (tons)",
"مكان التعبئة": "Packing location",
"ملاحظات": "Notes",
"منتج نهائي": "Finished product",
"نتائج التفاعل": "Reaction results",
"نوع التعبئة": "Packing type",
"نوع التعبئة ومكانها وعدد الشكاير والوزن، بعد تسجيل المنتج النهائي.": "The packing type, its location, the bag count and the weight, after the finished product is recorded.",
"يستلم الخام الذي صرفه المخزن للمصنع ويفتح به دفعة إنتاج.": "Receives the raw material the store issued to the plant and opens a production batch with it.",
"يسجّل قراءة التفاعل على التنك مع نتائج الاختبارات.": "Records the reaction reading on the tank with the test results.",
"يسجّل المنتج النهائي من السيلو بالوزن والدرجة الموحّدة.": "Records the finished product from the silo with its weight and unified grade.",
"يعبّئ المنتج ويسجّل نوع التعبئة ومكانها وعدد الشكاير والوزن.": "Packs the product and records the packing type, its location, the bag count and the weight.",
"— أضف أنواع التعبئة من إعدادات المصنع —": "— add packing types in the plant settings —",
"— بدون —": "— none —",
"أمين مخزن المصنع": "Plant storekeeper",
"التشغيل": "Operations",
"التفاعل": "Reaction",
"جاهز للاستلام": "Ready to receive",
"دفعات مفتوحة": "Open batches",
"جاهز للقراءة": "Ready for the reading",
"في انتظار الاستلام": "Waiting for receipt",
"جاهز للتسجيل": "Ready to record",
"في انتظار التفاعل": "Waiting for the reaction",
"جاهز للتعبئة": "Ready for packing",
"في انتظار المنتج": "Waiting for the product",
"استلام الخام": "Receive the raw material",
"رصيد المصنع من المادة الخام": "Raw material at the plant",
"صرف من المخزن": "Issued from the store",
"اتسجل في دفعات": "Recorded in batches",
"استُهلك في الإنتاج": "Consumed in production",
"الرصيد في المصنع": "At the plant",
"لا يوجد خام في المصنع. الصرف من المخزن يظهر هنا فور تسجيله.": "No raw material at the plant yet. An issue from the store shows here the moment it is recorded.",
"الإجمالي": "Total",
"حركة الخام": "Raw material movements",
"الحركة": "Movement",
"استهلاك الإنتاج": "Consumed by production",
"لا حركة خام على المصنع بعد.": "No raw material movement at the plant yet.",
"التاريخ": "Date",
"الأطنان": "Tons",
"المخزن": "Store"
}

# لوحات الإدارات ومقارنة المصانع
PROD_EN.update({
    "لوحات الإدارات": "Department dashboards",
    "كل إدارة وحدها: اللي مستني دورها عندها الآن، وأقدم السجلات اللي واقفة": "Each department on its own: what is waiting on it now, and the oldest records still standing",
    "افتح اللوحة": "Open the dashboard",
    "مقارنة المصانع": "Plant comparison",
    "نظرة عامة": "Overview",
    "السجل": "Record",
    "التفاصيل": "Details",
    "الحالة": "State",
    "مستني من": "Waiting since",
    "افتح": "Open",
    "كل الإدارات": "All departments",
    "أطنان مستلمة": "Tons received",
    "أطنان معبأة": "Tons packed",
    "مطابق": "Conform",
    "أطنان مشحونة": "Tons shipped",
    "لوطات": "Lots",
    "عبوات": "Bags",
    "عينات": "Samples",
    "قرارات": "Decisions",
    "مرفوض": "Rejected",
    "شحنات": "Shipments",
    "خارج السماحية": "Out of tolerance",
    "النسبة من أكبر مصنع": "Share of the largest plant",
    "لا توجد مصانع.": "No plants.",
    "آخر ٣٠ يوم: نفس الأرقام لكل مصنع — الوارد، الإنتاج، الجودة، والشحن": "Last 30 days: the same numbers for every plant — received, produced, quality and shipping",
    "إنت اللي دخلت نتيجة التحليل دي. القاعدة إن اللي يدخل النتيجة ما يعتمدش القرار لوحده — القرار هنا يتسجّل من مستخدم تاني في مراقبة الجودة.": "You entered this sample's results. The person who enters results cannot approve the decision alone — another user in Quality Control records this decision.",
    "إعادة تعبئة / تغيير درجة": "Repack / grade change",
    "التغيير بيتسجل بالحالة القديمة والجديدة والسبب — الباتش بيوري سجله تحت. الباتش المتخصّص لطلبية ما بيتغيرش قبل فك التخصيص.": "The change is recorded with the old state, the new state and the reason, and the batch shows its history below. An allocated batch cannot change before the allocation is released.",
    "الباتش": "Batch",
    "التعبئة الجديدة": "New packing type",
    "بدون تغيير": "No change",
    "الدرجة الجديدة": "New grade",
    "الكمية (طن)": "Quantity (t)",
    "السبب": "Reason",
    "سجّل التغيير": "Record the change",
    "التغيير": "Change",
    "التعبئة": "Packing",
    "الدرجة": "Grade",
    "الكمية": "Quantity",
    "مين": "Who",
    "امتى": "When",
    "مفيش إعادة تعبئة أو تغيير درجة على أي باتش.": "No repack or grade change on any batch.",
    "اختر الباتش أولًا": "Choose the batch first",
})


@register.simple_tag(name="t")
def t(value):
    """يرجّع النص الإنجليزي المقابل لو الواجهة إنجليزية، وإلا النص العربي كما هو."""
    if get_language() == "ar":
        return value
    return PROD_EN.get(str(value), str(value))


# ---------------------------------------------------------------- app rail (2026-12 shell)
# The rail is the primary navigation of the new shell: one entry per working area,
# each opening a panel that lists the real screens of that area. Every model the
# user can reach keeps its own link, so nothing is lost by the narrow rail.
RAIL_GROUPS = [
    ("plants", {"ar": "المصانع", "en": "Plants"}, "factory",
     ["plants", "factory", "finished_products", "raw_materials", "packaging", "spare_parts"]),
    ("lab", {"ar": "التحاليل", "en": "Analysis"}, "flask",
     ["lab", "quality_control", "shared_definitions"]),
    ("reports", {"ar": "التقارير", "en": "Reports"}, "chart",
     ["analytics", "orders"]),
    ("settings", {"ar": "الإعدادات", "en": "Settings"}, "gear",
     ["user_account", "auth", "custom_permissions", "employees", "hr", "it"]),
]
RAIL_APP_SECTION = {
    "raw_materials": {"ar": "المخازن — المواد الخام", "en": "Stores — raw materials"},
    "packaging": {"ar": "المخازن — مواد التعبئة", "en": "Stores — packaging"},
    "spare_parts": {"ar": "المخازن — قطع الغيار", "en": "Stores — spare parts"},
    "factory": {"ar": "الإنتاج", "en": "Production"},
    "finished_products": {"ar": "المنتجات النهائية", "en": "Finished products"},
    "plants": {"ar": "المصانع والهيكل التنظيمي", "en": "Plants and organisation"},
    "auth": {"ar": "المستخدمون والصلاحيات", "en": "Users and permissions"},
    "analytics": {"ar": "لوحات التقارير", "en": "Report dashboards"},
}


@register.simple_tag(name="rail_groups")
def rail_groups(available_apps, path):
    """Rail entries + their panels, built from the apps the user may open."""
    arabic = get_language() == "ar"
    apps = {a["app_label"]: a for a in (available_apps or [])}
    groups = []
    for key, labels, icon, app_labels in RAIL_GROUPS:
        sections, active = [], False
        for label in app_labels:
            app = apps.get(label)
            if not app:
                continue
            links = []
            for model in app.get("models", []):
                url = model.get("admin_url")
                if not url:
                    continue
                links.append({
                    "name": model["name"] if not arabic else AR.get(model["name"], model["name"]),
                    "url": url,
                    "active": path.startswith(url),
                })
                if path.startswith(url):
                    active = True
            if not links:
                continue
            name = RAIL_APP_SECTION.get(label)
            if name:
                name = name["ar" if arabic else "en"]
            else:
                name = app["name"]
                name = AR.get(name, name.replace("_", " ")) if arabic else name.replace("_", " ")
            sections.append({"name": name, "models": links})
        if key == "reports" and not sections:
            continue
        if key == "settings":
            try:
                from django.urls import reverse as _rev

                sections.append({
                    "name": "منطقة الخطر" if arabic else "Danger zone",
                    "models": [{
                        "name": "تصفير النظام" if arabic else "Reset the system",
                        "url": _rev("system_reset"),
                        "active": path.startswith(_rev("system_reset")),
                    }],
                })
            except Exception:
                pass
        if key == "reports":
            extra = []
            for label, url_name in (
                ("لوحات الإدارات", "analytics:departments"),
                ("مقارنة المصانع", "analytics:cross_plant"),
                ("نظرة عامة", "analytics:dashboard"),
                ("تقارير الإنتاج", "analytics:production"),
                ("تقارير المخزون", "analytics:stock"),
                ("تقارير الجودة", "analytics:quality"),
                ("ضبط العملية (SPC)", "analytics:spc"),
            ):
                try:
                    from django.urls import reverse
                    extra.append({
                        "name": label if arabic else {
                            "لوحات الإدارات": "Department dashboards",
                        "مقارنة المصانع": "Plant comparison",
                        "نظرة عامة": "Overview",
                            "تقارير الإنتاج": "Production reports",
                            "تقارير المخزون": "Stock reports",
                            "تقارير الجودة": "Quality reports",
                            "ضبط العملية (SPC)": "Process control (SPC)",
                        }[label],
                        "url": reverse(url_name),
                        "active": path == reverse(url_name),
                    })
                except Exception:
                    pass
            if extra:
                sections.insert(0, {"name": "لوحات التقارير" if arabic else "Report dashboards", "models": extra})
                if any(x["active"] for x in extra):
                    active = True
        groups.append({
            "key": key,
            "label": labels["ar" if arabic else "en"],
            "icon": icon,
            "sections": sections,
            "active": active,
        })
    return groups


@register.simple_tag(name="home_stats")
def home_stats():
    """The four headline numbers on the home page, read live from the database."""
    from django.db.models import Sum
    from lab.models import Sample
    from plants.models import Plant
    from quality_control.models import QualityDecision
    from factory.models.production import PackingRecord

    arabic = get_language() == "ar"
    done = Sample.objects.filter(
        status__in=["results_entered", "ready_for_decision", "decided"]
    ).count()
    plants = Plant.objects.count()
    total_decisions = QualityDecision.objects.count()
    accepted = QualityDecision.objects.filter(
        final_decision__in=["conform", "conform_with_deduction"]
    ).count()
    if total_decisions:
        quality = "%.1f%%" % (accepted * 100.0 / total_decisions)
    else:
        quality = "—"
    packed = PackingRecord.objects.aggregate(total=Sum("weight_tons"))["total"] or 0
    tons = "{:,.0f}".format(float(packed))

    return [
        {"key": "analyses", "tone": "green", "icon": "flask", "value": "{:,}".format(done),
         "label": "التحاليل المكتملة" if arabic else "Completed analyses"},
        {"key": "plants", "tone": "blue", "icon": "factory", "value": "{:,}".format(plants),
         "label": "المصانع" if arabic else "Plants"},
        {"key": "quality", "tone": "amber", "icon": "chart", "value": quality,
         "label": "معدل الجودة" if arabic else "Quality rate"},
        {"key": "tons", "tone": "solid", "icon": "check", "value": tons,
         "label": "إجمالي الإنتاج (طن)" if arabic else "Total production (tons)"},
    ]


@register.simple_tag(name="pending_decisions")
def pending_decisions():
    """Bell badge: samples waiting for a quality decision."""
    from lab.models import Sample
    return Sample.objects.filter(status="ready_for_decision").count()


@register.simple_tag(name="user_role")
def user_role(user):
    """The job title shown under the name in the top bar."""
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    try:
        position = user.profile.org_position
    except Exception:
        position = None
    if position and getattr(position, "role", None):
        return str(position.role.role_name)
    try:
        group = user.groups.first()
    except Exception:
        group = None
    if group:
        return group.name
    return "مستخدم" if get_language() == "ar" else "User"


APP_ICONS = {
    "plants": "factory", "factory": "wrench", "lab": "flask", "warehousing": "warehouse",
    "quality_control": "shield", "hr": "users", "it": "monitor", "orders": "cart",
    "definitions": "sliders", "approvals": "check", "reports": "chart", "auth": "lock",
    "admin": "gear", "companies": "building", "org": "building", "lifecycle": "briefcase",
    "packing": "box", "production": "lines",
}


@register.filter
def app_icon(label):
    """Icon key for an admin app label, for the sidebar tree."""
    return APP_ICONS.get((label or "").lower(), "box")


@register.simple_tag(name="home_analysis")
def home_analysis():
    """تحليل البيانات على الرئيسية: الإنتاج والمبيعات والمخزون والجودة، آخر 30 يوم."""
    from decimal import Decimal

    from django.db.models import Sum
    from django.utils import timezone

    from factory.models import PackingRecord, ProductionBatch, QualityBatch, Ton
    from lab.models import Sample
    from orders.models import SalesOrder, Shipment
    from quality_control.models import NonConformanceReport, QualityDecision
    from warehousing.raw_materials.models import MaterialStorage, RawMaterialDelivery

    arabic = get_language() == "ar"
    since = timezone.now() - timezone.timedelta(days=30)

    def n(v, d=1):
        if v in (None, ""):
            return "0"
        return ("%." + str(d) + "f") % float(v)

    produced = Ton.objects.filter(production_date__gte=since.date()).aggregate(t=Sum("weight"))["t"] or Decimal("0")
    lots = ProductionBatch.objects.filter(received_at__gte=since).count()
    packed = PackingRecord.objects.filter(packed_at__gte=since).aggregate(t=Sum("weight_tons"))["t"] or Decimal("0")
    batches = QualityBatch.objects.filter(created_at__gte=since).count()

    orders = SalesOrder.objects.filter(created_at__gte=since)
    shipped = Shipment.objects.filter(status=Shipment.STATUS_LOCKED, created_at__gte=since).aggregate(t=Sum("actual_tons"))["t"] or Decimal("0")

    stock = Decimal("0")
    for st in MaterialStorage.objects.all():
        stock += st.current_balance or Decimal("0")
    deliveries = RawMaterialDelivery.objects.filter(arrived_at__gte=since).count()

    samples = Sample.objects.filter(created_at__gte=since).count()
    decisions = QualityDecision.objects.filter(sample__created_at__gte=since)
    decided = decisions.count()
    conform = decisions.filter(final_decision=QualityDecision.DECISION_CONFORM).count()
    ncr_open = NonConformanceReport.objects.filter(closed_at__isnull=True).count()

    cards = [
        {"key": "production", "label": "الإنتاج" if arabic else "Production",
         "value": n(produced, 3), "unit": "طن" if arabic else "t",
         "hint": (f"{lots} لوط · {n(packed,3)} طن معبّأ" if arabic else f"{lots} lots · {n(packed,3)} t packed")},
        {"key": "sales", "label": "المبيعات" if arabic else "Sales",
         "value": str(orders.count()), "unit": "طلبية" if arabic else "orders",
         "hint": (f"{n(shipped,3)} طن مشحونة" if arabic else f"{n(shipped,3)} t shipped")},
        {"key": "stock", "label": "المخزون" if arabic else "Inventory",
         "value": n(stock, 3), "unit": "طن" if arabic else "t",
         "hint": (f"{deliveries} شحنة واردة ٣٠ يوم" if arabic else f"{deliveries} deliveries in 30 days")},
        {"key": "quality", "label": "الجودة" if arabic else "Quality",
         "value": (n(conform * 100 / decided, 1) + "%") if decided else "—",
         "hint": (f"{samples} عينة · {ncr_open} NCR مفتوح" if arabic else f"{samples} samples · {ncr_open} open NCR")},
    ]

    # شرائط: أطنان مسجّلة لكل مصنع (أكبر ٦)
    from plants.models import Plant

    rows = []
    for plant in Plant.objects.all().order_by("plant_name"):
        t = Ton.objects.filter(plant=plant, production_date__gte=since.date()).aggregate(s=Sum("weight"))["s"] or Decimal("0")
        rows.append({"plant": plant.plant_name, "tons": t})
    rows.sort(key=lambda r: float(r["tons"]), reverse=True)
    top = [r for r in rows if float(r["tons"]) > 0][:6]
    peak = max([float(r["tons"]) for r in top] or [0])
    for r in top:
        r["pct"] = (float(r["tons"]) * 100 / peak) if peak else 0

    return {"cards": cards, "bars": top, "days": 30}


@register.simple_tag(name="home_sections")
def home_sections():
    """الأقسام ككروت كبيرة — زي شبكة التطبيقات: كل قسم في مربع، وجواه شاشاته."""
    from django.urls import reverse

    arabic = get_language() == "ar"
    out = []
    for key, ar_name, en_name, items in HOME_TILES:
        out.append({
            "key": key,
            "name": ar_name if arabic else en_name,
            "count": len(items),
            "url": reverse("core:section", args=[key]),
        })
    return out


@register.simple_tag(name="home_section_tiles")
def home_section_tiles(key):
    """شاشات قسم واحد."""
    from django.urls import NoReverseMatch, reverse

    arabic = get_language() == "ar"
    for group_key, ar_name, en_name, items in HOME_TILES:
        if group_key != key:
            continue
        tiles = []
        for item in items:
            icon, ar_label, en_label, url_name = item[:4]
            args = item[4] if len(item) > 4 else []
            try:
                url = reverse(url_name, args=args)
            except NoReverseMatch:
                continue
            tiles.append({
                "icon": icon,
                "label": ar_label if arabic else en_label,
                "alt": en_label if arabic else ar_label,
                "url": url,
            })
        return {"key": group_key, "name": ar_name if arabic else en_name, "tiles": tiles}
    return None
