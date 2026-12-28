# Project 14 — n8n Automated Database Backups & Restore Test (`v1.0.0`)

Self-hosted **n8n** workflow suite that performs scheduled PostgreSQL 16 `pg_dump` backups, enforces **Grandfather-Father-Son (GFS)** retention rules with a mandatory last-backup safety floor, automatically verifies recoverability via isolated `pg_restore` + deterministic 4-table SHA-256 content-hash parity, catches pre-restore bit-rot/tampering, dispatches **HMAC-SHA256** signed alerts, and visualizes backup/RTO telemetry in **Grafana**.

![n8n DB Backup & Restore Workflow Diagram](docs/diagrams/n8n-dbbak-workflow.svg)

## Live Verified Highlights (`v1.0.0`)

| Metric | Verified Result |
| --- | --- |
| Backup Success (`pg_dump -Fc -Z 6`, 20 runs) | **20/20 (100.0%)**, p50 `133.32 ms` / p95 `145.20 ms`, throughput `83.64 MB/s` |
| Compression Ratio (13,000-row / 11.34 MiB DB) | **30.54x** (`389,413 B` compressed vs `11,893,783 B` raw DB), SHA-256 p50 `0.43 ms` |
| Restore Verification (`pg_restore` + parity, 10 runs) | **10/10 (100.0%)**, **100% 4-table / 13,000-row SHA-256 parity** + FK join smoke test |
| Measured Recovery Time Objective (RTO) | **p50 `165.94 ms` / p95 `178.57 ms`** (`pg_restore` p50 `118.23 ms`, integrity p50 `46.09 ms`) |
| GFS Retention (30 synthetic snapshots, 7d/4w/3m) | **14/14 retained, 16/16 pruned (100% exact)** + safety floor protected last backup on `0/0/0` |
| Corrupt / Tampered Backup Detection | 16 bytes flipped -> `checksum_failed` caught **before** `pg_restore` in `78.68 ms` (**100%**) |
| Watchdog 503 Outage & Recovery | Outage detected in `76.75 ms` (`critical`); recovery detected in `67.99 ms` (`healthy`) |
| Cross-Platform & Security Verification | **18/18** Bash, **9/9** PowerShell 7, **0** PSScriptAnalyzer findings, **9/9** security gates, **0** secret hits |
| Footprint & Software Cost | **814.53 MiB** total RAM across 6 containers &middot; **PHP 0/mo ($0)** |

## Prerequisites

- **Windows 11:** Docker Desktop (WSL2 backend), PowerShell 7 (`pwsh`), Git
- **Linux / WSL2:** Docker Engine + Compose v2, Bash, `curl`, Python 3.11+ (`requests`)
- **Free Resources:** ~2 GiB RAM, ~2 GiB disk, localhost ports `3006`, `5684`, `8104`

## Quick Start (Windows 11 + Docker Desktop)

```powershell
# Standalone mode (includes dedicated n8n on 127.0.0.1:5684)
pwsh -NoProfile -File scripts\bootstrap.ps1 -Mode standalone
pwsh -NoProfile -File scripts\verify.ps1

# Or attach to existing Project 1 self-hosted n8n (https://localhost:8443)
pwsh -NoProfile -File scripts\bootstrap.ps1 -Mode attach
docker network connect dbbak_net n8n
```

## Quick Start (Linux / WSL2)

```bash
./scripts/bootstrap.sh standalone
./scripts/verify.sh
python3 scripts/benchmark.py
python3 scripts/security-checklist.py
```

## Localhost Endpoints (Strictly `127.0.0.1` Bound)

- **Backup Runner, Control UI & HMAC Alert Sink:** `http://127.0.0.1:8104`
- **Grafana Dashboard:** `http://127.0.0.1:3006/d/dbbak-overview`
- **Standalone n8n UI:** `http://127.0.0.1:5684`
- **Internal Only (`dbbak_net`, ZERO host ports):** `dbbak-source-pg`, `dbbak-restore-pg`, `dbbak-meta-pg`

## Included Workflows

1. `workflows/01-scheduled-backup-and-retention.json` — Daily schedule + authenticated webhook (`/webhook/dbbak-backup`), `pg_dump -Fc -Z 6`, SHA-256 + 4-table manifest, GFS 7d/4w/3m pruning + safety floor, HMAC-SHA256 alert.
2. `workflows/02-scheduled-restore-test.json` — Scheduled + authenticated webhook (`/webhook/dbbak-restore-test`), strict `artifact_id` regex validation, pre-restore SHA-256 tamper guard, isolated `pg_restore`, 4-table hash parity + FK join smoke test, ephemeral DB drop, RTO logging, HMAC-SHA256 alert.
3. `workflows/03-backup-watchdog.json` — Every 15 min + webhook (`/webhook/dbbak-watchdog`), RPO freshness, restore-test freshness, vault usage, 3x Postgres health, Alert Sink `/health` 503 outage & recovery detection.

## Deliverables & Documentation

- Formal 12-Page PDF Documentation: [`docs/n8n-DB-Backup-Restore-Documentation.pdf`](docs/n8n-DB-Backup-Restore-Documentation.pdf)
- Security Checklist: [`docs/SECURITY-CHECKLIST.md`](docs/SECURITY-CHECKLIST.md)
- Troubleshooting & FAQ: [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md)
- Changelog: [`CHANGELOG.md`](CHANGELOG.md)
- Playwright Demo: [`demo/demo.mp4`](demo/demo.mp4) &middot; [`demo/demo.gif`](demo/demo.gif)

## Honest Limitations

- **Local Vault Default:** Backups write to Docker volume `dbbak_vault_data`; production deployments should add encrypted off-site sync (S3 / Backblaze B2 / Cloudflare R2 with Object Lock).
- **Logical Dump Scale:** Validated on a 13,000-row (11.34 MiB) database; multi-hundred-GB production clusters should layer physical streaming (`pgBackRest` / WAL-G) for continuous PITR.
- **Cross-Platform Execution:** PowerShell 7 scripts passed `PSScriptAnalyzer` (0 findings) and ran live under Linux `pwsh 7`; physical Windows 11 Docker Desktop execution was not run in this automated Linux sandbox.
- **Local Alert Sink:** HMAC-SHA256 alerts were verified against the local FastAPI Alert Sink rather than live Slack/PagerDuty endpoints.

## License

MIT License — see [`LICENSE`](LICENSE).
