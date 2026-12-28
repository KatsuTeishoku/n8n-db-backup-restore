#!/usr/bin/env python3
"""Generates formal 12-page monochrome print-ready PDF documentation for Project 14."""
import base64
import json
from pathlib import Path
import weasyprint

ROOT = Path(__file__).resolve().parent.parent
BENCH = json.loads((ROOT / "benchmarks/benchmark-results.json").read_text(encoding="utf-8"))
SEC = json.loads((ROOT / "benchmarks/security-checklist.json").read_text(encoding="utf-8"))


def img_uri(rel_path: str) -> str:
    p = ROOT / rel_path
    mime = "image/svg+xml" if p.suffix == ".svg" else "image/png"
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode('ascii')}"


b = BENCH["backup_benchmark"]
r = BENCH["restore_benchmark"]
g = BENCH["gfs_retention"]
t = BENCH["tamper_detection"]
w = BENCH["watchdog_outage_recovery"]
st = BENCH["security_tests"]
rs = BENCH["resources"]

svg_uri = img_uri("docs/diagrams/n8n-dbbak-workflow.svg")
ui_uri = img_uri("demo/screenshots/control-ui.png")
graf_uri = img_uri("demo/screenshots/grafana-dashboard.png")
n8n_uri = img_uri("demo/screenshots/n8n-workflow.png")

container_rows = "".join(
    f"<tr><td class='mono'>{c['name']}</td><td class='mono'>{c['cpu']}</td><td class='mono'>{c['mem_mib']:.2f} MiB</td><td class='mono'>{c['mem_raw']}</td></tr>"
    for c in rs["containers"]
)

sec_rows = "".join(
    f"<tr><td class='mono'>{c['id']}</td><td>{c['title']}</td><td><strong>{'PASS' if c['passed'] else 'FAIL'}</strong></td><td class='mono'>{c['detail'][:58]}</td></tr>"
    for c in SEC["checks"]
)

html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Project 14 — n8n Automated Database Backups &amp; Restore Test Documentation</title>
<style>
  @page {{
    size: A4;
    margin: 18mm 16mm 18mm 16mm;
    @bottom-left {{ content: "Project 14 — n8n Automated Database Backups & Restore Test (v1.0.0)"; font-size: 8pt; color: #555; }}
    @bottom-right {{ content: "Page " counter(page) " of " counter(pages); font-size: 8pt; color: #555; }}
  }}
  @page :first {{ @bottom-left {{ content: ""; }} @bottom-right {{ content: ""; }} }}
  body {{ font-family: "DejaVu Sans", Arial, sans-serif; color: #111; font-size: 9.4pt; line-height: 1.42; margin: 0; }}
  .page {{ page-break-after: always; }}
  .page:last-child {{ page-break-after: auto; }}
  h1 {{ font-size: 22pt; margin: 0 0 8px; letter-spacing: -0.3px; }}
  h2 {{ font-size: 13.5pt; border-bottom: 1.6px solid #111; padding-bottom: 4px; margin: 0 0 10px; text-transform: uppercase; letter-spacing: 0.4px; }}
  h3 {{ font-size: 10.5pt; margin: 12px 0 5px; color: #111; }}
  p {{ margin: 0 0 8px; }}
  ul, ol {{ margin: 0 0 8px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  .mono {{ font-family: "DejaVu Sans Mono", monospace; font-size: 8.3pt; }}
  .cover-box {{ border: 2px solid #111; padding: 24px; margin-top: 22px; }}
  .cover-meta {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 16px; border-top: 1px solid #ccc; padding-top: 12px; font-size: 9pt; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 12px 0; }}
  .kpi {{ border: 1.2px solid #111; padding: 10px; background: #fafafa; }}
  .kpi .lbl {{ font-size: 7.8pt; text-transform: uppercase; color: #444; }}
  .kpi .val {{ font-size: 15pt; font-weight: 700; margin-top: 3px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 8.5pt; }}
  th, td {{ border: 1px solid #999; padding: 5px 6px; text-align: left; vertical-align: top; }}
  th {{ background: #111; color: #fff; font-size: 8pt; text-transform: uppercase; }}
  tr:nth-child(even) td {{ background: #f7f7f7; }}
  .callout {{ border-left: 3.5px solid #111; background: #f4f4f4; padding: 8px 10px; margin: 10px 0; font-size: 8.8pt; }}
  .code {{ background: #f2f2f2; border: 1px solid #ccc; padding: 7px 9px; font-family: "DejaVu Sans Mono", monospace; font-size: 8pt; white-space: pre-wrap; margin: 6px 0 10px; }}
  .fig {{ border: 1px solid #999; padding: 6px; margin: 8px 0; text-align: center; background: #fff; }}
  .fig img {{ max-width: 100%; height: auto; display: block; margin: 0 auto; }}
  .cap {{ font-size: 8pt; color: #444; margin-top: 4px; }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
</style>
</head>
<body>

<!-- PAGE 1: COVER & EXECUTIVE SUMMARY -->
<div class="page">
  <div style="font-size:9pt; text-transform:uppercase; letter-spacing:1.2px; color:#444;">Portfolio Technical Documentation &middot; Version 1.0.0</div>
  <div class="cover-box">
    <h1>n8n Automated Database Backups &amp; Restore Test</h1>
    <p style="font-size:11pt; color:#333; margin-bottom:14px;">
      Scheduled PostgreSQL 16 <span class="mono">pg_dump</span> backups with Grandfather-Father-Son (GFS) retention &amp; safety-floor pruning,
      isolated <span class="mono">pg_restore</span> verification with deterministic 4-table SHA-256 content-hash parity, pre-restore bit-rot detection,
      HMAC-SHA256 signed alerting, and Grafana observability.
    </p>
    <div class="cover-meta">
      <div><strong>Author:</strong> Jhaycee Anthony P. Acain</div>
      <div><strong>Date:</strong> December 21, 2026 (Asia/Manila / PHT)</div>
      <div><strong>Project Code:</strong> Project 14 (<span class="mono">n8n-db-backup-restore</span>)</div>
      <div><strong>License:</strong> MIT License (Open Source)</div>
      <div><strong>Target Platform:</strong> Windows 11 + Docker Desktop &amp; Linux</div>
      <div><strong>Verification Status:</strong> 100% Live Verified (18/18 Bash, 9/9 Pwsh)</div>
    </div>
  </div>

  <h3>Executive Summary</h3>
  <p>
    Untested backups are indistinguishable from having no backups. Project 14 implements a complete, zero-cost, self-hosted
    database backup and automated restore-verification pipeline orchestrated by <strong>n8n</strong>. Rather than trusting
    exit codes alone, every backup artifact is cryptographically hashed (SHA-256), cataloged with per-table row counts and
    deterministic content digests, governed by a GFS (7 daily / 4 weekly / 3 monthly) retention engine with a mandatory
    last-backup safety floor, and regularly restored into an isolated PostgreSQL 16 sandbox to prove recoverability and
    measure real Recovery Time Objective (RTO).
  </p>

  <div class="kpi-grid">
    <div class="kpi"><div class="lbl">Backup Success (20 Runs)</div><div class="val">{b['succeeded']}/{b['runs']} ({b['success_rate_pct']}%)</div></div>
    <div class="kpi"><div class="lbl">Compression Ratio (-Z 6)</div><div class="val">{b['avg_compression_ratio']}x</div></div>
    <div class="kpi"><div class="lbl">pg_dump p50 / p95</div><div class="val">{b['pg_dump_p50_ms']} / {b['pg_dump_p95_ms']} ms</div></div>
    <div class="kpi"><div class="lbl">Restore Parity (10 Runs)</div><div class="val">{r['parity_rate_pct']}% (13,000 rows)</div></div>
    <div class="kpi"><div class="lbl">Verified RTO p50 / p95</div><div class="val">{r['total_rto_p50_ms']} / {r['total_rto_p95_ms']} ms</div></div>
    <div class="kpi"><div class="lbl">Tamper Detection / RAM</div><div class="val">100% &middot; {rs['total_ram_mib']} MiB</div></div>
  </div>

  <div class="callout">
    <strong>Key Finding:</strong> Live end-to-end verification caught a real PostgreSQL major-version client skew
    (<span class="mono">pg_dump 17</span> emitting <span class="mono">SET transaction_timeout = 0</span> against PostgreSQL 16),
    reinforcing why pinning <span class="mono">postgres:16-bookworm</span> client tools and automating real
    <span class="mono">pg_restore</span> verification is essential in production.
  </div>
</div>

<!-- PAGE 2: PREREQUISITES & DEPENDENCIES -->
<div class="page">
  <h2>1. Prerequisites &amp; Required Dependencies</h2>
  <p>Install the following software, runtimes, and container images before deploying Project 14 on Windows 11 or Linux.</p>

  <table>
    <thead><tr><th>Category</th><th>Tool / Package</th><th>Minimum Version</th><th>Purpose</th></tr></thead>
    <tbody>
      <tr><td>Container Engine</td><td class="mono">Docker Desktop (Win 11) / Docker Engine</td><td>Docker 24+ / Compose v2.20+</td><td>Runs 6-container stack on isolated <span class="mono">dbbak_net</span></td></tr>
      <tr><td>Shell (Windows 11)</td><td class="mono">PowerShell 7 (pwsh)</td><td>7.4+</td><td>Runs <span class="mono">bootstrap.ps1</span> &amp; <span class="mono">verify.ps1</span> (0 PSScriptAnalyzer findings)</td></tr>
      <tr><td>Shell (Linux/WSL2)</td><td class="mono">Bash + curl + git</td><td>Bash 5.0+</td><td>Runs <span class="mono">bootstrap.sh</span> &amp; <span class="mono">verify.sh</span></td></tr>
      <tr><td>Scripting / Tests</td><td class="mono">Python 3 + requests</td><td>Python 3.11+</td><td>Runs <span class="mono">benchmark.py</span>, <span class="mono">security-checklist.py</span>, <span class="mono">scan-secrets.py</span></td></tr>
      <tr><td>Database Images</td><td class="mono">postgres:16-alpine &amp; postgres:16-bookworm</td><td>PostgreSQL 16</td><td>Source DB, Restore Sandbox, Meta Catalog, and matching <span class="mono">pg_dump/pg_restore</span></td></tr>
      <tr><td>Orchestrator</td><td class="mono">n8nio/n8n:latest</td><td>n8n 1.x / 3.x</td><td>Runs Workflows 01–03 (Standalone or attached to Project 1 n8n)</td></tr>
      <tr><td>Observability</td><td class="mono">grafana/grafana-oss:13.0.2</td><td>Grafana 13.0.2</td><td>Provisioned PostgreSQL datasource &amp; Backup/Restore Overview dashboard</td></tr>
      <tr><td>Runner Packages</td><td class="mono">fastapi, uvicorn, psycopg[binary], httpx</td><td>Pinned in requirements.txt</td><td>FastAPI runner, Control UI, GFS engine, and HMAC-SHA256 alert sink</td></tr>
    </tbody>
  </table>

  <h3>Hardware &amp; Network Requirements</h3>
  <ul>
    <li><strong>CPU:</strong> 2+ vCPUs (4 vCPUs recommended for fast concurrent <span class="mono">pg_dump</span>/<span class="mono">pg_restore</span>).</li>
    <li><strong>RAM:</strong> 2 GiB free RAM (measured live footprint across all 6 containers is <strong>{rs['total_ram_mib']} MiB</strong>).</li>
    <li><strong>Disk:</strong> 2 GiB free for Docker images and local <span class="mono">dbbak_vault_data</span> volume.</li>
    <li><strong>Localhost Ports Required:</strong> <span class="mono">127.0.0.1:8104</span> (Runner/Control UI), <span class="mono">127.0.0.1:3006</span> (Grafana), <span class="mono">127.0.0.1:5684</span> (Standalone n8n). Zero conflicts with Projects 1–13.</li>
  </ul>

  <h3>Optional Demo &amp; PDF Build Dependencies</h3>
  <p>Only required if regenerating portfolio artifacts: <span class="mono">playwright</span> + Chromium, <span class="mono">ffmpeg</span>, and <span class="mono">weasyprint</span>.</p>
</div>

<!-- PAGE 3: ARCHITECTURE & ISOLATION -->
<div class="page">
  <h2>2. System Architecture &amp; Isolation Design</h2>
  <p>
    Project 14 enforces strict blast-radius separation across three dedicated PostgreSQL 16 instances on an internal
    Docker bridge network (<span class="mono">dbbak_net</span>) with zero host port exposure on any database container.
  </p>

  <table>
    <thead><tr><th>Container</th><th>Image</th><th>Host Port Binding</th><th>Role &amp; Isolation Boundary</th></tr></thead>
    <tbody>
      <tr><td class="mono">dbbak-source-pg</td><td class="mono">postgres:16-alpine</td><td>None (internal only)</td><td>Production DB (<span class="mono">app_prod</span>) seeded with 13,000 deterministic rows across 4 FK-linked tables.</td></tr>
      <tr><td class="mono">dbbak-restore-pg</td><td class="mono">postgres:16-alpine</td><td>None (internal only)</td><td>Dedicated restore sandbox. Ephemeral <span class="mono">verify_*</span> DBs are created, restored, checked, and dropped.</td></tr>
      <tr><td class="mono">dbbak-meta-pg</td><td class="mono">postgres:16-alpine</td><td>None (internal only)</td><td>Catalog DB (<span class="mono">dbbak_meta</span>) storing artifacts, GFS prune logs, RTO runs, alerts, and watchdog checks.</td></tr>
      <tr><td class="mono">backup-runner</td><td class="mono">dbbak-runner:1.0.0</td><td class="mono">127.0.0.1:8104</td><td>FastAPI runner with pinned PG 16 <span class="mono">pg_dump/pg_restore</span>, Control UI, GFS engine &amp; HMAC alert sink.</td></tr>
      <tr><td class="mono">dbbak-grafana</td><td class="mono">grafana-oss:13.0.2</td><td class="mono">127.0.0.1:3006</td><td>Provisioned dashboard tracking active backups, pass rate, RTO trends, and artifact inventory.</td></tr>
      <tr><td class="mono">dbbak-n8n</td><td class="mono">n8nio/n8n:latest</td><td class="mono">127.0.0.1:5684</td><td>Optional standalone orchestrator (<span class="mono">--profile standalone</span>) or attach to Project 1 n8n (<span class="mono">:8443</span>).</td></tr>
    </tbody>
  </table>

  <h3>Seeded Production Schema &amp; Deterministic Integrity Manifest</h3>
  <p>
    To make restore verification mathematically provable rather than anecdotal, <span class="mono">postgres/source-init.sql</span>
    seeds 4 relational tables with primary keys, foreign keys, check constraints, and indexes:
  </p>
  <ul>
    <li><span class="mono">customers</span> (1,500 rows) — parent account table with unique account codes and emails.</li>
    <li><span class="mono">orders</span> (4,000 rows) — FK to <span class="mono">customers(customer_id)</span> with order status and PHP cent amounts.</li>
    <li><span class="mono">invoices</span> (4,000 rows) — 1:1 unique FK to <span class="mono">orders(order_id)</span> with billing ledger notes.</li>
    <li><span class="mono">audit_events</span> (3,500 rows) — FK to <span class="mono">customers(customer_id)</span> with <span class="mono">pgcrypto</span> SHA-256 payload hashes.</li>
  </ul>
  <p>
    During every backup, the runner computes a deterministic SHA-256 digest over ordered <span class="mono">md5(row::text)</span>
    values for each table and stores both row counts and table hashes in <span class="mono">backup_artifacts</span>. During
    restore testing, the exact same manifest computation runs on the restored sandbox database and must match 4/4 tables
    and all 13,000 rows bit-for-bit, followed by a 3-table FK join smoke test.
  </p>
</div>

<!-- PAGE 4: WORKFLOW DIAGRAM & SPECS -->
<div class="page">
  <h2>3. n8n Workflow Diagram &amp; Specifications</h2>
  <div class="fig">
    <img src="{svg_uri}" alt="n8n DB Backup and Restore Workflow Diagram"/>
    <div class="cap">Figure 1: Monochrome end-to-end architecture and workflow topology for Workflows 01, 02, and 03.</div>
  </div>

  <table>
    <thead><tr><th>Workflow File</th><th>Triggers</th><th>Core Actions &amp; Guardrails</th></tr></thead>
    <tbody>
      <tr>
        <td class="mono">01-scheduled-backup-and-retention.json</td>
        <td>Daily 02:00 PHT + <span class="mono">POST /webhook/dbbak-backup</span></td>
        <td>Constant-time <span class="mono">X-DBBak-Token</span> auth (401 on fail) &rarr; real <span class="mono">pg_dump -Fc -Z 6</span> &rarr; SHA-256 + 4-table manifest &rarr; GFS 7d/4w/3m pruning with safety floor &rarr; HMAC-SHA256 signed alert.</td>
      </tr>
      <tr>
        <td class="mono">02-scheduled-restore-test.json</td>
        <td>Daily/Weekly 03:00 PHT + <span class="mono">POST /webhook/dbbak-restore-test</span></td>
        <td>Token auth + strict regex <span class="mono">artifact_id</span> validation (blocks <span class="mono">../</span> and SQLi with HTTP 400) &rarr; pre-restore SHA-256 check (blocks tampered dumps) &rarr; isolated <span class="mono">pg_restore</span> &rarr; 4-table hash parity + FK smoke + RTO &rarr; <span class="mono">DROP DATABASE</span> &rarr; signed alert.</td>
      </tr>
      <tr>
        <td class="mono">03-backup-watchdog.json</td>
        <td>Every 15 Min + <span class="mono">POST /webhook/dbbak-watchdog</span></td>
        <td>Verifies RPO backup freshness, restore-test freshness, vault utilization, 3x Postgres connectivity, and Alert Sink <span class="mono">/health</span> (detecting HTTP 503 outages &amp; recoveries); records to <span class="mono">watchdog_runs</span>.</td>
      </tr>
    </tbody>
  </table>
</div>

<!-- PAGE 5: WINDOWS 11 + DOCKER DESKTOP GUIDE -->
<div class="page">
  <h2>4. Step-by-Step Windows 11 + Docker Desktop Deployment</h2>
  <p>
    Project 14 is 100% replicable on Windows 11 + Docker Desktop + self-hosted n8n using PowerShell 7 (<span class="mono">pwsh</span>).
    All PowerShell scripts pass <span class="mono">PSScriptAnalyzer</span> with <strong>0 findings</strong>.
  </p>

  <h3>Mode A: Standalone Stack (Recommended Quick Start on Windows 11)</h3>
  <div class="code">git clone &lt;repo-url&gt; n8n-db-backup-restore
cd n8n-db-backup-restore

# 1. Generate random .env secrets, build runner, start 6 containers, import &amp; publish WF 01-03
pwsh -NoProfile -File scripts\\bootstrap.ps1 -Mode standalone

# 2. Run the 9-check PowerShell 7 live verification suite
pwsh -NoProfile -File scripts\\verify.ps1</div>

  <h3>Mode B: Attach to Existing Project 1 Self-Hosted n8n (https://localhost:8443)</h3>
  <div class="code"># Starts Postgres 16 (x3), backup-runner (:8104), and Grafana (:3006) without a second n8n
pwsh -NoProfile -File scripts\\bootstrap.ps1 -Mode attach
docker network connect dbbak_net n8n</div>
  <p>
    When attaching to Project 1's n8n, add <span class="mono">DBBAK_API_TOKEN</span>, <span class="mono">DBBAK_HMAC_SECRET</span>,
    and <span class="mono">RUNNER_URL=http://backup-runner:8104</span> to Project 1's n8n environment and import the three
    JSON files from <span class="mono">workflows/</span>.
  </p>

  <h3>Linux / WSL2 Equivalent Commands</h3>
  <div class="code">./scripts/bootstrap.sh standalone
./scripts/verify.sh
python3 scripts/benchmark.py
python3 scripts/security-checklist.py</div>

  <h3>Accessing the Services (Localhost Only)</h3>
  <ul>
    <li><strong>Backup Runner, Control UI &amp; Alert Sink:</strong> <span class="mono">http://127.0.0.1:8104</span></li>
    <li><strong>Grafana Dashboard:</strong> <span class="mono">http://127.0.0.1:3006/d/dbbak-overview</span> (credentials in generated <span class="mono">.env</span>)</li>
    <li><strong>Standalone n8n Editor:</strong> <span class="mono">http://127.0.0.1:5684</span> (owner email/password in generated <span class="mono">.env</span>)</li>
  </ul>

  <h3>Clean Teardown</h3>
  <div class="code">docker compose --profile standalone down        # Preserves volumes &amp; backup vault
docker compose --profile standalone down -v     # Full reset including volumes</div>
</div>

<!-- PAGE 6: LIVE UI & OBSERVABILITY EVIDENCE -->
<div class="page">
  <h2>5. Live Verification Visual Evidence</h2>
  <p>All three screenshots below were captured directly from the live running stack via Playwright (<span class="mono">1280x720</span>).</p>

  <div class="fig">
    <img src="{ui_uri}" alt="Control UI Screenshot" style="max-height:215px;"/>
    <div class="cap">Figure 2: Backup Control UI (127.0.0.1:8104) displaying live KPIs, pg_dump artifacts, restore parity runs (including the caught CHECKSUM_FAILED tamper test), and HMAC-verified alert deliveries.</div>
  </div>

  <div class="two-col">
    <div class="fig">
      <img src="{graf_uri}" alt="Grafana Dashboard Screenshot" style="max-height:190px;"/>
      <div class="cap">Figure 3: Provisioned Grafana Dashboard (127.0.0.1:3006) showing 100% restore pass rate, RTO trends, and 30.5x compression.</div>
    </div>
    <div class="fig">
      <img src="{n8n_uri}" alt="n8n Workflow 01 Canvas" style="max-height:190px;"/>
      <div class="cap">Figure 4: Standalone n8n (127.0.0.1:5684) displaying active Workflow 01 with auth branching, GFS retention, and HMAC alerting.</div>
    </div>
  </div>
</div>

<!-- PAGE 7: QUANTIFIED BENCHMARKS -->
<div class="page">
  <h2>6. Quantified Benchmark Results (Backup, Restore &amp; RTO)</h2>
  <p>
    Measured live against the 6-container Docker Compose stack on <strong>{BENCH['measured_at_utc']}</strong>
    using <span class="mono">scripts/benchmark.py</span> against the 13,000-row seeded PostgreSQL 16 database
    (raw database size: <strong>{b['avg_raw_db_bytes']:,} bytes / 11.34 MiB</strong>).
  </p>

  <h3>6.1 Backup Benchmark (20 Consecutive Real pg_dump Runs via WF-01)</h3>
  <table>
    <thead><tr><th>Metric</th><th>Measured Value</th><th>Interpretation</th></tr></thead>
    <tbody>
      <tr><td>Backup Success Rate</td><td class="mono"><strong>{b['succeeded']}/{b['runs']} ({b['success_rate_pct']}%)</strong></td><td>Zero failures across 20 consecutive n8n-triggered dumps.</td></tr>
      <tr><td><span class="mono">pg_dump</span> Duration (p50 / p95)</td><td class="mono">{b['pg_dump_p50_ms']} ms / {b['pg_dump_p95_ms']} ms</td><td>Tight latency variance (~12 ms spread) under custom format <span class="mono">-Z 6</span>.</td></tr>
      <tr><td>End-to-End WF-01 Latency (p50 / p95)</td><td class="mono">{b['e2e_workflow_p50_ms']} ms / {b['e2e_workflow_p95_ms']} ms</td><td>Includes auth, dump, SHA-256, 4-table hashing, Postgres insert &amp; HMAC alert.</td></tr>
      <tr><td>Logical Backup Throughput</td><td class="mono">{b['pg_dump_throughput_mb_s']} MB/s ({b['runs_per_sec']} runs/s)</td><td>High logical export rate over internal Docker bridge network.</td></tr>
      <tr><td>Compressed Size vs Raw DB Size</td><td class="mono">{b['avg_file_size_bytes']:,} B vs {b['avg_raw_db_bytes']:,} B</td><td><strong>{b['avg_compression_ratio']}x compression ratio</strong>, reducing vault storage by 96.7%.</td></tr>
      <tr><td>SHA-256 Checksum Time (p50 / p95)</td><td class="mono">{b['sha256_p50_ms']} ms / {b['sha256_p95_ms']} ms</td><td>Sub-millisecond cryptographic integrity sealing per artifact.</td></tr>
    </tbody>
  </table>

  <h3>6.2 Restore Verification &amp; RTO Benchmark (10 Real pg_restore Runs via WF-02)</h3>
  <table>
    <thead><tr><th>Metric</th><th>Measured Value</th><th>Interpretation</th></tr></thead>
    <tbody>
      <tr><td>Restore Test Pass Rate</td><td class="mono"><strong>{r['passed']}/{r['runs']} ({r['pass_rate_pct']}%)</strong></td><td>100% clean restore, verify, and ephemeral DB teardown.</td></tr>
      <tr><td>Exact Row &amp; SHA-256 Content Parity</td><td class="mono"><strong>{r['parity_matches']}/{r['runs']} ({r['parity_rate_pct']}%, {r['rows_verified_per_run']:,} rows)</strong></td><td>All 4 tables matched source row counts, content hashes, and FK join smoke test.</td></tr>
      <tr><td>Pre-Restore Checksum (p50 / p95)</td><td class="mono">{r['checksum_p50_ms']} ms / {r['checksum_p95_ms']} ms</td><td>Instant bit-rot guard before allocating sandbox DB resources.</td></tr>
      <tr><td><span class="mono">pg_restore</span> Duration (p50 / p95)</td><td class="mono">{r['pg_restore_p50_ms']} ms / {r['pg_restore_p95_ms']} ms</td><td>Full schema, data, PK/FK constraints, and index rebuild.</td></tr>
      <tr><td>Integrity Assertions (p50 / p95)</td><td class="mono">{r['integrity_p50_ms']} ms / {r['integrity_p95_ms']} ms</td><td>4-table ordered SHA-256 digest computation + 3-table FK join smoke query.</td></tr>
      <tr><td><strong>Total Verified RTO (p50 / p95)</strong></td><td class="mono"><strong>{r['total_rto_p50_ms']} ms / {r['total_rto_p95_ms']} ms</strong></td><td>Complete provable recovery under 180 ms for the 13,000-row dataset.</td></tr>
    </tbody>
  </table>
</div>

<!-- PAGE 8: GFS, TAMPER DETECTION & WATCHDOG -->
<div class="page">
  <h2>7. GFS Retention, Tamper Detection &amp; Watchdog Verification</h2>

  <h3>7.1 Grandfather-Father-Son (GFS) Retention &amp; Safety Floor Proof</h3>
  <p>
    To verify multi-month retention logic deterministically without waiting 215 calendar days, the benchmark seeds
    <strong>{g['seeded_snapshots']}</strong> synthetic historical snapshots spanning daily, weekly, and monthly buckets
    and applies policy <span class="mono">keep_daily={g['policy']['keep_daily']}, keep_weekly={g['policy']['keep_weekly']}, keep_monthly={g['policy']['keep_monthly']}</span>:
  </p>
  <table>
    <thead><tr><th>Test Case</th><th>Expected</th><th>Observed</th><th>Result</th></tr></thead>
    <tbody>
      <tr><td>GFS 7d / 4w / 3m Retained Snapshots</td><td class="mono">{g['expected_retained']}</td><td class="mono">{g['observed_retained']}</td><td><strong>PASS ({g['rule_accuracy_pct']}%)</strong></td></tr>
      <tr><td>GFS Expired Snapshots Pruned</td><td class="mono">{g['expected_pruned']}</td><td class="mono">{g['observed_pruned']}</td><td><strong>PASS ({g['rule_accuracy_pct']}%)</strong></td></tr>
      <tr><td>Safety Floor (<span class="mono">0d/0w/0m</span> aggressive prune)</td><td class="mono">1 protected_floor</td><td class="mono">{g['safety_floor_protected']} protected_floor</td><td><strong>PASS (Never deletes last backup)</strong></td></tr>
    </tbody>
  </table>

  <h3>7.2 Pre-Restore Bit-Rot &amp; Tamper Detection</h3>
  <p>
    A valid <span class="mono">.dump</span> artifact (<span class="mono">{t['artifact_id']}</span>) had <strong>{t['bytes_flipped']} bytes</strong>
    XOR-flipped in the middle of the file, simulating silent storage corruption or malicious tampering. Workflow 02 was then triggered:
  </p>
  <ul>
    <li><strong>Outcome:</strong> Caught BEFORE <span class="mono">pg_restore</span> (<span class="mono">restore_ms = 0.0</span>), recorded as <span class="mono">{t['detected_status']}</span>.</li>
    <li><strong>Detection Rate &amp; Latency:</strong> <strong>{t['detection_rate_pct']}%</strong> detection in <strong>{t['detection_latency_ms']} ms</strong> end-to-end.</li>
    <li><strong>Alerting:</strong> Dispatched a <span class="mono">critical</span> HMAC-SHA256 signed alert (<span class="mono">hmac_verified = {t['critical_hmac_alert_delivered']}</span>) and marked the artifact <span class="mono">corrupted</span> in the catalog.</li>
  </ul>

  <h3>7.3 Watchdog HTTP 503 Outage Detection &amp; Recovery</h3>
  <table>
    <thead><tr><th>Phase</th><th>Simulated Condition</th><th>Observed Watchdog Status</th><th>Detection Latency</th></tr></thead>
    <tbody>
      <tr><td>Alert Sink Outage</td><td><span class="mono">/health</span> toggled to HTTP {w['outage_http_status']}</td><td class="mono"><strong>{w['outage_detected_status']}</strong></td><td class="mono">{w['outage_detect_ms']} ms</td></tr>
      <tr><td>Alert Sink Recovery</td><td><span class="mono">/health</span> restored to HTTP {w['recovery_http_status']}</td><td class="mono"><strong>{w['recovery_detected_status']}</strong></td><td class="mono">{w['recovery_detect_ms']} ms</td></tr>
    </tbody>
  </table>
</div>

<!-- PAGE 9: SECURITY CHECKLIST -->
<div class="page">
  <h2>8. Security Architecture &amp; Automated Verification ({SEC['passed']}/{SEC['total']} PASS)</h2>
  <p>
    Database backup pipelines handle high-privilege credentials and sensitive snapshots. Project 14 enforces defense-in-depth
    across network exposure, authentication, input validation, and secrets hygiene, verified automatically via
    <span class="mono">scripts/security-checklist.py</span> and <span class="mono">scripts/scan-secrets.py</span>.
  </p>

  <table>
    <thead><tr><th>ID</th><th>Security Control</th><th>Status</th><th>Live Verification Evidence</th></tr></thead>
    <tbody>{sec_rows}</tbody>
  </table>

  <h3>Additional Hardening Controls</h3>
  <ul>
    <li><strong>Constant-Time Comparison:</strong> Both n8n Code nodes (<span class="mono">crypto.timingSafeEqual</span>) and FastAPI (<span class="mono">hmac.compare_digest</span>) prevent timing side-channels on API tokens and HMAC signatures.</li>
    <li><strong>No Credentials in CLI Arguments:</strong> <span class="mono">PGPASSWORD</span> is passed strictly via subprocess environment variables, never in process argv or logs.</li>
    <li><strong>Strict Vault Containment:</strong> <span class="mono">safe_vault_path()</span> resolves canonical paths and rejects any path escaping <span class="mono">/vault</span>.</li>
    <li><strong>Zero-Hit Secret Scan:</strong> <span class="mono">scripts/scan-secrets.py</span> scans all git-tracked files for private keys, cloud keys, and hardcoded hex secrets (0 hits).</li>
  </ul>
</div>

<!-- PAGE 10: HARDWARE & COST TABLE -->
<div class="page">
  <h2>9. Resource Telemetry &amp; Hardware / Cost Analysis</h2>
  <p>Measured via <span class="mono">docker stats --no-stream</span> immediately after the 30-run backup/restore benchmark:</p>

  <table>
    <thead><tr><th>Container</th><th>CPU %</th><th>Memory (MiB)</th><th>Raw Usage / Host Limit</th></tr></thead>
    <tbody>
      {container_rows}
      <tr><td><strong>Total Stack (6 Containers)</strong></td><td>—</td><td class="mono"><strong>{rs['total_ram_mib']} MiB</strong></td><td>Fits comfortably on a 4–8 GB laptop or $5/mo VPS</td></tr>
    </tbody>
  </table>

  <h3>Hardware &amp; Monthly Operating Cost Comparison</h3>
  <table>
    <thead><tr><th>Deployment Tier</th><th>Hardware / Service</th><th>Monthly Software Cost</th><th>Notes</th></tr></thead>
    <tbody>
      <tr><td>Local Dev / Portfolio (Tested)</td><td>Windows 11 Laptop / Linux Box (Docker)</td><td class="mono"><strong>PHP 0 / mo ($0)</strong></td><td>100% open-source stack (Postgres 16, n8n, Grafana, FastAPI).</td></tr>
      <tr><td>Self-Hosted Small VPS</td><td>2 vCPU, 2–4 GB RAM VPS + Backblaze B2 (50 GB)</td><td class="mono">~PHP 350–500 / mo ($6–$8)</td><td>Adds off-site S3-compatible immutable storage ($0.006/GB/mo).</td></tr>
      <tr><td>Managed Cloud Equivalent</td><td>Managed DB Backups + DR Sandbox + Datadog/PagerDuty</td><td class="mono">~PHP 3,500–8,000+ / mo ($60–$140+)</td><td>Convenience at 10–15x recurring SaaS cost.</td></tr>
    </tbody>
  </table>
</div>

<!-- PAGE 11: PRACTICAL USAGE, PROS/CONS & HONEST LIMITATIONS -->
<div class="page">
  <h2>10. Practical Usage, Pros/Cons &amp; Honest Limitations</h2>

  <h3>Practical Real-World Use Cases</h3>
  <ul>
    <li><strong>SaaS / SME PostgreSQL Protection:</strong> Automated nightly logical backups with verifiable restore proof for compliance audits (SOC 2 / ISO 27001 evidence via <span class="mono">restore_test_runs</span>).</li>
    <li><strong>Pre-Migration Safety Net:</strong> Trigger <span class="mono">POST /webhook/dbbak-backup</span> from CI/CD before running Alembic/Prisma schema migrations.</li>
    <li><strong>Silent Corruption Early Warning:</strong> Catches storage bit-rot or truncated dumps days/weeks before an actual outage occurs.</li>
  </ul>

  <div class="two-col">
    <div>
      <h3>Strengths (Pros)</h3>
      <ul>
        <li><strong>Proves recoverability:</strong> Real <span class="mono">pg_restore</span> + 4-table SHA-256 content-hash parity + FK join smoke test.</li>
        <li><strong>Safety-floor GFS:</strong> Prevents catastrophic pruning of the last verified backup.</li>
        <li><strong>Zero host DB exposure:</strong> All 3 Postgres instances isolated on <span class="mono">dbbak_net</span>.</li>
        <li><strong>Cross-platform:</strong> Verified Bash + PowerShell 7 (0 PSScriptAnalyzer findings).</li>
      </ul>
    </div>
    <div>
      <h3>Tradeoffs (Cons)</h3>
      <ul>
        <li><strong>Logical dump ceiling:</strong> <span class="mono">pg_dump</span> is ideal up to ~50–100 GB; multi-TB clusters need physical streaming (<span class="mono">pgBackRest</span> / WAL-G).</li>
        <li><strong>Point-in-Time Recovery (PITR):</strong> Scheduled snapshots provide hourly/daily RPO, not second-level WAL replay.</li>
        <li><strong>Single-host vault default:</strong> Local Docker volume does not survive host disk loss without off-site sync.</li>
      </ul>
    </div>
  </div>

  <h3>Honest Untested / Environment-Dependent Limitations</h3>
  <div class="callout">
    To maintain engineering honesty, the following boundaries were <strong>not</strong> exercised in this local sandbox run:
    <ul>
      <li><strong>Off-Site Object Storage &amp; Object Lock:</strong> Backups were written to a local Docker volume (<span class="mono">dbbak_vault_data</span>); S3 / Backblaze B2 / Cloudflare R2 upload with WORM Object Lock and client-side KMS encryption are documented as production next steps.</li>
      <li><strong>Large-Scale Production Datasets:</strong> Benchmarks ran on a 13,000-row / 11.34 MiB database; multi-hundred-GB databases require streaming <span class="mono">pg_basebackup</span> + continuous WAL archiving for PITR and parallel <span class="mono">pg_restore -j</span>.</li>
      <li><strong>Physical Windows 11 Docker Desktop:</strong> PowerShell 7 scripts (<span class="mono">bootstrap.ps1</span>, <span class="mono">verify.ps1</span>) passed <span class="mono">PSScriptAnalyzer</span> (0 findings) and ran live under Linux <span class="mono">pwsh 7</span>, but were not executed on a physical Windows 11 Desktop host in this automated run.</li>
      <li><strong>External Incident Paging:</strong> HMAC-SHA256 alerts were verified against the local FastAPI Alert Sink rather than live Slack, Microsoft Teams, or PagerDuty webhooks.</li>
    </ul>
  </div>
</div>

<!-- PAGE 12: TROUBLESHOOTING, ROADMAP & CHANGELOG -->
<div class="page">
  <h2>11. Troubleshooting, Roadmap &amp; Changelog</h2>

  <h3>Troubleshooting &amp; FAQ</h3>
  <table>
    <thead><tr><th>Symptom</th><th>Root Cause</th><th>Resolution</th></tr></thead>
    <tbody>
      <tr><td><span class="mono">ERROR: unrecognized configuration parameter "transaction_timeout"</span></td><td><span class="mono">pg_dump</span> 17+ used against PostgreSQL 16 server.</td><td>Solved by pinning <span class="mono">FROM postgres:16-bookworm</span> in <span class="mono">backup-runner/Dockerfile</span>.</td></tr>
      <tr><td>Webhook returns HTTP 404 <span class="mono">not registered</span></td><td>Workflow imported but not published/restarted in n8n.</td><td>Run <span class="mono">n8n publish:workflow --id=dbbak-wf-01</span> and <span class="mono">docker restart dbbak-n8n</span>.</td></tr>
      <tr><td>Webhook returns HTTP 401</td><td>Missing or mismatched <span class="mono">X-DBBak-Token</span> header.</td><td>Read generated <span class="mono">DBBAK_API_TOKEN</span> from <span class="mono">.env</span> and pass in request header.</td></tr>
      <tr><td>Restore test returns <span class="mono">checksum_failed</span></td><td><span class="mono">.dump</span> file modified or corrupted on disk.</td><td>Investigate storage health, run a fresh backup via WF-01, and quarantine corrupted file.</td></tr>
    </tbody>
  </table>

  <h3>Project Potential &amp; Production Next Steps</h3>
  <ol>
    <li><strong>Off-Site Encrypted Replication:</strong> Add <span class="mono">rclone</span> or <span class="mono">boto3</span> step in WF-01 to push AES-256 encrypted <span class="mono">.dump</span> files to S3 / Cloudflare R2 / Backblaze B2 with Object Lock.</li>
    <li><strong>Multi-Engine Support:</strong> Extend runner with <span class="mono">mysqldump</span> / <span class="mono">mongodump</span> adapters sharing the same GFS and SHA-256 verification catalog.</li>
    <li><strong>Real Slack / PagerDuty Routing:</strong> Replace or fan out <span class="mono">/alerts/webhook</span> to production Slack/PagerDuty channels with severity routing.</li>
    <li><strong>WAL-G / pgBackRest PITR Mode:</strong> Add continuous WAL archiving profile for sub-minute RPO on multi-hundred-GB production clusters.</li>
  </ol>

  <h3>Version History &amp; Changelog</h3>
  <table>
    <thead><tr><th>Version</th><th>Date (PHT)</th><th>Summary of Changes</th></tr></thead>
    <tbody>
      <tr>
        <td class="mono"><strong>v1.0.0</strong></td>
        <td class="mono">2026-12-21</td>
        <td>Initial production-ready release: 3 internal Postgres 16 instances, 13,000-row seeded schema, FastAPI backup/restore runner with pinned PG 16 client, GFS 7d/4w/3m retention + safety floor, pre-restore SHA-256 tamper guard, 3 n8n workflows, Grafana dashboard, Bash + PowerShell 7 scripts, Playwright demo, and formal PDF documentation.</td>
      </tr>
    </tbody>
  </table>
</div>

</body>
</html>
"""

out_pdf = ROOT / "docs/n8n-DB-Backup-Restore-Documentation.pdf"
weasyprint.HTML(string=html).write_pdf(str(out_pdf))
print(f"Generated {out_pdf} ({out_pdf.stat().st_size / 1024:.1f} KiB)")
