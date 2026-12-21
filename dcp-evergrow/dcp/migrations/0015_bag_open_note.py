from django.db import migrations, models


def copy_group_notes(apps, schema_editor):
    """ملاحظات أخرى بقت على البجزة. أي ملاحظة كانت على العينة بتتنقل لبجزاتها
    مرة واحدة، عشان ما تختفيش من الشاشة."""
    SampleGroup = apps.get_model("dcp", "SampleGroup")
    Bag = apps.get_model("dcp", "Bag")
    for group in SampleGroup.objects.exclude(open_note="").exclude(open_note__isnull=True):
        Bag.objects.filter(group=group, open_note="").update(open_note=group.open_note)


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0014_bag_chemistry"),
    ]

    operations = [
        migrations.AddField(
            "bag", "open_note",
            models.TextField(blank=True, default="", help_text="ملاحظات أخرى على البجزة نفسها"),
        ),
        migrations.RunPython(copy_group_notes, migrations.RunPython.noop),
    ]
