from django.db import migrations


class Migration(migrations.Migration):
    """عمود الشركة على جدول المصانع (legacy, managed = False) — بـ SQL مباشر."""

    dependencies = [("plants", "0012_company_sector_company")]

    operations = [
        migrations.RunSQL(
            sql=[
                "ALTER TABLE plants ADD COLUMN IF NOT EXISTS company_id integer NULL REFERENCES org_companies(id) DEFERRABLE INITIALLY DEFERRED;",
                "CREATE INDEX IF NOT EXISTS plants_company_id_idx ON plants (company_id);",
            ],
            reverse_sql=[
                "DROP INDEX IF EXISTS plants_company_id_idx;",
                "ALTER TABLE plants DROP COLUMN IF EXISTS company_id;",
            ],
        ),
    ]
