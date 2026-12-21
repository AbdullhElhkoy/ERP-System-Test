from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0013_chemistryedit"),
    ]

    operations = [
        migrations.AddField("bag", "mc", models.DecimalField(blank=True, decimal_places=4, max_digits=8, null=True)),
        migrations.AddField("bag", "p2o5", models.DecimalField(blank=True, decimal_places=4, max_digits=8, null=True)),
        migrations.AddField("bag", "f_ppm", models.DecimalField(blank=True, decimal_places=4, max_digits=10, null=True)),
        migrations.AddField("bag", "cl", models.DecimalField(blank=True, decimal_places=4, max_digits=8, null=True)),
        migrations.AddField("bag", "bd", models.DecimalField(blank=True, decimal_places=4, max_digits=8, null=True)),
        migrations.AddField("bag", "ca", models.DecimalField(blank=True, decimal_places=4, max_digits=8, null=True)),
        migrations.AddField("chemistryedit", "bag", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="chem_edits", to="dcp.bag")),
    ]
