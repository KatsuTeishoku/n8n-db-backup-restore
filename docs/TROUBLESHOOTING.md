# Troubleshooting & FAQ — Project 14 (`v1.0.0`)

### 1. `pg_restore: error: unrecognized configuration parameter "transaction_timeout"`
- **Cause:** Using `pg_dump` 17+ to dump a PostgreSQL 16 server and restoring into PostgreSQL 16 (`transaction_timeout` was added in PG 17).
- **Fix:** `backup-runner/Dockerfile` is pinned to `FROM postgres:16-bookworm` so `pg_dump` and `pg_restore` match PostgreSQL 16. Always keep client major version aligned with server major version.

### 2. n8n Webhook Returns `404 The requested webhook ... is not registered`
- **Cause:** Workflows were imported but not published, or n8n was not restarted after CLI publication.
- **Fix:** Run:
  ```bash
  docker exec -u node dbbak-n8n n8n publish:workflow --id=dbbak-wf-01
  docker exec -u node dbbak-n8n n8n publish:workflow --id=dbbak-wf-02
  docker exec -u node dbbak-n8n n8n publish:workflow --id=dbbak-wf-03
  docker restart dbbak-n8n
  ```

### 3. Webhook Returns `HTTP 401 Unauthorized`
- **Cause:** Missing or mismatched `X-DBBak-Token` header.
- **Fix:** Load `DBBAK_API_TOKEN` from `.env` and pass `-H "X-DBBak-Token: $DBBAK_API_TOKEN"`.

### 4. Restore Test Returns `status: "checksum_failed"`
- **Cause:** The `.dump` artifact on disk no longer matches the SHA-256 recorded at backup time (storage bit-rot or tampering).
- **Fix:** Inspect disk/volume health, quarantine the corrupted file, trigger a fresh backup via WF-01, and re-run WF-02.

### 5. Port Conflict on `3006`, `5684`, or `8104`
- **Fix:** Edit `GRAFANA_HOST_PORT`, `N8N_HOST_PORT`, or `RUNNER_HOST_PORT` in `.env` and restart `docker compose --profile standalone up -d`.

### 6. Can I Attach This Stack to Project 1's Self-Hosted n8n?
- **Yes.** Run `./scripts/bootstrap.sh attach` (or `pwsh scripts/bootstrap.ps1 -Mode attach`) and connect Project 1's `n8n` container to `dbbak_net`.
