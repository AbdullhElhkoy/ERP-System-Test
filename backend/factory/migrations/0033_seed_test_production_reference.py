from django.db import migrations

STAGES = [("TEST-مرحلة التفاعل", 1), ("TEST-مرحلة النضج", 2)]
TESTS = [
    ("TEST-TEMP", "Temperature", "reaction", "°C"),
    ("TEST-P2O5", "P2O5 %", "reaction", "%"),
    ("TEST-DENSITY", "Density", "reaction", "g/cm3"),
]


def forwards(apps, schema_editor):
    """بيانات مرجعية تجريبية لمصنع TEST-DCP فقط، عشان يتّمشى مسار الإنتاج كامل."""
    Plant = apps.get_model("plants", "Plant")
    ProcessStage = apps.get_model("factory", "ProcessStage")
    TestDefinition = apps.get_model("factory", "TestDefinition")
    Grade = apps.get_model("factory", "Grade")
    PackingType = apps.get_model("factory", "PackingType")
    PackingLocation = apps.get_model("factory", "PackingLocation")

    plant = Plant.objects.filter(plant_name__iexact="TEST-DCP").first()
    if not plant:
        return

    for name, order in STAGES:
        ProcessStage.objects.get_or_create(plant=plant, name=name, defaults={"order": order, "is_active": True})

    for _code, name, scope, unit in TESTS:
        TestDefinition.objects.get_or_create(
            plant=plant, name=name,
            defaults={"category": "physical", "scopes": [scope], "unit": unit},
        )

    Grade.objects.get_or_create(plant=plant, code="TEST-G1", defaults={"grade_type": "primary", "is_active": True})
    PackingType.objects.get_or_create(plant=plant, name="TEST-شيكارة 50")
    PackingLocation.objects.get_or_create(plant=plant, name="TEST-صالة التعبئة")


def backwards(apps, schema_editor):
    Plant = apps.get_model("plants", "Plant")
    ProcessStage = apps.get_model("factory", "ProcessStage")
    TestDefinition = apps.get_model("factory", "TestDefinition")
    Grade = apps.get_model("factory", "Grade")
    PackingType = apps.get_model("factory", "PackingType")
    PackingLocation = apps.get_model("factory", "PackingLocation")

    plant = Plant.objects.filter(plant_name__iexact="TEST-DCP").first()
    if not plant:
        return
    ProcessStage.objects.filter(plant=plant, name__in=[n for n, _ in STAGES]).delete()
    TestDefinition.objects.filter(plant=plant, name__in=[n for _, n, _, _ in TESTS]).delete()
    Grade.objects.filter(plant=plant, code="TEST-G1").delete()
    PackingType.objects.filter(plant=plant, name="TEST-شيكارة 50").delete()
    PackingLocation.objects.filter(plant=plant, name="TEST-صالة التعبئة").delete()


class Migration(migrations.Migration):
    dependencies = [("factory", "0032_productionsection")]
    operations = [migrations.RunPython(forwards, backwards)]
