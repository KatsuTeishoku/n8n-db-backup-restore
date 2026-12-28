# Changelog

All notable changes to **Project 14 — n8n Automated Database Backups & Restore Test** are documented here.

## [1.0.0] — 2026-12-21

### Fixed (2026-12-23)
- PDF report: Windows commands now print in full. `build-pdf.py` had dropped some backslashes and letters.
- Redrew the architecture diagrams so text stays inside its boxes and connector lines no longer cut through them. The deck and PDF report use the corrected versions.
- `bootstrap.sh` and `bootstrap.ps1` now wait for `/healthz/readiness`, so the import and owner setup no longer race the first n8n database migration.
- Both scripts now give the copied files to the `node` user, so the cleanup inside the container also works on Windows.
- Added `.gitattributes` so Windows clones keep LF line endings in the shell scripts.
- The `bootstrap.ps1` changes are syntax-checked only, because PowerShell 7 is not installed on this PC.

### Verified on Windows 11 (2026-12-23)
- `verify.sh` passed 18/18 from a fresh standalone setup (n8n 3.5.8, Docker Desktop, mock data): `benchmarks/verify-windows-standalone-2026-12-23-0105.txt`.

### Added
- **Docker Compose Stack:** 3 internal-only PostgreSQL 16 instances (`dbbak-source-pg`, `dbbak-restore-pg`, `dbbak-meta-pg`), FastAPI `backup-runner` (`127.0.0.1:8104`) built on `postgres:16-bookworm` for exact `pg_dump`/`pg_restore` 16 parity, Grafana 13.0.2 (`127.0.0.1:3006`), and optional standalone n8n (`127.0.0.1:5684`).
- **Deterministic Production Seed:** 13,000 rows across 4 FK-linked tables (`customers`, `orders`, `invoices`, `audit_events`) with ordered SHA-256 content digests.
- **3 n8n Workflows:** Scheduled backup + GFS 7d/4w/3m retention + safety floor (`01`), isolated restore test + pre-restore SHA-256 bit-rot guard + 4-table parity (`02`), and RPO/Alert-Sink 503 watchdog (`03`).
- **Cross-Platform Automation:** Bash (`bootstrap.sh`, `verify.sh`) and PowerShell 7 (`bootstrap.ps1`, `verify.ps1` with 0 `PSScriptAnalyzer` findings), plus `benchmark.py`, `security-checklist.py`, and `scan-secrets.py`.
- **Portfolio Artifacts:** Playwright `demo.mp4` + `demo.gif`, 3 live `1280x720` screenshots, monochrome SVG workflow diagram, and formal 12-page PDF documentation.
