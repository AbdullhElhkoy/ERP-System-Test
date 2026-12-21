from django.db import migrations


PHYSICAL = ("IM", "OVER", "COLOR")
MANAGER_GROUP = "DCP - رئيس قسم"


def seed(apps, schema_editor):
    Reason = apps.get_model("dcp", "Reason")
    for code in PHYSICAL:
        Reason.objects.get_or_create(kind="PHYS", code=code, defaults={"label": "", "is_active": True})

    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name=MANAGER_GROUP)


def unseed(apps, schema_editor):
    Reason = apps.get_model("dcp", "Reason")
    Reason.objects.filter(kind="PHYS", code__in=PHYSICAL).delete()
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name=MANAGER_GROUP).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(seed, unseed)]
