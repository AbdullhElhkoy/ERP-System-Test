from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0019_packingbatch"),
    ]

    operations = [
        migrations.AlterField(
            model_name="delivery",
            name="destination",
            field=models.CharField(
                choices=[("STORE", "المخزن")], max_length=12, verbose_name="جهة التسليم"
            ),
        ),
    ]
