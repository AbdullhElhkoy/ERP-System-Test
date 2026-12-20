from django.db import migrations

GROUPS = [
    ("استلام المصنع", [("plant_receipt", "Can receive issued material at the plant")]),
    ("التفاعل", [("record_reaction", "Can record reaction readings")]),
    ("المنتج النهائي", [("record_product", "Can record the finished product")]),
    ("التعبئة", [("record_packing", "Can record the packing step")]),
]


def forwards(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    batch_ct, _ = ContentType.objects.get_or_create(app_label="factory", model="productionbatch")
    for group_name, perms in GROUPS:
        group, _ = Group.objects.get_or_create(name=group_name)
        for codename, name in perms:
            perm, _ = Permission.objects.get_or_create(
                content_type=batch_ct, codename=codename, defaults={"name": name}
            )
            group.permissions.add(perm)


def backwards(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[name for name, _ in GROUPS]).delete()


class Migration(migrations.Migration):
    dependencies = [("factory", "0030_production_stage_groups")]
    operations = [migrations.RunPython(forwards, backwards)]
