"""Align the two legacy columns that drifted away from the models.

Both changes are additive and safe on an existing database:

* departments.category is declared on the model and queried by
  lab/services.py (department__category="lab"), but no migration ever created
  it (0004_add_department_category is empty), so the column is missing on a
  fresh install and on the production dump.
* plants.product_type is max_length=50 on the model, but 0007 created it by
  renaming plant_code, which was VARCHAR(20).
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("plants", "0007_rename_plant_code_to_product_type"),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                ALTER TABLE departments ADD COLUMN IF NOT EXISTS category VARCHAR(20);
                ALTER TABLE plants ALTER COLUMN product_type TYPE VARCHAR(50);
            """,
            reverse_sql="""
                ALTER TABLE plants ALTER COLUMN product_type TYPE VARCHAR(20);
            """,
        ),
    ]
