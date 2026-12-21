from django.db import migrations


def undot(apps, schema_editor):
    """أكواد R-C و W-C بتتكتب من غير نقطة: MC بدل M.C."""
    Bag = apps.get_model("dcp", "Bag")
    SampleGroup = apps.get_model("dcp", "SampleGroup")
    for model in (Bag, SampleGroup):
        for field in ("rc_codes", "wc_codes"):
            for row in model.objects.exclude(**{field: ""}).exclude(**{field: None}):
                value = getattr(row, field) or ""
                if "M.C" in value:
                    setattr(row, field, value.replace("M.C", "MC"))
                    row.save(update_fields=[field])


class Migration(migrations.Migration):
    dependencies = [("dcp", "0008_specsheet")]
    operations = [migrations.RunPython(undot, migrations.RunPython.noop)]
