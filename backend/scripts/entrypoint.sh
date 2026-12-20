#!/bin/sh
# Container entrypoint: wait for Postgres, prepare the database, start Django.
set -e

echo "Waiting for the database at ${DB_HOST:-localhost}:${DB_PORT:-5432} ..."
python - <<'PY'
import os
import sys
import time

import psycopg2

dsn = {
    "dbname": os.environ.get("DB_NAME", "chemflow_db"),
    "user": os.environ.get("DB_USER", "chemflow_user"),
    "password": os.environ.get("DB_PASSWORD", ""),
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": os.environ.get("DB_PORT", "5432"),
}

for attempt in range(1, 61):
    try:
        psycopg2.connect(**dsn).close()
    except psycopg2.OperationalError as exc:
        print(f"  database not ready ({attempt}/60): {exc}".strip())
        time.sleep(2)
    else:
        print("  database is up")
        break
else:
    sys.exit("Database did not become ready in time.")
PY

# Legacy (managed=False) tables -> migrations -> reference data.
# Safe to run on every start: it never drops tables and never overwrites rows.
python manage.py setup_db

exec python manage.py runserver 0.0.0.0:8000
