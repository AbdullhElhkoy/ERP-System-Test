from django.db import migrations


def forwards(apps, schema_editor):
    """كل شحنة موجودة بالفعل عندها مورد وسيارة — يعني المخزن كتبها قبل كده."""
    RawMaterialDelivery = apps.get_model("raw_materials", "RawMaterialDelivery")
    RawMaterialDelivery.objects.filter(status="arrived").update(status="written")


def backwards(apps, schema_editor):
    RawMaterialDelivery = apps.get_model("raw_materials", "RawMaterialDelivery")
    RawMaterialDelivery.objects.filter(status="written").update(status="arrived")


class Migration(migrations.Migration):
    dependencies = [("raw_materials", "0014_rawmaterialdelivery_material_form_and_more")]
    operations = [migrations.RunPython(forwards, backwards)]
