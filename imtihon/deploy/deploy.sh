#!/bin/sh
# Build and (re)start the production stack. Run on the server from the project root:
#   ./deploy/deploy.sh
set -eu
cd "$(dirname "$0")/.."

ENV_FILE=backend/.env
[ -f "$ENV_FILE" ] || { echo "Missing $ENV_FILE - copy backend/.env.production.example and fill it in." >&2; exit 1; }
grep -q '^DJANGO_DEBUG=False' "$ENV_FILE" || { echo "DJANGO_DEBUG must be False in $ENV_FILE" >&2; exit 1; }
grep -Eq '^DJANGO_SECRET_KEY=.{40,}' "$ENV_FILE" || { echo "DJANGO_SECRET_KEY is missing or too short" >&2; exit 1; }
grep -Eq '^POSTGRES_PASSWORD=.{16,}' "$ENV_FILE" || { echo "POSTGRES_PASSWORD is missing or shorter than 16 chars" >&2; exit 1; }
chmod 600 "$ENV_FILE"

COMPOSE="docker compose -f docker-compose.prod.yml --env-file $ENV_FILE"

echo "==> building images"
$COMPOSE build --pull

echo "==> starting services (migrations run automatically in the backend container)"
$COMPOSE up -d --remove-orphans

echo "==> Django deployment checks"
$COMPOSE exec -T backend python manage.py check --deploy --fail-level ERROR

echo "==> waiting for health"
for i in $(seq 1 30); do
    if curl -fsS http://127.0.0.1:8080/api/health/ -H "X-Forwarded-Proto: https" -H "Host: $(grep '^DJANGO_ALLOWED_HOSTS=' $ENV_FILE | cut -d= -f2 | cut -d, -f1)" >/dev/null 2>&1; then
        echo "healthy"; $COMPOSE ps; exit 0
    fi
    sleep 2
done
echo "service did not become healthy - check: $COMPOSE logs backend web" >&2
exit 1
