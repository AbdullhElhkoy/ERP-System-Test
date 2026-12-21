from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0010_bag_height_pick"),
    ]

    operations = [
        migrations.AddField(
            model_name="samplegroup",
            name="open_note",
            field=models.TextField(blank=True, default=""),
        ),
    ]
