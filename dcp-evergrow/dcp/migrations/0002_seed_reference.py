from django.db import migrations


PHYSICAL = ("IM", "OVER", "COLOR")


def seed(apps, schema_editor):
    Reason = apps.get_model("dcp", "Reason")
    for code in PHYSICAL:
        Reason.objects.get_or_create(
            kind="PHYS", code=code, defaults={"label": "", "is_active": True}
        )


def unseed(apps, schema_editor):
    Reason = apps.get_model("dcp", "Reason")
    Reason.objects.filter(kind="PHYS", code__in=PHYSICAL).delete()


class Migration(migrations.Migration):

    dependencies = [("dcp", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
