"""Roles for the four stages of the raw material flow.

Each stage is a Django group carrying the model permissions of that stage, so
access is managed with Django's own users, groups and permissions rather than a
scheme of our own. "مشرف المخازن" oversees all four. Safe to re-run: groups and
permissions are looked up by name and only added, never removed.
"""

from django.db import migrations

ROLE_PERMISSIONS = {
    "الأمن العام": [
        "add_rawmaterialdelivery",
        "view_rawmaterialdelivery",
    ],
    "المعمل والجودة": [
        "add_rawmaterialsample",
        "view_rawmaterialsample",
        "add_rawmaterialanalysis",
        "view_rawmaterialanalysis",
        "view_materialtest",
        "view_materialspecification",
    ],
    "الاستلام والتخزين": [
        "change_rawmaterialdelivery",
        "view_rawmaterialdelivery",
        "view_materialstorage",
        "add_inventorytransaction",
    ],
    "الصرف للمصنع": [
        "add_inventorytransaction",
        "view_inventorytransaction",
        "view_materialstorage",
    ],
}

OVERSEER = "مشرف المخازن"


def create_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")

    overseer, _ = Group.objects.get_or_create(name=OVERSEER)
    all_perms = set()

    for role, codenames in ROLE_PERMISSIONS.items():
        group, _ = Group.objects.get_or_create(name=role)
        perms = Permission.objects.filter(
            content_type__app_label="raw_materials", codename__in=codenames
        )
        group.permissions.add(*perms)
        all_perms.update(perms.values_list("pk", flat=True))

    if all_perms:
        overseer.permissions.add(*Permission.objects.filter(pk__in=all_perms))


def drop_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[*ROLE_PERMISSIONS.keys(), OVERSEER]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("raw_materials", "0005_clear_plant_on_receipts"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(create_roles, drop_roles)]
