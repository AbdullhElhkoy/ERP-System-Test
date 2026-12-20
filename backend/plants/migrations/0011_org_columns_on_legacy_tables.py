from django.db import migrations


class Migration(migrations.Migration):
    """الأعمدة الجديدة على جدولين legacy (managed = False) — بتتضاف بـ SQL مباشر."""

    dependencies = [("plants", "0010_jobgrade_jobtitle_positionlevel_sectorkind_section_and_more")]

    operations = [
        migrations.RunSQL(
            sql=[
                "ALTER TABLE departments ADD COLUMN IF NOT EXISTS sector_id integer NULL REFERENCES org_sectors(id) DEFERRABLE INITIALLY DEFERRED;",
                "CREATE INDEX IF NOT EXISTS departments_sector_id_idx ON departments (sector_id);",
                "ALTER TABLE org_positions ADD COLUMN IF NOT EXISTS section_id integer NULL REFERENCES org_sections(id) DEFERRABLE INITIALLY DEFERRED;",
                "ALTER TABLE org_positions ADD COLUMN IF NOT EXISTS position_level_id integer NULL REFERENCES org_position_levels(id) DEFERRABLE INITIALLY DEFERRED;",
            ],
            reverse_sql=[
                "ALTER TABLE org_positions DROP COLUMN IF EXISTS position_level_id;",
                "ALTER TABLE org_positions DROP COLUMN IF EXISTS section_id;",
                "DROP INDEX IF EXISTS departments_sector_id_idx;",
                "ALTER TABLE departments DROP COLUMN IF EXISTS sector_id;",
            ],
        ),
    ]
