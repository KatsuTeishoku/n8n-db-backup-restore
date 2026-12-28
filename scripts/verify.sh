#!/usr/bin/env bash
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
load_env

PASS=0
FAIL=0
check() {
  local name="$1"
  shift
  if "$@" >/dev/null 2>&1; then
    echo "[PASS] ${name}"
    PASS=$((PASS + 1))
  else
    echo "[FAIL] ${name}"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== Project 14 Live Verification (Bash) ==="

check "Source Postgres 16 healthy" ${DK} exec dbbak-source-pg pg_isready -U "${SOURCE_PG_USER}" -d "${SOURCE_PG_DB}"
check "Restore Postgres 16 healthy" ${DK} exec dbbak-restore-pg pg_isready -U "${RESTORE_PG_USER}" -d "${RESTORE_PG_DB}"
check "Meta Postgres 16 healthy" ${DK} exec dbbak-meta-pg pg_isready -U "${META_PG_USER}" -d "${META_PG_DB}"

check_pg_internal() {
  test -z "$(${DK} port dbbak-source-pg 2>/dev/null)" \
    && test -z "$(${DK} port dbbak-restore-pg 2>/dev/null)" \
    && test -z "$(${DK} port dbbak-meta-pg 2>/dev/null)"
}
check "Postgres containers NOT host-exposed" check_pg_internal

check_seeded() {
  local cnt
  cnt="$(${DK} exec dbbak-source-pg psql -U "${SOURCE_PG_USER}" -d "${SOURCE_PG_DB}" -tAc 'SELECT (SELECT COUNT(*) FROM customers)+(SELECT COUNT(*) FROM orders)+(SELECT COUNT(*) FROM invoices)+(SELECT COUNT(*) FROM audit_events);')"
  test "${cnt}" = "13000"
}
check "Source Postgres seeded with 13,000 rows" check_seeded

check "Backup runner /health HTTP 200" curl -sf "http://127.0.0.1:${RUNNER_HOST_PORT}/health"
check "Control UI HTML renders" bash -c "curl -sf http://127.0.0.1:${RUNNER_HOST_PORT}/ | grep -q 'n8n Automated Database Backups'"
check "Grafana /api/health HTTP 200" curl -sf "http://127.0.0.1:${GRAFANA_HOST_PORT}/api/health"
check "Grafana dashboard provisioned" curl -sf -u "${GRAFANA_ADMIN_USER}:${GRAFANA_ADMIN_PASSWORD}" "http://127.0.0.1:${GRAFANA_HOST_PORT}/api/dashboards/uid/dbbak-overview"
check "Standalone n8n /healthz HTTP 200" curl -sf "http://127.0.0.1:${N8N_HOST_PORT}/healthz"

check_http() {
  local expected="$1"
  shift
  local code
  code="$(curl -s -o /dev/null -w '%{http_code}' "$@")"
  test "${code}" = "${expected}"
}

check "WF-01 rejects missing X-DBBak-Token (HTTP 401)" \
  check_http 401 -X POST "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-backup"
check "WF-02 rejects invalid X-DBBak-Token (HTTP 401)" \
  check_http 401 -X POST -H "X-DBBak-Token: wrong-token" "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-restore-test"
check "WF-02 rejects path-traversal artifact_id (HTTP 400)" \
  check_http 400 -X POST -H "X-DBBak-Token: ${DBBAK_API_TOKEN}" -H "Content-Type: application/json" -d '{"artifact_id":"../../etc/passwd"}' "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-restore-test"
check "Alert Sink rejects invalid HMAC signature (HTTP 401)" \
  check_http 401 -X POST -H "X-DBBak-Signature: sha256=deadbeef" -H "Content-Type: application/json" -d '{"title":"forged"}' "http://127.0.0.1:${RUNNER_HOST_PORT}/alerts/webhook"

check_wf01() {
  curl -sf -X POST -H "X-DBBak-Token: ${DBBAK_API_TOKEN}" -H "Content-Type: application/json" -d '{"label":"verify"}' "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-backup" | grep -q '"status":"completed"'
}
check "WF-01 executes live pg_dump + GFS + signed alert (HTTP 200)" check_wf01

check_wf02() {
  curl -sf -X POST -H "X-DBBak-Token: ${DBBAK_API_TOKEN}" -H "Content-Type: application/json" -d '{"artifact_id":"latest"}' "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-restore-test" | grep -q '"hash_parity_ok":true'
}
check "WF-02 executes live pg_restore + 100% hash parity (HTTP 200)" check_wf02

check_wf03() {
  curl -sf -X POST -H "X-DBBak-Token: ${DBBAK_API_TOKEN}" -H "Content-Type: application/json" -d '{}' "http://127.0.0.1:${N8N_HOST_PORT}/webhook/dbbak-watchdog" | grep -q '"status":"healthy"'
}
check "WF-03 watchdog reports healthy (HTTP 200)" check_wf03

check_alerts() {
  local cnt
  cnt="$(${DK} exec dbbak-meta-pg psql -U "${META_PG_USER}" -d "${META_PG_DB}" -tAc 'SELECT COUNT(*) FROM alert_deliveries WHERE hmac_verified = TRUE;')"
  test "${cnt}" -ge 2
}
check "HMAC-verified alert deliveries recorded in meta Postgres" check_alerts

echo "=== Summary: ${PASS} passed, ${FAIL} failed ==="
test "${FAIL}" -eq 0
