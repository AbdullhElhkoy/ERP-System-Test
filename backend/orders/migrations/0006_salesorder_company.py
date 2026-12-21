"""الطلبية بقت تحت الشركة: عمود company + تعبئة الصفوف القديمة من مصانع بنودها
أو من تخصيصها للمصانع، وإلا من الشركة الأولانية.
"""

from django.db import migrations, models
import django.db.models.deletion


def forwards(apps, schema_editor):
    """تعبئة شركة الطلبية من مصنع بنودها أو تخصيصها، وإلا من الشركة الأولانية.

    بنكتب SQL مباشر لمصنع لأن عمود الشركة على جدول plants اتضاف بـ RunSQL
    (من غير حالة في الترحيلات)، فالموديل التاريخي مش شايفه.
    """
    SalesOrder = apps.get_model("orders", "SalesOrder")
    Company = apps.get_model("plants", "Company")
    cursor = schema_editor.connection.cursor()

    company = Company.objects.order_by("pk").first()
    if company is None:
        return

    cursor.execute(
        """
        UPDATE sales_orders o
           SET company_id = p.company_id
          FROM orders_sales_order_lines l
          JOIN plants p ON p.plant_id = l.plant_id
         WHERE l.order_id = o.id
           AND o.company_id IS NULL
           AND p.company_id IS NOT NULL
        """
    )
    cursor.execute(
        """
        UPDATE sales_orders o
           SET company_id = p.company_id
          FROM order_plant_allocations a
          JOIN plants p ON p.plant_id = a.plant_id
         WHERE a.order_id = o.id
           AND o.company_id IS NULL
           AND p.company_id IS NOT NULL
        """
    )
    SalesOrder.objects.filter(company__isnull=True).update(company=company)


def backwards(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0005_salesorder_export_destination_salesorder_is_export"),
        ("plants", "0016_company_root"),
    ]

    operations = [
        migrations.AddField(
            model_name="salesorder",
            name="company",
            field=models.ForeignKey(
                blank=True,
                help_text="الشركة التي تتبعها الطلبية",
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="sales_orders",
                to="plants.company",
            ),
        ),
        migrations.RunPython(forwards, backwards),
    ]
