"""تنضيف إدخالات الإنتاج من قاعدة البيانات الحقيقية — المستخدم بدأ من الصفر.

بيمسح البجزات والعينات الممثلة وتقارير الورديات بس.
الحسابات والدورة 12C والورديات والأسباب والحدود والقوايم زي ما هي.
"""

from django.db import migrations


def clean_production(apps, schema_editor):
    Bag = apps.get_model("dcp", "Bag")
    SampleGroup = apps.get_model("dcp", "SampleGroup")
    DcpReport = apps.get_model("dcp", "DcpReport")
    DeliveryLine = apps.get_model("dcp", "DeliveryLine")

    DeliveryLine.objects.all().delete()
    Bag.objects.all().delete()
    SampleGroup.objects.all().delete()
    DcpReport.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("dcp", "0006_cycle_12"),
    ]

    operations = [
        migrations.RunPython(clean_production, migrations.RunPython.noop),
    ]
