from django.db import migrations


def forwards(apps, schema_editor):
    """الفوسفات له شكلان كما قالهما صاحب المصنع: مطحون ومجروش. لا نخترع أشكالًا لخامة أخرى."""
    Material = apps.get_model("raw_materials", "Material")
    MaterialForm = apps.get_model("raw_materials", "MaterialForm")
    for material in Material.objects.all():
        name = (material.material_name or "")
        code = (material.material_code or "")
        if "فوسفات" in name and not code.upper().startswith("TEST"):
            for form_name in ("مطحون", "مجروش"):
                MaterialForm.objects.get_or_create(material=material, name=form_name, defaults={"is_active": True})


def backwards(apps, schema_editor):
    MaterialForm = apps.get_model("raw_materials", "MaterialForm")
    MaterialForm.objects.filter(name__in=["مطحون", "مجروش"]).delete()


class Migration(migrations.Migration):
    dependencies = [("raw_materials", "0016_packingtype")]
    operations = [migrations.RunPython(forwards, backwards)]
