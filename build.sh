#!/usr/bin/env bash
# Render build step: install, collect static files, prepare the database.
set -o errexit
set -o pipefail
set -o nounset

cd "$(dirname "$0")/backend"

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput

# setup_db runs, in this order: sql/00_legacy_schema.sql -> migrate -> shift and
# rotation reference data. The 12 demo plants are only loaded when
# SEED_DEMO_PLANTS=1.
# `migrate` cannot go first on an empty database: the plants/employees models are
# managed=False, so their tables only exist after the legacy schema, and the
# plants migrations (0008, 0027) alter those tables. Running setup_db also runs
# `migrate --noinput` for us, and every step is idempotent, so it is safe on
# every deploy.
python manage.py setup_db
