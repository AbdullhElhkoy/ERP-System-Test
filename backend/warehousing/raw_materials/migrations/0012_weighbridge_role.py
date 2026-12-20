"""A role for الميزان, the weighbridge department under warehouse administration."""

from django.db import migrations

ROLE = "الميزان"
OVERSEER = "مشرف المخازن"


def create_role(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    ct, _ = ContentType.objects.get_or_create(app_label="raw_materials", model="weighbridgeticket")
    for codename, name in (
        ("add_weighbridgeticket", "Can add weighbridge ticket"),
        ("view_weighbridgeticket", "Can view weighbridge ticket"),
        ("change_weighbridgeticket", "Can change weighbridge ticket"),
    ):
        Permission.objects.get_or_create(content_type=ct, codename=codename, defaults={"name": name})

    perms = Permission.objects.filter(
        content_type__app_label="raw_materials",
        codename__in=["add_weighbridgeticket", "view_weighbridgeticket", "change_weighbridgeticket", "view_material"],
    )
    group, _ = Group.objects.get_or_create(name=ROLE)
    group.permissions.add(*perms)

    overseer, _ = Group.objects.get_or_create(name=OVERSEER)
    overseer.permissions.add(*perms)


def drop_role(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name=ROLE).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("raw_materials", "0011_weighbridgeticket"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(create_role, drop_role)]
