#!/bin/sh
# Waits for PostgreSQL, optionally runs migrations, then starts the given command.
set -e

python - <<'PY'
import os, sys, time
if os.environ.get("DB_ENGINE", "postgresql") != "postgresql":
    sys.exit(0)
import psycopg
dsn = dict(
    host=os.environ.get("POSTGRES_HOST", "db"),
    port=os.environ.get("POSTGRES_PORT", "5432"),
    dbname=os.environ.get("POSTGRES_DB", "imtihon"),
    user=os.environ.get("POSTGRES_USER", "imtihon"),
    password=os.environ.get("POSTGRES_PASSWORD", ""),
)
for attempt in range(60):
    try:
        psycopg.connect(connect_timeout=3, **dsn).close()
        sys.exit(0)
    except psycopg.OperationalError as exc:
        print(f"waiting for database ({attempt + 1}/60): {exc}".strip(), flush=True)
        time.sleep(2)
print("database is not reachable", file=sys.stderr)
sys.exit(1)
PY

# Only the web container runs migrations (RUN_MIGRATIONS=1), never the workers.
if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py seed_demo   # categories + achievements only (idempotent, no users)
fi

exec "$@"
