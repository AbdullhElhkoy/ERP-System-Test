from django.db import migrations

GROUPS = [
    ("استلام المصنع", ["plant_receipt"]),
    ("التفاعل", ["record_reaction"]),
    ("المنتج النهائي", ["record_product"]),
    ("التعبئة", ["record_packing"]),
]


def forwards(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    ContentType = apps.get_model("contenttypes", "ContentType")
    batch_ct = ContentType.objects.filter(app_label="factory", model="productionbatch").first()
    if not batch_ct:
        return
    for group_name, codenames in GROUPS:
        group, _ = Group.objects.get_or_create(name=group_name)
        for codename in codenames:
            perm = Permission.objects.filter(content_type=batch_ct, codename=codename).first()
            if perm:
                group.permissions.add(perm)


def backwards(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[name for name, _ in GROUPS]).delete()


class Migration(migrations.Migration):
    dependencies = [("factory", "0029_productionbatch_packingrecord_outputreading_batch_and_more")]
    operations = [migrations.RunPython(forwards, backwards)]
