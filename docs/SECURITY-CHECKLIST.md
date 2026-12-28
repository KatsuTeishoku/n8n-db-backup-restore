# Security & Secrets Checklist — Project 14 (`v1.0.0`)

Automated verification via `python3 scripts/security-checklist.py` (**9/9 PASS**) and `python3 scripts/scan-secrets.py` (**0 secret hits**):

- [x] **SEC-01:** All host-exposed ports bound strictly to `127.0.0.1` (`8104`, `3006`, `5684`).
- [x] **SEC-02:** All 3 PostgreSQL 16 containers (`dbbak-source-pg`, `dbbak-restore-pg`, `dbbak-meta-pg`) run strictly on internal `dbbak_net` with zero host ports.
- [x] **SEC-03:** Missing `X-DBBak-Token` on n8n webhooks rejected with `HTTP 401` via constant-time `crypto.timingSafeEqual`.
- [x] **SEC-04:** Invalid `X-DBBak-Token` on FastAPI runner endpoints rejected with `HTTP 401` via `hmac.compare_digest`.
- [x] **SEC-05:** Forged or missing `X-DBBak-Signature` on `POST /alerts/webhook` rejected with `HTTP 401`.
- [x] **SEC-06:** Path-traversal (`../../etc/passwd`) and SQL-injection `artifact_id` payloads rejected with `HTTP 400` at both n8n and FastAPI layers, plus canonical `safe_vault_path()` containment.
- [x] **SEC-07:** `.env`, `.runtime/`, and `*.dump` files excluded via `.gitignore` and verified absent from `git ls-files`.
- [x] **SEC-08:** Generated `.env` restricted to owner-only permissions (`chmod 600`).
- [x] **SEC-09:** Zero hardcoded secret hits across all git-tracked files.
- [x] **PGPASSWORD Isolation:** Database passwords passed strictly via subprocess environment variables, never in CLI argv or logs.
