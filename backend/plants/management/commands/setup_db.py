"""One command that takes an empty database to a working install.

The plants/employees models are managed=False, so Django never creates their
tables and `migrate` alone cannot succeed on a fresh database. The order
matters and is baked in here:

    1. sql/00_legacy_schema.sql  -> creates the managed=False tables
    2. migrate                   -> creates everything Django manages
    3. sql/10_seed_reference_data.sql -> plants + shift rotation reference data

Every step is idempotent, so this is safe to run again (it will not drop
tables or overwrite existing rows).
"""

from pathlib import Path

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

BASE_DIR = Path(__file__).resolve().parents[3]
SQL_DIR = BASE_DIR / "sql"

LEGACY_SCHEMA = SQL_DIR / "00_legacy_schema.sql"
REFERENCE_DATA = SQL_DIR / "10_seed_reference_data.sql"


class Command(BaseCommand):
    help = "Create the legacy tables, run all migrations and load reference data."

    def add_arguments(self, parser):
        parser.add_argument(
            "--skip-seed",
            action="store_true",
            help="Do not load the plants / shift reference data.",
        )

    def handle(self, *args, **options):
        self._run_sql_file(LEGACY_SCHEMA, "legacy tables (plants, employees)")
        call_command("migrate", interactive=False)
        if options["skip_seed"]:
            self.stdout.write("Skipping reference data (--skip-seed).")
        else:
            self._run_sql_file(REFERENCE_DATA, "reference data (plants, shifts)")

        self.stdout.write(
            self.style.SUCCESS(
                "Database ready. Create a login with: "
                "python manage.py createsuperuser"
            )
        )

    def _run_sql_file(self, path, label):
        if not path.exists():
            raise FileNotFoundError(f"Missing SQL file: {path}")
        self.stdout.write(f"Applying {label} from {path.name} ...")
        sql = path.read_text(encoding="utf-8")
        with connection.cursor() as cursor:
            cursor.execute(sql)
        self.stdout.write(self.style.SUCCESS(f"  {label}: ok"))
