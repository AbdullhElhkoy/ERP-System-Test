from django.db import migrations

SEEDED_CODES = ["QC_ECOPHOS", "QC_SOP", "EXEC"]


def forwards(apps, schema_editor):
    """إزالة الإدارات الثلاثة التي زرعها 0002 — قرار صاحب المصنع بحذفها."""
    Department = apps.get_model("plants", "Department")
    OrgPosition = apps.get_model("plants", "OrgPosition")
    DepartmentPlantScope = apps.get_model("plants", "DepartmentPlantScope")
    OrgPositionDepartmentScope = apps.get_model("plants", "OrgPositionDepartmentScope")

    departments = Department.objects.filter(department_code__in=SEEDED_CODES)
    ids = list(departments.values_list("department_id", flat=True))
    if not ids:
        return
    OrgPositionDepartmentScope.objects.filter(department_id__in=ids).delete()
    DepartmentPlantScope.objects.filter(department_id__in=ids).delete()
    OrgPosition.objects.filter(department_id__in=ids).delete()
    Department.objects.filter(department_id__in=ids).update(parent_department=None)
    Department.objects.filter(department_id__in=ids).delete()


def backwards(apps, schema_editor):
    Department = apps.get_model("plants", "Department")
    for code, name in (("QC_ECOPHOS", "QC ECOPHOS"), ("QC_SOP", "QC SOP"), ("EXEC", "Executive Office")):
        Department.objects.get_or_create(department_code=code, defaults={"department_name": name})


class Migration(migrations.Migration):
    dependencies = [("plants", "0008_align_legacy_columns")]
    operations = [migrations.RunPython(forwards, backwards)]
