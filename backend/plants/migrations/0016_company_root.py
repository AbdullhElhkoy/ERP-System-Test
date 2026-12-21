"""الشركة بقت جذر النظام: كل مصنع تابع لشركة، والشركة الأولانية بتتبني من
البيانات الموجودة نفسها قبل ما العمود يبقى إلزامي.

اللي بيحصل هنا:
1. لو فيه مصانع ومفيش شركة: نعمل شركة واحدة. اسمها من عمود الشركة النصي القديم
   لو موجود في الجدول، وإلا EVERGROW (الشركة اللي النظام شغال عليها).
2. كل مصنع/قطاع/مخزن مالوش شركة بيتحط تحت الشركة دي — مفيش صف بيضيع.
3. بعد كده عمود plants.company_id بيبقى NOT NULL: مفيش مصنع من غير شركة.

قاعدة فاضية (تثبيت جديد) = مفيش شركة، والنظام بيفتح على شاشة إنشاء الشركة.
"""

from django.db import migrations

DEFAULT_COMPANY_NAME = "EVERGROW"
DEFAULT_COMPANY_CODE = "EVERGROW"


def _legacy_company_name(cursor):
    """اسم الشركة من عمود نصي قديم على جدول المصانع، لو النسخة دي عندها واحد."""
    cursor.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'plants' AND column_name = 'company'"
    )
    if not cursor.fetchone():
        return ""
    cursor.execute(
        "SELECT company FROM plants WHERE company IS NOT NULL AND btrim(company) <> '' "
        "GROUP BY company ORDER BY count(*) DESC LIMIT 1"
    )
    row = cursor.fetchone()
    return (row[0] or "").strip() if row else ""


def _unique_code(Company, base):
    code = (base or DEFAULT_COMPANY_CODE).strip()[:20] or DEFAULT_COMPANY_CODE
    candidate = code
    n = 2
    while Company.objects.filter(code=candidate).exists():
        suffix = f"-{n}"
        candidate = code[: 20 - len(suffix)] + suffix
        n += 1
    return candidate


def forwards(apps, schema_editor):
    Company = apps.get_model("plants", "Company")
    Sector = apps.get_model("plants", "Sector")
    MaterialStorage = apps.get_model("raw_materials", "MaterialStorage")
    cursor = schema_editor.connection.cursor()

    cursor.execute("SELECT count(*) FROM plants")
    total_plants = cursor.fetchone()[0]

    company = Company.objects.order_by("pk").first()
    if company is None:
        if not total_plants:
            return
        name = _legacy_company_name(cursor) or DEFAULT_COMPANY_NAME
        company = Company.objects.create(
            code=_unique_code(Company, name if name != DEFAULT_COMPANY_NAME else DEFAULT_COMPANY_CODE),
            name=name[:150],
        )

    cursor.execute("UPDATE plants SET company_id = %s WHERE company_id IS NULL", [company.pk])
    Sector.objects.filter(company__isnull=True).update(company=company)
    MaterialStorage.objects.filter(company__isnull=True).update(company=company)


def backwards(apps, schema_editor):
    """رجوع: العمود يرجع يقبل NULL، والشركة اللي اتعملت بتفضل (مفيش صف بيتشال)."""
    pass


class Migration(migrations.Migration):

    # كل خطوة بتتكتب لوحدها: UPDATE المصانع بيسيب trigger events معلّقة،
    # و ALTER TABLE مش بيشتغل في نفس المعاملة اللي فيها الحدث ده.
    atomic = False

    dependencies = [
        ("plants", "0015_company_logo_mark_company_logo_wide"),
        ("raw_materials", "0020_rawmaterialdelivery_driver_name"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
        migrations.RunSQL(
            sql="ALTER TABLE plants ALTER COLUMN company_id SET NOT NULL;",
            reverse_sql="ALTER TABLE plants ALTER COLUMN company_id DROP NOT NULL;",
        ),
    ]
