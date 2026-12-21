from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("dcp", "0016_sample_code_number_only"),
    ]

    operations = [
        migrations.CreateModel(
            name="PackingSpec",
            fields=[
                ("id", models.AutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("batch_rule", models.TextField(blank=True, default="", help_text="شكل الرقم، وبيتولّد من إيه، وإمتى بيتغيّر أو بيتلغى.", verbose_name="قاعدة توليد رقم الباتش")),
                ("extra_rules", models.TextField(blank=True, default="", verbose_name="قواعد إضافية للتعبئة")),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="dcp_packing_specs", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "مواصفة تعبئة الشكاير",
                "verbose_name_plural": "مواصفة تعبئة الشكاير",
            },
        ),
    ]
