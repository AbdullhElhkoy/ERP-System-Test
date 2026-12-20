# ChemFlow ERP

Chemical factory ERP built on Django 5.0.2 with PostgreSQL. The Django project
lives in `backend/`; the app is the Django admin plus the `factory`,
`warehousing`, `hr`, `it` and `analytics` dashboards.

## Prerequisites

* Docker Engine with Compose v2 (the supported setup path), or
* Python 3.12 and **PostgreSQL 17** for a manual install.

Postgres must be version 17. The SQL dumps in this repo were produced by
`pg_dump` 17 and start with `SET transaction_timeout = 0`; Postgres 15 and 16
reject that with `unrecognized configuration parameter "transaction_timeout"`.

## Quick start (Docker)

```bash
git clone https://github.com/AbdullhElhkoy/ERP-System-Test.git
cd ERP-System-Test

docker compose up --build -d          # start Postgres 17 + the app
docker compose exec web python manage.py createsuperuser
```

Then open <http://localhost:8000/admin/> and log in with the account you just
created. That is the only login screen: the app is the Django admin plus the
dashboards reachable from it.

To watch the startup logs, run `docker compose up --build` in the foreground.
The `web` container waits for Postgres, prepares the database and then runs the
development server on port 8000.

## What the startup does

`backend/scripts/entrypoint.sh` runs `python manage.py setup_db`, which is the
only database setup path and is safe to run as often as you like:

1. `backend/sql/00_legacy_schema.sql` creates the tables for the models marked
   `managed = False` (`plants`, `departments`, `roles`, `org_positions`,
   `department_plant_scope`, `employees`, `shift_*`, ...). Django will never
   create these tables itself, and the `plants` and `employees` migrations
   alter them, so they must exist before `migrate` runs.
2. `python manage.py migrate` creates everything Django manages and applies the
   full migration history.
3. `backend/sql/10_seed_reference_data.sql` loads the shift types, the A-D
   rotation groups and the 8-day rotation calendar.

The 12 demo plants of the original database are not loaded any more. A real
installation builds its own plants in the UI. To load them anyway (a demo or a
copy of the old data), set `SEED_DEMO_PLANTS=1` or pass
`manage.py setup_db --seed-demo-plants`; that applies
`backend/sql/20_seed_demo_plants.sql`.

Every step is idempotent: re-running `setup_db` never drops a table and never
overwrites a row.

## Environment variables

`docker-compose.yml` reads these from the shell or from a `.env` file next to
it; the defaults are enough for local work.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_NAME` | `chemflow_db` | database name |
| `DB_USER` | `chemflow_user` | database user |
| `DB_PASSWORD` | `ChemFlowSecure2026!!` | database password |
| `DB_PORT` | `5432` | host port published by the `db` service |
| `DJANGO_SECRET_KEY` | insecure dev key | Django `SECRET_KEY` |
| `DJANGO_DEBUG` | `1` | `0` turns debug off |
| `DJANGO_ALLOWED_HOSTS` | `*` | comma separated `ALLOWED_HOSTS` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | localhost + Codespaces | comma separated origins allowed to POST (set your public URL in production) |
| `DATABASE_URL` | unset | full Postgres URL; when set it wins over `DB_*` and SSL is required |

Inside the container the app always talks to `db:5432`, so `DB_PORT` only
changes the port published on your machine.

## Running without Docker

```bash
# 1. database (Postgres 17)
createuser chemflow_user --createdb --pwprompt
createdb chemflow_db --owner chemflow_user

# 2. python environment
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt

# 3. schema, migrations and reference data
cd backend
export DB_NAME=chemflow_db DB_USER=chemflow_user DB_PASSWORD='ChemFlowSecure2026!!'
export DB_HOST=localhost DB_PORT=5432
python manage.py setup_db

# 4. a login
python manage.py createsuperuser

# 5. run
python manage.py runserver
```

## GitHub Codespaces

```bash
bash .devcontainer/setup.sh
cd backend && python manage.py runserver 0.0.0.0:8000
```

`setup.sh` installs the dependencies, starts the devcontainer's Postgres and runs
`manage.py setup_db`, so a fresh database works on the Postgres version that
ships with the image. Restoring `chemflow_org_structure.sql` there still needs
Postgres 17, which is what the Docker setup pins.

## Deploy on Render + Neon

A free-tier deployment: a Render web service for Django and a Neon Postgres
database. Nothing else is needed.

| Render setting | Value |
| --- | --- |
| Build Command | `./build.sh` |
| Start Command | `gunicorn --chdir backend config.wsgi:application --bind 0.0.0.0:$PORT --workers 3` |
| Python version | `3.12`, from the `.python-version` file in the repo root |

Environment variables to set on the service:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | the Neon connection string, the **pooled** one (`...-pooler...`), e.g. `postgresql://user:pass@ep-xxx-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require` |
| `DJANGO_SECRET_KEY` | a long random string (`python -c "import secrets; print(secrets.token_urlsafe(50))"`) |
| `DJANGO_DEBUG` | `0` |
| `DJANGO_ALLOWED_HOSTS` | `your-service.onrender.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://your-service.onrender.com` |
| `SEED_DEMO_PLANTS` | optional, `1` loads the 12 demo plants. Leave it unset for a real installation. |

No `DB_*` variable is needed once `DATABASE_URL` is set; the discrete variables
stay the default for local and Docker use.

`build.sh` runs three steps from `backend/`:

1. `pip install -r requirements.txt`
2. `python manage.py collectstatic --noinput` (into `backend/staticfiles/`,
   served by WhiteNoise, not committed)
3. `python manage.py setup_db`, which does the legacy schema, `migrate` and the
   shift/rotation reference data (no plants unless `SEED_DEMO_PLANTS=1`).

The order in step 3 is not a preference. On an empty database a plain
`migrate` fails with `relation "plants" does not exist`, because `plants` and
`employees` are `managed = False` and the `plants` migrations alter those
tables. `setup_db` creates the legacy schema first and then migrates, so it is
the only command that works on a fresh Neon database. It is idempotent, so it
runs safely on every deploy.

Other notes:

* `.python-version` pins Python 3.12. Django 5.0.2 and `psycopg2-binary` 2.9.9
  do not support 3.13+, and Render's current default is newer, so the file has
  to stay. `PYTHON_VERSION=3.12.<patch>` in the environment does the same job.
* The Arabic catalogue is compiled and committed
  (`backend/locale/ar/LC_MESSAGES/django.mo`). After editing `django.po`,
  regenerate it with
  `msgfmt -o backend/locale/ar/LC_MESSAGES/django.mo backend/locale/ar/LC_MESSAGES/django.po`.
* Render's free web services sleep after 15 minutes idle; the first request
  afterwards takes about a minute.

## Install on your own server

This is the path for a customer running ChemFlow on their own internal server.
Nothing hosted is needed: the application, the database and the static files all
live on that one machine, and no outbound internet access is required once the
code and the Python packages are on it.

### What you need

* A Linux server, Ubuntu 22.04 or 24.04 recommended, 2 GB of RAM and 10 GB of
  disk for a small plant.
* Python **3.12**. Not 3.13 or newer: Django 5.0.2 and `psycopg2-binary` 2.9.9
  do not support it. Ubuntu 24.04 ships 3.12; on 22.04 install it from the
  deadsnakes PPA or from source.
* PostgreSQL 14 or newer on the same machine (16 and 17 are what this has been
  run against). No cloud database is required.
* `git` and the ability to run `sudo`.
* The hostname the plant will use, for example `erp.plant.local`, or the
  server's IP address.

### 1. System packages

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv python3-pip postgresql git
```

### 2. Create the database

The database lives in the local PostgreSQL cluster on the same server. Nothing
else on the machine needs to reach it, so it listens on `127.0.0.1` only, which
is the default.

```bash
sudo -u postgres psql <<'SQL'
CREATE USER chemflow WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE chemflow_db OWNER chemflow;
SQL
```

### 3. Put the code on the server

```bash
sudo mkdir -p /opt/chemflow && sudo chown "$USER" /opt/chemflow
git clone <repository-url> /opt/chemflow
cd /opt/chemflow
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r backend/requirements.txt
```

### 4. Configuration

The application reads everything from the environment. Put it in one file that
only its service user can read:

```bash
sudo tee /etc/chemflow.env >/dev/null <<'ENV'
DJANGO_SECRET_KEY=replace-with-a-long-random-string
DJANGO_DEBUG=0
DJANGO_ALLOWED_HOSTS=erp.plant.local
DJANGO_CSRF_TRUSTED_ORIGINS=https://erp.plant.local
DATABASE_URL=postgres://chemflow:choose-a-strong-password@127.0.0.1:5432/chemflow_db
ENV
sudo chmod 600 /etc/chemflow.env
```

Generate the secret key with
`python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.

| Variable | Why |
| --- | --- |
| `DJANGO_SECRET_KEY` | signs sessions and password resets. Changing it logs everybody out. |
| `DJANGO_DEBUG` | must be `0` on a real installation. |
| `DJANGO_ALLOWED_HOSTS` | the hostname in the browser's address bar. Comma separated for several. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | the full `https://` origin of the same hostname, or logins fail with a 403. |
| `DATABASE_URL` | the database. When it is set, the separate `DB_*` variables are ignored. |

A database on the same machine needs no SSL settings: a `DATABASE_URL` pointing
at `localhost` or `127.0.0.1` connects without TLS, which is what a normal
PostgreSQL install does. A remote host is assumed to need TLS and gets
`sslmode=require` automatically. Say so explicitly when that is wrong either
way, for example `...?sslmode=disable` for a database on another machine with
TLS turned off, or `?sslmode=verify-full` with `sslrootcert` when you have a CA
to check against.

### 5. Create the schema and the admin account

```bash
cd /opt/chemflow
set -a; . /etc/chemflow.env; set +a
cd backend
../.venv/bin/python manage.py collectstatic --noinput
../.venv/bin/python manage.py setup_db
../.venv/bin/python manage.py createsuperuser
```

`setup_db` creates the tables Django does not manage, applies every migration and
loads the shift and rotation reference data. It does **not** create any plant or
any other demo row: a new installation starts with an empty plant list, and the
first plant is added in the application. It is safe to run again at any time.

`createsuperuser` asks for a username, an email and a password. For an
unattended install, set `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL`
and `DJANGO_SUPERUSER_PASSWORD` and add `--noinput`.

### 6. Run it as a service

`/etc/systemd/system/chemflow.service`:

```ini
[Unit]
Description=ChemFlow ERP
After=network.target postgresql.service

[Service]
User=chemflow
WorkingDirectory=/opt/chemflow/backend
EnvironmentFile=/etc/chemflow.env
ExecStart=/opt/chemflow/.venv/bin/gunicorn config.wsgi:application \
          --bind 127.0.0.1:8000 --workers 3 --access-logfile -
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now chemflow
```

Static files are served by WhiteNoise from `backend/staticfiles/`, so nginx does
not need a separate `location` for them. A minimal reverse proxy:

```nginx
server {
    listen 443 ssl;
    server_name erp.plant.local;
    client_max_body_size 20m;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

`X-Forwarded-Proto` matters: without it the application cannot tell that the
request arrived over HTTPS and logins fail.

### 7. Upgrades

```bash
cd /opt/chemflow
git pull
.venv/bin/pip install -r backend/requirements.txt
set -a; . /etc/chemflow.env; set +a
cd backend
../.venv/bin/python manage.py collectstatic --noinput
../.venv/bin/python manage.py setup_db
sudo systemctl restart chemflow
```

`setup_db` runs `migrate`, so the same command upgrades the schema. Take a
backup first.

### 8. Backup and restore

The whole installation is the PostgreSQL database; the code can always be
fetched again. A nightly dump is enough:

```bash
sudo -u postgres pg_dump -Fc chemflow_db > /var/backups/chemflow-$(date +%F).dump
```

Restore into a database of the same name:

```bash
sudo systemctl stop chemflow
sudo -u postgres pg_restore --clean --if-exists -d chemflow_db /var/backups/chemflow-2026-12-20.dump
sudo systemctl start chemflow
```

Keep the dumps off the server as well. `pg_dump` takes a consistent snapshot
while the application is running, so backups do not need downtime; a restore
does.

## Loading an existing database

The dump `chemflow_org_structure.sql` is a full snapshot and already records the
migrations that were applied when it was taken. To bring it up to date:

```bash
psql -h localhost -U chemflow_user -d chemflow_db -f chemflow_org_structure.sql
cd backend && python manage.py migrate
```

`migrate` then applies only the migrations added since the dump. Do not run
`setup_db` against a restored dump; the dump already contains every table.

## Checks

```bash
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
```

Both must report no issues and no changes.

## Layout

```
backend/                Django project (manage.py, config/, apps)
backend/sql/            bootstrap and seed SQL used by setup_db
backend/scripts/        container entrypoint
chemflow_org_structure.sql   full database snapshot (schema + data)
chemflow_backup.sql          older snapshot of the plants/shift tables
docker-compose.yml      Postgres 17 + app (+ optional pgadmin profile)
```

## Troubleshooting

* `unrecognized configuration parameter "transaction_timeout"` while importing
  a dump: the server is older than Postgres 17.
* `relation "plants" does not exist` during `migrate`: `setup_db` was skipped,
  so the legacy tables were never created.
* `port is already allocated` on start: another Postgres is on 5432. Set
  `DB_PORT=5433` in `.env`.
* `pgadmin` is not started by default. Use
  `docker compose --profile tools up -d pgadmin` and open
  <http://localhost:5050>.
