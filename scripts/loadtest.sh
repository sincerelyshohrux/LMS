#!/usr/bin/env bash
# Load test against a separate copy of the app, never the real data.
#
#   scripts/loadtest.sh                       # 300 users for 2 minutes
#   VUS=600 DURATION=3m WORKERS=4 scripts/loadtest.sh
#   scripts/loadtest.sh --reset               # rebuild the load-test database first
#
# 1. Creates the database lms_load (once) and fills it with a centre of realistic size
#    (backend/loadtest/seed.py: 2000 students, 100 groups, three months of history).
# 2. Starts a second API on 127.0.0.1:8001 with WORKERS processes (production-like, no reload)
#    pointing at lms_load and its own Redis database; login limits are lifted for it only.
# 3. Runs backend/loadtest/k6.js with the official grafana/k6 image and keeps the report in
#    loadtest-results/. The demo database and the dev API on :8000 are not touched.
set -euo pipefail

cd "$(dirname "$0")/.."
DB_USER="${POSTGRES_USER:-lms}"
LOAD_DB="lms_load"
NAME="lms-loadtest-api"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="loadtest-results"
LOAD_URL="postgresql+asyncpg://lms:lms@postgres:5432/$LOAD_DB"
mkdir -p "$OUT"

cleanup() {
  # Keep the load-test API's errors with the report before removing it.
  if docker inspect "$NAME" > /dev/null 2>&1; then
    docker logs "$NAME" 2>&1 | grep -E -A3 '"level": "(ERROR|CRITICAL)"|Traceback'  > "$OUT/$STAMP-api-errors.txt" || true
    [[ -s "$OUT/$STAMP-api-errors.txt" ]] || rm -f "$OUT/$STAMP-api-errors.txt"
  fi
  docker rm -f "$NAME" > /dev/null 2>&1 || true
}
trap cleanup EXIT
cleanup

psql() { docker compose exec -T postgres psql -U "$DB_USER" -d postgres -tAq -v ON_ERROR_STOP=1 "$@"; }
if [[ "${1:-}" == "--reset" ]]; then
  psql -c "DROP DATABASE IF EXISTS $LOAD_DB WITH (FORCE);"
fi
if [[ -z "$(psql -c "SELECT 1 FROM pg_database WHERE datname = '$LOAD_DB'")" ]]; then
  psql -c "CREATE DATABASE $LOAD_DB OWNER $DB_USER;"
fi

echo "[loadtest] migrating and seeding $LOAD_DB (first run takes a minute)"
docker compose run --rm -T -v "$PWD/backend/loadtest:/app/loadtest:ro" \
  -e DATABASE_URL="$LOAD_URL" -e REDIS_URL=redis://redis:6379/9 -e INIT_STORAGE=false \
  api python -m loadtest.seed

echo "[loadtest] starting the load-test API with ${WORKERS:-4} workers on 127.0.0.1:8001"
docker compose run -d --name "$NAME" -p 127.0.0.1:8001:8000 \
  -e DATABASE_URL="$LOAD_URL" -e REDIS_URL=redis://redis:6379/9 -e RUN_MIGRATIONS=false \
  -e LOGIN_RATE_PER_IP_PER_MINUTE=1000000 -e LOGIN_RATE_PER_IDENTIFIER_PER_MINUTE=1000000 \
  -e LOG_LEVEL=WARNING \
  api uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers "${WORKERS:-4}" --no-access-log \
  > /dev/null
for _ in $(seq 1 60); do
  curl -fs http://127.0.0.1:8001/api/v1/health > /dev/null && break
  sleep 1
done
curl -fs http://127.0.0.1:8001/api/v1/health > /dev/null || { docker logs "$NAME" | tail -20; exit 1; }

echo "[loadtest] running k6: ${VUS:-300} users, ${DURATION:-2m} at full load"
# k6 runs inside the stack's network: Docker Desktop's port forwarding would be the bottleneck.
NETWORK="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}' "$NAME")"
docker run --rm -i --network "$NETWORK" -e VUS -e DURATION -e "BASE_URL=http://$NAME:8000" \
  -v "$PWD/backend/loadtest:/scripts:ro" grafana/k6:0.57.0 run --quiet /scripts/k6.js \
  2>&1 | tee "$OUT/$STAMP.txt"
echo "[loadtest] report saved to $OUT/$STAMP.txt"
