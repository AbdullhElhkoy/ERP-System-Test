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
    "Org positions": "الوظائف التنظيمية", "Roles": "الأدوار", "Quality decisions": "قرارات الجودة",
    "Quality grades": "درجات الجودة", "Raw Materials": "المواد الخام", "Spare Parts": "قطع الغيار",
    "Final Products": "المنتجات النهائية", "Packaging Materials": "مواد التعبئة والتغليف",
    "New Factory": "مصنع جديد", "Site administration": "إدارة الموقع", "Overview": "نظرة عامة", "Show counts": "إظهار الأعداد", "Authentication and Authorization": "المصادقة والتفويض",
}


@register.filter(name="ar")
def ar(value):
    if get_language() != "ar":
        return value
    text = str(value)
    if text.startswith("+ "):
        return AR.get(text[2:], text[2:])
    return AR.get(text, value)
