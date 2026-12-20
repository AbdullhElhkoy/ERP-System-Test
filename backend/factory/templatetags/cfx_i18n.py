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
    "Sales orders": "أوامر البيع", "Sales price lists": "قوائم أسعار البيع", "Departments": "الأقسام",
    "Org positions": "الوظائف التنظيمية", "Roles": "الأدوار", "Quality decisions": "قرارات الجودة", "Product physical tests": "التحاليل الفيزيائية", "Tank": "تنك", "Tanks": "التناكات", "Tank samples": "عينات التناكات", "Tank sample results": "نتائج عينات التناكات", "Tank sample": "عينة تنك", "Tank sample result": "نتيجة عينة تنك", "Material form": "شكل خامة", "Material forms": "أشكال الخامات", "Product physical test": "تحليل فيزيائي",
    "Quality grades": "درجات الجودة", "Raw Materials": "المواد الخام", "Spare Parts": "قطع الغيار",
    "Final Products": "المنتجات النهائية", "Packaging Materials": "مواد التعبئة والتغليف",
    "New Factory": "مصنع جديد", "Waiting for": "في انتظار", "Settings": "الإعدادات", "Raw materials": "المواد الخام", "Stock": "المخزون", "What came in, what moved, and every quantity available now": "ما دخل، وما تحرك، وكل كمية متاحة الآن", "Suppliers by quality": "الموردون حسب الجودة", "Per supplier and material: rejected, accepted with a deduction, accepted without one": "لكل مورد وخامة: مرفوض، ومقبول بخصم، ومقبول بدون خصم", "Process stages": "مراحل العملية", "Stock sits in the store; only an issue carries the plant's name": "المخزون في المخزن، والصرف وحده يحمل اسم المصنع", "tons available": "طن متاحة", "Site administration": "إدارة الموقع", "Overview": "نظرة عامة", "Show counts": "إظهار الأعداد", "Authentication and Authorization": "المصادقة والتفويض",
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
    ("reports", "التقارير", "Reports", "تقارير شاملة وذكية",
     "Plant and warehouse reports", None, "chart", True),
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
