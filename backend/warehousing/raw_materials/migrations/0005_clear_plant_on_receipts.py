from django.db import migrations


def clear_plant_on_non_issue(apps, schema_editor):
    """Receipts and adjustments are warehouse-level: only issues keep a plant."""
    InventoryTransaction = apps.get_model("raw_materials", "InventoryTransaction")
    InventoryTransaction.objects.exclude(movement_type="out").update(plant=None)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("raw_materials", "0004_alter_materialstorage_options_and_more"),
    ]

    operations = [
        migrations.RunPython(clear_plant_on_non_issue, noop),
    ]
