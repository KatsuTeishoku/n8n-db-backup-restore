#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

MODE="${1:-standalone}"
echo "[bootstrap] Project 14: n8n Automated Database Backups & Restore Test (mode=${MODE})"

if [ ! -f .env ]; then
  echo "[bootstrap] Generating .env with cryptographically random secrets..."
  rand_hex() { python3 -c "import secrets; print(secrets.token_hex($1))"; }
  cat >.env <<ENVEOF
PROJECT_VERSION=1.0.0
TZ=Asia/Manila

SOURCE_PG_DB=app_prod
SOURCE_PG_USER=app_reader
SOURCE_PG_PASSWORD=$(rand_hex 20)

RESTORE_PG_DB=restore_admin
RESTORE_PG_USER=restore_tester
RESTORE_PG_PASSWORD=$(rand_hex 20)

META_PG_DB=dbbak_meta
META_PG_USER=dbbak_admin
META_PG_PASSWORD=$(rand_hex 20)

GRAFANA_HOST_PORT=3006
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=$(rand_hex 16)

RUNNER_HOST_PORT=8104
DBBAK_HMAC_SECRET=$(rand_hex 32)
DBBAK_API_TOKEN=$(rand_hex 24)

N8N_HOST_PORT=5684
N8N_ENCRYPTION_KEY=$(rand_hex 24)
N8N_OWNER_EMAIL=admin@dbbak.local
N8N_OWNER_PASSWORD=DbBak!$(rand_hex 10)
N8N_WEBHOOK_BASE=http://127.0.0.1:5684
N8N_CONTAINER=dbbak-n8n

GFS_KEEP_DAILY=7
GFS_KEEP_WEEKLY=4
GFS_KEEP_MONTHLY=3
RPO_MAX_AGE_MINUTES=1440
RESTORE_TEST_MAX_AGE_MINUTES=10080
ENVEOF
  chmod 600 .env
fi

load_env

if [ "${MODE}" = "standalone" ]; then
  ${DK} compose --profile standalone up -d --build
else
  ${DK} compose up -d --build
  if ${DK} ps --format "{{.Names}}" | grep -qx "n8n"; then
    ${DK} network connect dbbak_net n8n 2>/dev/null || true
    N8N_CONTAINER="n8n"
  fi
fi

echo "[bootstrap] Waiting for Postgres (source/restore/meta), backup-runner, and Grafana..."
for _ in $(seq 1 45); do
  if ${DK} exec dbbak-source-pg pg_isready -U "${SOURCE_PG_USER}" -d "${SOURCE_PG_DB}" >/dev/null 2>&1 \
     && ${DK} exec dbbak-restore-pg pg_isready -U "${RESTORE_PG_USER}" -d "${RESTORE_PG_DB}" >/dev/null 2>&1 \
     && ${DK} exec dbbak-meta-pg pg_isready -U "${META_PG_USER}" -d "${META_PG_DB}" >/dev/null 2>&1 \
     && curl -sf "http://127.0.0.1:${RUNNER_HOST_PORT}/health" >/dev/null 2>&1 \
     && curl -sf "http://127.0.0.1:${GRAFANA_HOST_PORT}/api/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

if [ "${MODE}" = "standalone" ]; then
  for _ in $(seq 1 45); do
    if curl -sf "http://127.0.0.1:${N8N_HOST_PORT}/healthz/readiness" >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done

  curl -s -X POST "http://127.0.0.1:${N8N_HOST_PORT}/rest/owner/setup" \
    -H "Content-Type: application/json" \
    -d "{\"email\":\"${N8N_OWNER_EMAIL}\",\"firstName\":\"Jhaycee\",\"lastName\":\"Acain\",\"password\":\"${N8N_OWNER_PASSWORD}\"}" >/dev/null 2>&1 || true
fi

echo "[bootstrap] Importing and activating Workflows 01-03 into ${N8N_CONTAINER}..."
for wf in workflows/01-scheduled-backup-and-retention.json workflows/02-scheduled-restore-test.json workflows/03-backup-watchdog.json; do
  ${DK} cp "${wf}" "${N8N_CONTAINER}:/tmp/$(basename "${wf}")"
  ${DK} exec -u root "${N8N_CONTAINER}" chown node "/tmp/$(basename "${wf}")"
  ${DK} exec -u node "${N8N_CONTAINER}" n8n import:workflow --input="/tmp/$(basename "${wf}")"
  ${DK} exec -u node "${N8N_CONTAINER}" rm -f "/tmp/$(basename "${wf}")"
done

for wf_id in dbbak-wf-01 dbbak-wf-02 dbbak-wf-03; do
  ${DK} exec -u node "${N8N_CONTAINER}" n8n publish:workflow --id="${wf_id}" >/dev/null 2>&1 || \
  ${DK} exec -u node "${N8N_CONTAINER}" n8n update:workflow --id="${wf_id}" --active=true >/dev/null 2>&1 || true
done

echo "[bootstrap] Restarting ${N8N_CONTAINER} to register active webhooks..."
${DK} restart "${N8N_CONTAINER}" >/dev/null
for _ in $(seq 1 45); do
  if curl -sf "http://127.0.0.1:${N8N_HOST_PORT}/healthz/readiness" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

echo "[bootstrap] Stack ready!"
echo "  - Backup Runner & Control UI : http://127.0.0.1:${RUNNER_HOST_PORT}"
echo "  - Grafana Dashboard          : http://127.0.0.1:${GRAFANA_HOST_PORT}/d/dbbak-overview"
echo "  - Standalone n8n UI          : http://127.0.0.1:${N8N_HOST_PORT}"
