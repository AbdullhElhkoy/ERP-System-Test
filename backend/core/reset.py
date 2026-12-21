"""تصفير النظام: يمسح المصانع وكل اللي معلّق عليها، ويسيب المستخدمين والصلاحيات والهيكل.

الترتيب مهم: الأبناء قبل الآباء، والمصانع آخر حاجة، لأن علاقات كتير عليها PROTECT.
الصفوف اللي بتتشال هنا هي اللي بتفضّل المصانع من الحذف؛ لو صنف ناقص، الحذف هيرفض
والقائمة دي هي المكان اللي يتزود فيه.
"""

import functools

from django.apps import apps
from django.db import connection, transaction

from plants.tenancy import all_companies_scope


def _every_company(fn):
    """التصفير بيشوف كل الشركات، مش الشركة الشغالة بس."""

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with all_companies_scope():
            return fn(*args, **kwargs)

    return wrapper


def _m(spec):
    """'app_label.Model' → موديل حقيقي، وبيرمي لو الاسم غلط."""
    app_label, model_name = spec.split(".")
    return apps.get_model(app_label, model_name)


# (الاسم بالعربي، الاسم بالإنجليزي، [موديلات]) — بالترتيب اللي بيتشال بيه
WIPE_STEPS = [
    ("الشحنات والتحميل", "Shipments and loading", [
        "orders.Shipment",
    ]),
    ("تخصيص الباتشات للطلبيات", "Batch allocation to orders", [
        "orders.OrderBatchAllocation",
    ]),
    ("تخصيص الطلبيات للمصانع وسجلها", "Plant allocation and its log", [
        "orders.OrderPlantAllocationChangeLog",
        "orders.OrderPlantAllocation",
        "orders.OrderMovement",
    ]),
    ("الطلبيات وبنودها", "Sales and export orders", [
        "orders.SalesOrderLine",
        "orders.SalesOrder",
    ]),
    ("قرارات الجودة وعدم المطابقة", "Quality decisions and NCR", [
        "quality_control.NonConformanceReport",
        "quality_control.QualityDecision",
        "quality_control.ProductPhysicalTest",
    ]),
    ("العينات وتحاليلها", "Samples and analyses", [
        "lab.SampleTestResult",
        "lab.SampleRequiredTest",
        "lab.SampleGroup",
        "lab.Sample",
    ]),
    ("الباتشات واللوطات والإنتاج", "Batches, lots and production", [
        "factory.RepackRecord",
        "factory.QualityBatch",
        "factory.PackingRecord",
        "factory.ProductionBatch",
        "factory.SamplingRule",
    ]),
    ("قراءات التفاعل والمنتج والدرجات", "Reaction, output and grades", [
        "factory.TonGradeAssignment",
        "factory.TonPhysicalResult",
        "factory.SampleChemicalResult",
        "factory.GradeReason",
        "factory.Ton",
        "factory.OutputAnalysisResult",
        "factory.OutputReading",
        "factory.OutputPointTest",
        "factory.OutputPoint",
        "factory.ProcessAnalysisResult",
        "factory.ProcessReading",
        "factory.ProcessStageTest",
        "factory.ProcessStage",
        "factory.TankSampleResult",
        "factory.TankSample",
        "factory.Tank",
        "factory.RepresentativeSample",
        "factory.QualityConformityResult",
        "factory.PackingEvent",
        "factory.PackingConversion",
        "factory.FloorStockMovement",
        "factory.FloorStockBalance",
        "factory.PlantLotSetting",
        "factory.RepresentativeGroupSize",
    ]),
    ("تعريفات المصنع (درجات، تعبئة، اختبارات، حدود)", "Plant definitions", [
        "factory.ConformityRule",
        "factory.TestDefinition",
        "factory.PackingType",
        "factory.PackingLocation",
        "factory.Grade",
    ]),
    ("المخزون والحركات", "Stock and movements", [
        "finished_products.StockLedger",
        "finished_products.StockBalance",
        "raw_materials.WeighbridgeTicket",
        "raw_materials.RawMaterialDelivery",
        "raw_materials.InventoryTransaction",
        "packaging.FactoryPackagingStock",
        "packaging.PackingOperation",
        "spare_parts.SparePartItem",
    ]),
    ("الإشعارات والصور والرسائل", "Notifications, photos and messages", [
        "core.NotificationRecipient",
        "core.Notification",
        "core.StagePhoto",
        "core.WorkMessage",
        "core.StageDepartment",
    ]),
    ("سجلات الموظفين والأصول المربوطة بمصانع", "HR and IT rows tied to plants", [
        "hr.Attendance",
        "hr.Leave",
        "hr.Contract",
        "hr.Discipline",
        "hr.Training",
        "hr.HREmployeeProfile",
        "it.ITAsset",
    ]),
    ("المصانع نفسها", "The plants", [
        "plants.Plant",
    ]),
]

def _reset_sequences():
    """عدّاد كل جدول من الجداول اللي اتشالت يرجع يبدأ من 1 (لو ليه sequence)."""
    done = []
    with connection.cursor() as cur:
        for _ar, _en, specs in WIPE_STEPS:
            for spec in specs:
                model = _m(spec)
                table = model._meta.db_table
                column = model._meta.pk.column
                cur.execute("SELECT pg_get_serial_sequence(%s, %s)", [table, column])
                row = cur.fetchone()
                seq = row[0] if row else None
                if not seq:
                    continue
                cur.execute("SELECT setval(%s, 1, false)", [seq])
                done.append(table)
    return done


@_every_company
def collect_counts():
    """كل صنف: كام صف هيتشال — للعرض قبل التنفيذ."""
    rows = []
    for ar, en, specs in WIPE_STEPS:
        items = []
        total = 0
        for spec in specs:
            model = _m(spec)
            n = model.objects.count()
            total += n
            items.append({"label": model._meta.verbose_name_plural or spec.split(".")[1], "count": n})
        rows.append({"ar": ar, "en": en, "items": items, "total": total})
    return rows


def total_rows(rows=None):
    rows = rows if rows is not None else collect_counts()
    return sum(r["total"] for r in rows)


@_every_company
@transaction.atomic
def run_reset(user, phrase):
    """المسح نفسه. بيرجع (العدّادات اللي اتشالت، الجداول اللي عدّادها اتصفّر)."""
    if phrase.strip() != CONFIRM_PHRASE:
        raise ValueError("عبارة التأكيد غير مطابقة")
    if not getattr(user, "is_superuser", False):
        raise PermissionError("التصفير للسوبر يوزر بس")

    before = collect_counts()
    removed = 0
    for _ar, _en, specs in WIPE_STEPS:
        for spec in specs:
            model = _m(spec)
            qs = model.objects.all()
            if model.__name__ == "OrgPosition":
                continue
            count = qs.count()
            if count:
                qs.delete()
                removed += count

    # الوظائف التنظيمية بتفضل، بس بلا مصنع، عشان الهيكل ما يتكسرش
    from plants.models import OrgPosition

    OrgPosition.objects.filter(plant__isnull=False).update(plant=None)

    sequences = _reset_sequences()
    return before, removed, sequences


CONFIRM_PHRASE = "تصفير النظام"
