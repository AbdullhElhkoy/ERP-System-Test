"""كود العينة بقى رقم بس: «12» بدل «12C».

الشيت بيتكتب فيه رقم الدورة لوحده، فالحرف C اللي كان ملزوق في الكود بيتشال
من الأكواد المحفوظة قبل كده، ومعاه باتش التعبئة اللي اتخزن بنفس الشكل.
"""

from django.db import migrations


def strip_c(apps, schema_editor):
    SampleGroup = apps.get_model("dcp", "SampleGroup")
    SackGroup = apps.get_model("dcp", "SackGroup")
    for group in SampleGroup.objects.exclude(code="").only("id", "code"):
        if group.code.endswith("C") or group.code.endswith("c"):
            SampleGroup.objects.filter(pk=group.pk).update(code=group.code[:-1])
    for sack in SackGroup.objects.exclude(packing_batch="").only("id", "packing_batch"):
        if sack.packing_batch.endswith("C") or sack.packing_batch.endswith("c"):
            SackGroup.objects.filter(pk=sack.pk).update(
                packing_batch=sack.packing_batch[:-1]
            )


def put_c_back(apps, schema_editor):
    """الرجوع مش مطلوب: الكود القديم مش بيتستعاد تلقائياً."""


class Migration(migrations.Migration):

    dependencies = [("dcp", "0015_bag_open_note")]

    operations = [migrations.RunPython(strip_c, put_c_back)]
