"""المعمل and مراقبة الجودة are two departments, so they are two roles.

Splits the old "المعمل والجودة" group into two, and moves the store's two
actions onto their own permissions (receive_stock, issue_stock) so receiving
and issuing can be held by different people. Idempotent: it adds and removes by
name and can be re-run.
"""

from django.db import migrations

LAB = "المعمل"
QC = "مراقبة الجودة"
OLD = "المعمل والجودة"
STORAGE = "الاستلام والتخزين"
PLANT = "الصرف للمصنع"
OVERSEER = "مشرف المخازن"


def split_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")

    ct, _ = ContentType.objects.get_or_create(app_label="raw_materials", model="inventorytransaction")
    for codename, name in (("receive_stock", "Can receive stock into the warehouse"),
                           ("issue_stock", "Can issue stock to a plant")):
        Permission.objects.get_or_create(
            content_type=ct, codename=codename, defaults={"name": name}
        )

    def perms(*codenames):
        return Permission.objects.filter(
            content_type__app_label="raw_materials", codename__in=codenames
        )

    lab, _ = Group.objects.get_or_create(name=LAB)
    lab.permissions.add(*perms(
        "add_rawmaterialsample", "view_rawmaterialsample",
        "add_rawmaterialanalysis", "view_rawmaterialanalysis",
        "view_materialtest", "view_materialspecification",
    ))

    qc, _ = Group.objects.get_or_create(name=QC)
    qc.permissions.add(*perms(
        "change_rawmaterialdelivery", "view_rawmaterialdelivery",
        "view_rawmaterialsample", "view_rawmaterialanalysis",
        "view_materialtest", "view_materialspecification",
    ))

    storage, _ = Group.objects.get_or_create(name=STORAGE)
    storage.permissions.set(perms("receive_stock", "view_materialstorage"))

    plant, _ = Group.objects.get_or_create(name=PLANT)
    plant.permissions.set(perms("issue_stock", "view_inventorytransaction", "view_materialstorage"))

    overseer, _ = Group.objects.get_or_create(name=OVERSEER)
    overseer.permissions.set(perms(
        "add_rawmaterialdelivery", "view_rawmaterialdelivery",
        "add_rawmaterialsample", "view_rawmaterialsample",
        "add_rawmaterialanalysis", "view_rawmaterialanalysis",
        "change_rawmaterialdelivery", "view_materialtest", "view_materialspecification",
        "receive_stock", "issue_stock", "view_materialstorage", "view_inventorytransaction",
    ))

    Group.objects.filter(name=OLD).delete()


def restore_roles(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[LAB, QC]).delete()
    Group.objects.get_or_create(name=OLD)


class Migration(migrations.Migration):
    dependencies = [
        ("raw_materials", "0007_alter_inventorytransaction_options"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [migrations.RunPython(split_roles, restore_roles)]
