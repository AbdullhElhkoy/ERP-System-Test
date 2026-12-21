from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("dcp", "0011_samplegroup_open_note"),
    ]

    operations = [
        migrations.CreateModel(
            name="NoteEdit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("edited_at", models.DateTimeField(auto_now_add=True)),
                ("old_value", models.CharField(blank=True, max_length=200)),
                ("new_value", models.CharField(max_length=200, blank=True)),
                ("group", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="note_edits", to="dcp.samplegroup")),
                ("edited_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="dcp_note_edits", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "تعديل ملاحظة كيميائية",
                "verbose_name_plural": "تعديلات الملاحظة الكيميائية",
                "ordering": ["-edited_at", "-id"],
            },
        ),
    ]
