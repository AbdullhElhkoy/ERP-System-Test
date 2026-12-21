"""الدورة الحالية للمصنع 12C — المستخدم قال إنهم شغالين في 12C مش 1C."""

from django.db import migrations


def create_cycle_12(apps, schema_editor):
    Cycle = apps.get_model("dcp", "Cycle")
    Cycle.objects.get_or_create(number=12)


def remove_cycle_12(apps, schema_editor):
    Cycle = apps.get_model("dcp", "Cycle")
    Cycle.objects.filter(number=12, bags__isnull=True, groups__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0005_bag_color_mark_bag_im_mark_bag_over_mark_and_more"),
    ]

    operations = [
        migrations.RunPython(create_cycle_12, remove_cycle_12),
    ]
