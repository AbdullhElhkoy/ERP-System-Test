#!/usr/bin/env bash
# Render build: install, collect static, migrate.
set -o errexit
set -o pipefail
set -o nounset

cd "$(dirname "$0")"

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --noinput
python manage.py migrate --noinput
