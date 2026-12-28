#!/usr/bin/env python3
"""
Project 14: n8n Automated Database Backups & Restore Test
FastAPI Backup/Restore Runner, Control UI & HMAC-SHA256 Alert Sink.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

app = FastAPI(title="n8n DB Backup & Restore Runner", version="1.0.0")

SOURCE_PG = dict(
    host=os.environ.get("SOURCE_PG_HOST", "dbbak-source-pg"),
    port=int(os.environ.get("SOURCE_PG_PORT", "5432")),
    dbname=os.environ.get("SOURCE_PG_DB", "app_prod"),
    user=os.environ.get("SOURCE_PG_USER", "app_reader"),
    password=os.environ.get("SOURCE_PG_PASSWORD", ""),
)
RESTORE_PG = dict(
    host=os.environ.get("RESTORE_PG_HOST", "dbbak-restore-pg"),
    port=int(os.environ.get("RESTORE_PG_PORT", "5432")),
    dbname=os.environ.get("RESTORE_PG_DB", "restore_admin"),
    user=os.environ.get("RESTORE_PG_USER", "restore_tester"),
    password=os.environ.get("RESTORE_PG_PASSWORD", ""),
)
META_PG = dict(
    host=os.environ.get("META_PG_HOST", "dbbak-meta-pg"),
    port=int(os.environ.get("META_PG_PORT", "5432")),
    dbname=os.environ.get("META_PG_DB", "dbbak_meta"),
    user=os.environ.get("META_PG_USER", "dbbak_admin"),
    password=os.environ.get("META_PG_PASSWORD", ""),
)

VAULT_DIR = Path(os.environ.get("VAULT_DIR", "/vault"))
VAULT_DIR.mkdir(parents=True, exist_ok=True)

DBBAK_HMAC_SECRET = os.environ.get("DBBAK_HMAC_SECRET", "")
DBBAK_API_TOKEN = os.environ.get("DBBAK_API_TOKEN", "")
GFS_KEEP_DAILY = int(os.environ.get("GFS_KEEP_DAILY", "7"))
GFS_KEEP_WEEKLY = int(os.environ.get("GFS_KEEP_WEEKLY", "4"))
GFS_KEEP_MONTHLY = int(os.environ.get("GFS_KEEP_MONTHLY", "3"))
RPO_MAX_AGE_MINUTES = int(os.environ.get("RPO_MAX_AGE_MINUTES", "1440"))
RESTORE_TEST_MAX_AGE_MINUTES = int(os.environ.get("RESTORE_TEST_MAX_AGE_MINUTES", "10080"))
N8N_INTERNAL_WEBHOOK_BASE = os.environ.get("N8N_INTERNAL_WEBHOOK_BASE", "http://dbbak-n8n:5678")

TRACKED_TABLES = [
    ("customers", "customer_id"),
    ("orders", "order_id"),
    ("invoices", "invoice_id"),
    ("audit_events", "event_id"),
]

ARTIFACT_ID_RE = re.compile(r"^[a-zA-Z0-9._-]{3,80}$")

STATE = {"alert_sink_outage": False}


def pg_connect(cfg: dict[str, Any], dbname: Optional[str] = None, autocommit: bool = False):
    params = dict(cfg)
    if dbname:
        params["dbname"] = dbname
    return psycopg.connect(**params, autocommit=autocommit)


def require_api_token(x_dbbak_token: Optional[str]):
    if not x_dbbak_token or not hmac.compare_digest(x_dbbak_token, DBBAK_API_TOKEN):
        raise HTTPException(status_code=401, detail="Missing or invalid X-DBBak-Token")


def validate_artifact_id(artifact_id: str) -> str:
    if artifact_id == "latest":
        return artifact_id
    if (
        not ARTIFACT_ID_RE.match(artifact_id)
        or ".." in artifact_id
        or "/" in artifact_id
        or "\\" in artifact_id
    ):
        raise HTTPException(status_code=400, detail="Invalid artifact_id format")
    return artifact_id


def safe_vault_path(file_name: str) -> Path:
    if "/" in file_name or "\\" in file_name or ".." in file_name:
        raise HTTPException(status_code=400, detail="Invalid file path")
    resolved = (VAULT_DIR / file_name).resolve()
    if resolved.parent != VAULT_DIR.resolve():
        raise HTTPException(status_code=400, detail="Path traversal blocked")
    return resolved


def sha256_file(path: Path) -> tuple[str, float]:
    t0 = time.perf_counter()
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest(), round((time.perf_counter() - t0) * 1000.0, 2)


def compute_db_manifest(conn) -> tuple[dict[str, int], dict[str, str], int]:
    counts: dict[str, int] = {}
    hashes: dict[str, str] = {}
    total_rows = 0
    with conn.cursor() as cur:
        for table, pk in TRACKED_TABLES:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            cnt = int(cur.fetchone()[0])
            counts[table] = cnt
            total_rows += cnt

            h = hashlib.sha256()
            cur.execute(f"SELECT md5(t::text) FROM {table} t ORDER BY {pk}")
            for (row_md5,) in cur:
                h.update(row_md5.encode("ascii"))
                h.update(b"\n")
            hashes[table] = h.hexdigest()
    return counts, hashes, total_rows


class BackupRequest(BaseModel):
    label: str = Field(default="scheduled", max_length=32)


class RetentionRequest(BaseModel):
    keep_daily: int = Field(default=GFS_KEEP_DAILY, ge=0, le=365)
    keep_weekly: int = Field(default=GFS_KEEP_WEEKLY, ge=0, le=52)
    keep_monthly: int = Field(default=GFS_KEEP_MONTHLY, ge=0, le=60)
    dry_run: bool = False
    only_synthetic: bool = False


class SeedSyntheticRequest(BaseModel):
    days: int = Field(default=95, ge=5, le=365)
    count: int = Field(default=30, ge=5, le=90)


class RestoreTestRequest(BaseModel):
    artifact_id: str = Field(default="latest", max_length=120)


class AlertSinkModeRequest(BaseModel):
    outage: bool


@app.get("/health")
def health():
    if STATE["alert_sink_outage"]:
        return JSONResponse(status_code=503, content={"status": "unavailable", "reason": "simulated_503_outage"})
    return {"status": "ok", "service": "backup-runner", "version": "1.0.0"}


@app.post("/api/admin/alert-sink-mode")
def set_alert_sink_mode(payload: AlertSinkModeRequest, x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    STATE["alert_sink_outage"] = payload.outage
    return {"alert_sink_outage": STATE["alert_sink_outage"]}


@app.post("/api/backup/run")
def run_backup(payload: BackupRequest = BackupRequest(), x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    now = datetime.now(timezone.utc)
    artifact_id = f"bak-{now.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:6]}"
    file_name = f"{artifact_id}.dump"
    dump_path = safe_vault_path(file_name)

    env = dict(os.environ)
    env["PGPASSWORD"] = SOURCE_PG["password"]

    t0 = time.perf_counter()
    cmd = [
        "pg_dump",
        "--format=custom",
        "--compress=6",
        "--no-owner",
        "--no-privileges",
        "-h", SOURCE_PG["host"],
        "-p", str(SOURCE_PG["port"]),
        "-U", SOURCE_PG["user"],
        "-d", SOURCE_PG["dbname"],
        "-f", str(dump_path),
    ]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    if proc.returncode != 0 or not dump_path.exists():
        raise HTTPException(status_code=500, detail=f"pg_dump failed: {proc.stderr.strip()}")

    digest, checksum_ms = sha256_file(dump_path)
    file_size = dump_path.stat().st_size

    with pg_connect(SOURCE_PG) as sconn:
        with sconn.cursor() as cur:
            cur.execute("SELECT pg_database_size(current_database())")
            raw_db_bytes = int(cur.fetchone()[0])
        table_counts, table_hashes, total_rows = compute_db_manifest(sconn)

    compression_ratio = round(raw_db_bytes / max(file_size, 1), 2)

    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO backup_artifacts (
                    artifact_id, database_name, file_name, file_path, backup_format,
                    status, file_size_bytes, raw_db_bytes, compression_ratio,
                    sha256, duration_ms, checksum_ms, table_counts_json,
                    table_hashes_json, total_rows, retention_tier, is_synthetic, created_at
                ) VALUES (
                    %s, %s, %s, %s, 'pg_dump_custom_c6',
                    'completed', %s, %s, %s,
                    %s, %s, %s, %s::jsonb,
                    %s::jsonb, %s, 'daily', FALSE, %s
                )
                """,
                (
                    artifact_id, SOURCE_PG["dbname"], file_name, str(dump_path),
                    file_size, raw_db_bytes, compression_ratio,
                    digest, duration_ms, checksum_ms, json.dumps(table_counts),
                    json.dumps(table_hashes), total_rows, now,
                ),
            )
        mconn.commit()

    return {
        "status": "completed",
        "artifact_id": artifact_id,
        "database_name": SOURCE_PG["dbname"],
        "file_name": file_name,
        "file_size_bytes": file_size,
        "raw_db_bytes": raw_db_bytes,
        "compression_ratio": compression_ratio,
        "sha256": digest,
        "duration_ms": duration_ms,
        "checksum_ms": checksum_ms,
        "total_rows": total_rows,
        "table_counts": table_counts,
        "table_hashes": table_hashes,
        "created_at": now.isoformat(),
    }


@app.post("/api/retention/apply")
def apply_retention(payload: RetentionRequest = RetentionRequest(), x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    run_id = f"ret-{uuid.uuid4().hex[:10]}"

    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            if payload.only_synthetic:
                cur.execute(
                    """
                    SELECT artifact_id, file_name, file_size_bytes, created_at
                    FROM backup_artifacts
                    WHERE status = 'completed' AND is_synthetic = TRUE
                    ORDER BY created_at DESC
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT artifact_id, file_name, file_size_bytes, created_at
                    FROM backup_artifacts
                    WHERE status = 'completed'
                    ORDER BY created_at DESC
                    """
                )
            rows = cur.fetchall()

        if not rows:
            return {
                "run_id": run_id,
                "evaluated": 0,
                "retained": 0,
                "pruned": 0,
                "protected_floor": 0,
                "decisions": [],
            }

        daily_keys: list[str] = []
        weekly_keys: list[str] = []
        monthly_keys: list[str] = []
        decisions = []

        for aid, fname, fsize, created_at in rows:
            dt = created_at.astimezone(timezone.utc)
            d_key = dt.strftime("%Y-%m-%d")
            iso_yr, iso_wk, _ = dt.isocalendar()
            w_key = f"{iso_yr}-W{iso_wk:02d}"
            m_key = dt.strftime("%Y-%m")

            keep_tier = None
            reason = ""
            if d_key not in daily_keys and len(daily_keys) < payload.keep_daily:
                daily_keys.append(d_key)
                keep_tier = "daily"
                reason = f"Retained under GFS daily slot ({len(daily_keys)}/{payload.keep_daily}, {d_key})"
            elif w_key not in weekly_keys and len(weekly_keys) < payload.keep_weekly:
                weekly_keys.append(w_key)
                keep_tier = "weekly"
                reason = f"Retained under GFS weekly slot ({len(weekly_keys)}/{payload.keep_weekly}, {w_key})"
            elif m_key not in monthly_keys and len(monthly_keys) < payload.keep_monthly:
                monthly_keys.append(m_key)
                keep_tier = "monthly"
                reason = f"Retained under GFS monthly slot ({len(monthly_keys)}/{payload.keep_monthly}, {m_key})"

            if keep_tier:
                decisions.append({
                    "artifact_id": aid,
                    "file_name": fname,
                    "file_size_bytes": fsize,
                    "decision": "retained",
                    "tier_matched": keep_tier,
                    "reason": reason,
                })
            else:
                decisions.append({
                    "artifact_id": aid,
                    "file_name": fname,
                    "file_size_bytes": fsize,
                    "decision": "pruned",
                    "tier_matched": "expired",
                    "reason": f"Exceeded GFS policy (daily={payload.keep_daily}, weekly={payload.keep_weekly}, monthly={payload.keep_monthly})",
                })

        retained_count = sum(1 for d in decisions if d["decision"] == "retained")
        if retained_count == 0 and decisions:
            decisions[0]["decision"] = "protected_floor"
            decisions[0]["tier_matched"] = "safety_floor"
            decisions[0]["reason"] = "Safety floor: refusing to delete the last remaining verified backup"

        pruned_bytes = 0
        with mconn.cursor() as cur:
            for d in decisions:
                if not payload.dry_run:
                    if d["decision"] == "pruned":
                        fpath = safe_vault_path(d["file_name"])
                        if fpath.exists():
                            fpath.unlink()
                        pruned_bytes += d["file_size_bytes"]
                        cur.execute(
                            "UPDATE backup_artifacts SET status = 'pruned', pruned_at = NOW() WHERE artifact_id = %s",
                            (d["artifact_id"],),
                        )
                    elif d["decision"] in ("retained", "protected_floor"):
                        cur.execute(
                            "UPDATE backup_artifacts SET retention_tier = %s WHERE artifact_id = %s",
                            (d["tier_matched"], d["artifact_id"]),
                        )
                    cur.execute(
                        """
                        INSERT INTO retention_prune_log (
                            run_id, artifact_id, decision, tier_matched, reason, file_size_bytes
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            run_id, d["artifact_id"], d["decision"],
                            d["tier_matched"], d["reason"], d["file_size_bytes"],
                        ),
                    )
        mconn.commit()

    return {
        "run_id": run_id,
        "policy": {
            "keep_daily": payload.keep_daily,
            "keep_weekly": payload.keep_weekly,
            "keep_monthly": payload.keep_monthly,
        },
        "evaluated": len(decisions),
        "retained": sum(1 for d in decisions if d["decision"] == "retained"),
        "protected_floor": sum(1 for d in decisions if d["decision"] == "protected_floor"),
        "pruned": sum(1 for d in decisions if d["decision"] == "pruned"),
        "pruned_bytes": pruned_bytes,
        "decisions": decisions,
    }


@app.post("/api/retention/seed-synthetic")
def seed_synthetic(payload: SeedSyntheticRequest = SeedSyntheticRequest(), x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    now = datetime.now(timezone.utc).replace(hour=2, minute=0, second=0, microsecond=0)
    day_offsets = (
        list(range(0, 10))
        + [10, 11, 12, 14, 21, 28, 35, 42, 49, 56]
        + [65, 75, 92, 105, 123, 135, 154, 165, 185, 215]
    )[: payload.count]

    seeded_ids = []
    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute("SELECT file_name FROM backup_artifacts WHERE is_synthetic = TRUE")
            for (fn,) in cur.fetchall():
                fp = safe_vault_path(fn)
                if fp.exists():
                    fp.unlink()
            cur.execute("DELETE FROM backup_artifacts WHERE is_synthetic = TRUE")

            for idx, off in enumerate(day_offsets):
                ts = now - timedelta(days=off)
                aid = f"syn-{ts.strftime('%Y%m%d')}-{idx:02d}"
                fname = f"{aid}.dump"
                fpath = safe_vault_path(fname)
                content = f"SYNTHETIC-GFS-SNAPSHOT-{aid}".encode("utf-8")
                fpath.write_bytes(content)
                digest = hashlib.sha256(content).hexdigest()
                cur.execute(
                    """
                    INSERT INTO backup_artifacts (
                        artifact_id, database_name, file_name, file_path, backup_format,
                        status, file_size_bytes, raw_db_bytes, compression_ratio,
                        sha256, duration_ms, checksum_ms, total_rows, retention_tier,
                        is_synthetic, created_at
                    ) VALUES (
                        %s, %s, %s, %s, 'synthetic_gfs_test',
                        'completed', %s, %s, 1.0,
                        %s, 1.0, 0.1, 13000, 'daily',
                        TRUE, %s
                    )
                    """,
                    (aid, SOURCE_PG["dbname"], fname, str(fpath), len(content), len(content), digest, ts),
                )
                seeded_ids.append({"artifact_id": aid, "created_at": ts.isoformat()})
        mconn.commit()

    return {"seeded": len(seeded_ids), "artifacts": seeded_ids}


@app.delete("/api/retention/clean-synthetic")
def clean_synthetic(x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute("SELECT file_name FROM backup_artifacts WHERE is_synthetic = TRUE")
            for (fn,) in cur.fetchall():
                fp = safe_vault_path(fn)
                if fp.exists():
                    fp.unlink()
            cur.execute("DELETE FROM backup_artifacts WHERE is_synthetic = TRUE")
            deleted = cur.rowcount
        mconn.commit()
    return {"deleted_synthetic": deleted}


@app.post("/api/artifacts/{artifact_id}/corrupt")
def corrupt_artifact(artifact_id: str, x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    validate_artifact_id(artifact_id)
    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute("SELECT file_name, sha256 FROM backup_artifacts WHERE artifact_id = %s", (artifact_id,))
            row = cur.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Artifact not found")
    fpath = safe_vault_path(row[0])
    if not fpath.exists():
        raise HTTPException(status_code=404, detail="Artifact file missing from vault")

    raw = bytearray(fpath.read_bytes())
    mid = max(0, len(raw) // 2 - 8)
    for i in range(mid, min(mid + 16, len(raw))):
        raw[i] ^= 0xFF
    fpath.write_bytes(bytes(raw))
    new_sha, _ = sha256_file(fpath)
    return {
        "artifact_id": artifact_id,
        "original_sha256": row[1],
        "corrupted_sha256": new_sha,
        "bytes_flipped": 16,
    }


@app.post("/api/restore-test/run")
def run_restore_test(payload: RestoreTestRequest = RestoreTestRequest(), x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    aid_req = validate_artifact_id(payload.artifact_id)
    run_id = f"rst-{uuid.uuid4().hex[:10]}"

    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            if aid_req == "latest":
                cur.execute(
                    """
                    SELECT artifact_id, file_name, sha256, table_counts_json, table_hashes_json, total_rows
                    FROM backup_artifacts
                    WHERE status = 'completed' AND is_synthetic = FALSE
                    ORDER BY created_at DESC
                    LIMIT 1
                    """
                )
            else:
                cur.execute(
                    """
                    SELECT artifact_id, file_name, sha256, table_counts_json, table_hashes_json, total_rows
                    FROM backup_artifacts
                    WHERE artifact_id = %s
                    """,
                    (aid_req,),
                )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="No matching backup artifact found")

    artifact_id, file_name, expected_sha, expected_counts, expected_hashes, expected_total_rows = row
    dump_path = safe_vault_path(file_name)
    if not dump_path.exists():
        raise HTTPException(status_code=404, detail=f"Backup file missing in vault: {file_name}")

    target_db = f"verify_{uuid.uuid4().hex[:10]}"

    actual_sha, checksum_ms = sha256_file(dump_path)
    if not hmac.compare_digest(actual_sha, expected_sha):
        with pg_connect(META_PG) as mconn:
            with mconn.cursor() as cur:
                cur.execute(
                    "UPDATE backup_artifacts SET status = 'corrupted' WHERE artifact_id = %s",
                    (artifact_id,),
                )
                cur.execute(
                    """
                    INSERT INTO restore_test_runs (
                        run_id, artifact_id, target_db, status, checksum_verified,
                        expected_sha256, actual_sha256, checksum_ms, restore_ms,
                        integrity_ms, total_rto_ms, tables_matched, tables_expected,
                        rows_verified, hash_parity_ok, fk_smoke_ok, error_message
                    ) VALUES (
                        %s, %s, %s, 'checksum_failed', FALSE,
                        %s, %s, %s, 0,
                        0, %s, 0, %s,
                        0, FALSE, FALSE, %s
                    )
                    """,
                    (
                        run_id, artifact_id, target_db,
                        expected_sha, actual_sha, checksum_ms, checksum_ms,
                        len(TRACKED_TABLES),
                        "SHA-256 mismatch detected prior to pg_restore (bit-rot or tampered artifact)",
                    ),
                )
            mconn.commit()
        return {
            "run_id": run_id,
            "artifact_id": artifact_id,
            "target_db": target_db,
            "status": "checksum_failed",
            "checksum_verified": False,
            "expected_sha256": expected_sha,
            "actual_sha256": actual_sha,
            "checksum_ms": checksum_ms,
            "restore_ms": 0.0,
            "integrity_ms": 0.0,
            "total_rto_ms": checksum_ms,
            "tables_matched": 0,
            "rows_verified": 0,
            "hash_parity_ok": False,
            "fk_smoke_ok": False,
            "error_message": "SHA-256 mismatch detected prior to pg_restore",
        }

    restore_ms = 0.0
    integrity_ms = 0.0
    status = "passed"
    error_message = None
    tables_matched = 0
    rows_verified = 0
    hash_parity_ok = False
    fk_smoke_ok = False

    env = dict(os.environ)
    env["PGPASSWORD"] = RESTORE_PG["password"]

    try:
        with pg_connect(RESTORE_PG, autocommit=True) as admin_conn:
            with admin_conn.cursor() as cur:
                cur.execute(f"CREATE DATABASE {target_db}")

        t_restore = time.perf_counter()
        cmd = [
            "pg_restore",
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            "-h", RESTORE_PG["host"],
            "-p", str(RESTORE_PG["port"]),
            "-U", RESTORE_PG["user"],
            "-d", target_db,
            str(dump_path),
        ]
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=180)
        restore_ms = round((time.perf_counter() - t_restore) * 1000.0, 2)

        if proc.returncode != 0:
            status = "restore_failed"
            error_message = proc.stderr.strip()[:500]
        else:
            t_int = time.perf_counter()
            with pg_connect(RESTORE_PG, dbname=target_db) as vconn:
                obs_counts, obs_hashes, obs_total = compute_db_manifest(vconn)
                rows_verified = obs_total
                count_matches = sum(
                    1 for t, _ in TRACKED_TABLES if obs_counts.get(t) == expected_counts.get(t)
                )
                hash_matches = sum(
                    1 for t, _ in TRACKED_TABLES if obs_hashes.get(t) == expected_hashes.get(t)
                )
                tables_matched = min(count_matches, hash_matches)
                hash_parity_ok = (count_matches == len(TRACKED_TABLES)) and (hash_matches == len(TRACKED_TABLES))

                with vconn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT COUNT(*), COALESCE(SUM(i.amount_cents), 0)
                        FROM invoices i
                        JOIN orders o ON o.order_id = i.order_id
                        JOIN customers c ON c.customer_id = o.customer_id
                        """
                    )
                    join_cnt, join_sum = cur.fetchone()
                    fk_smoke_ok = (int(join_cnt) == int(expected_counts.get("invoices", 0))) and (int(join_sum) > 0)

            integrity_ms = round((time.perf_counter() - t_int) * 1000.0, 2)
            if not (hash_parity_ok and fk_smoke_ok):
                status = "parity_failed"
                error_message = f"Parity mismatch: tables_matched={tables_matched}/{len(TRACKED_TABLES)}, fk_smoke_ok={fk_smoke_ok}"
    finally:
        try:
            with pg_connect(RESTORE_PG, autocommit=True) as admin_conn:
                with admin_conn.cursor() as cur:
                    cur.execute(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND pid <> pg_backend_pid()",
                        (target_db,),
                    )
                    cur.execute(f"DROP DATABASE IF EXISTS {target_db}")
        except Exception:
            pass

    total_rto_ms = round(checksum_ms + restore_ms + integrity_ms, 2)

    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO restore_test_runs (
                    run_id, artifact_id, target_db, status, checksum_verified,
                    expected_sha256, actual_sha256, checksum_ms, restore_ms,
                    integrity_ms, total_rto_ms, tables_matched, tables_expected,
                    rows_verified, hash_parity_ok, fk_smoke_ok, error_message
                ) VALUES (
                    %s, %s, %s, %s, TRUE,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s,
                    %s, %s, %s, %s
                )
                """,
                (
                    run_id, artifact_id, target_db, status,
                    expected_sha, actual_sha, checksum_ms, restore_ms,
                    integrity_ms, total_rto_ms, tables_matched, len(TRACKED_TABLES),
                    rows_verified, hash_parity_ok, fk_smoke_ok, error_message,
                ),
            )
        mconn.commit()

    return {
        "run_id": run_id,
        "artifact_id": artifact_id,
        "target_db": target_db,
        "status": status,
        "checksum_verified": True,
        "expected_sha256": expected_sha,
        "actual_sha256": actual_sha,
        "checksum_ms": checksum_ms,
        "restore_ms": restore_ms,
        "integrity_ms": integrity_ms,
        "total_rto_ms": total_rto_ms,
        "tables_matched": tables_matched,
        "tables_expected": len(TRACKED_TABLES),
        "rows_verified": rows_verified,
        "hash_parity_ok": hash_parity_ok,
        "fk_smoke_ok": fk_smoke_ok,
        "error_message": error_message,
    }


@app.get("/api/watchdog/check")
def watchdog_check(x_dbbak_token: Optional[str] = Header(default=None)):
    require_api_token(x_dbbak_token)
    now = datetime.now(timezone.utc)
    notes = []

    postgres_ok = True
    for name, cfg in [("source", SOURCE_PG), ("restore", RESTORE_PG), ("meta", META_PG)]:
        try:
            with pg_connect(cfg) as c:
                with c.cursor() as cur:
                    cur.execute("SELECT 1")
        except Exception as e:
            postgres_ok = False
            notes.append(f"{name}-pg unreachable: {e}")

    rpo_age = None
    restore_age = None
    if postgres_ok:
        with pg_connect(META_PG) as mconn:
            with mconn.cursor() as cur:
                cur.execute(
                    "SELECT MAX(created_at) FROM backup_artifacts WHERE status = 'completed' AND is_synthetic = FALSE"
                )
                last_bak = cur.fetchone()[0]
                if last_bak:
                    rpo_age = round((now - last_bak.astimezone(timezone.utc)).total_seconds() / 60.0, 2)

                cur.execute("SELECT MAX(executed_at) FROM restore_test_runs WHERE status = 'passed'")
                last_rst = cur.fetchone()[0]
                if last_rst:
                    restore_age = round((now - last_rst.astimezone(timezone.utc)).total_seconds() / 60.0, 2)

    rpo_ok = (rpo_age is not None) and (rpo_age <= RPO_MAX_AGE_MINUTES)
    restore_fresh_ok = (restore_age is not None) and (restore_age <= RESTORE_TEST_MAX_AGE_MINUTES)
    if not rpo_ok:
        notes.append(f"RPO SLA breach (age={rpo_age}m > {RPO_MAX_AGE_MINUTES}m)")
    if not restore_fresh_ok:
        notes.append(f"Restore test freshness SLA breach (age={restore_age}m > {RESTORE_TEST_MAX_AGE_MINUTES}m)")

    alert_sink_http = 503 if STATE["alert_sink_outage"] else 200
    alert_sink_ok = alert_sink_http == 200
    if not alert_sink_ok:
        notes.append("Alert Sink /health returned HTTP 503")

    vault_files = list(VAULT_DIR.glob("*.dump"))
    vault_bytes = sum(f.stat().st_size for f in vault_files if f.exists())

    if not postgres_ok or not alert_sink_ok:
        status = "critical"
    elif not rpo_ok or not restore_fresh_ok:
        status = "degraded"
    else:
        status = "healthy"

    note_str = "; ".join(notes) if notes else "All backup, restore-test, Postgres, and alert-sink checks healthy."

    if postgres_ok:
        with pg_connect(META_PG) as mconn:
            with mconn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO watchdog_runs (
                        status, rpo_age_minutes, rpo_ok, restore_age_minutes,
                        restore_fresh_ok, alert_sink_http_status, alert_sink_ok,
                        postgres_ok, vault_files, vault_bytes, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        status, rpo_age, rpo_ok, restore_age,
                        restore_fresh_ok, alert_sink_http, alert_sink_ok,
                        postgres_ok, len(vault_files), vault_bytes, note_str,
                    ),
                )
            mconn.commit()

    return {
        "status": status,
        "rpo_age_minutes": rpo_age,
        "rpo_ok": rpo_ok,
        "restore_age_minutes": restore_age,
        "restore_fresh_ok": restore_fresh_ok,
        "alert_sink_http_status": alert_sink_http,
        "alert_sink_ok": alert_sink_ok,
        "postgres_ok": postgres_ok,
        "vault_files": len(vault_files),
        "vault_bytes": vault_bytes,
        "notes": note_str,
    }


@app.post("/alerts/webhook")
async def alerts_webhook(request: Request, x_dbbak_signature: Optional[str] = Header(default=None)):
    if STATE["alert_sink_outage"]:
        raise HTTPException(status_code=503, detail="Alert sink temporarily unavailable (503)")

    raw_body = await request.body()
    expected = "sha256=" + hmac.new(DBBAK_HMAC_SECRET.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not x_dbbak_signature or not hmac.compare_digest(x_dbbak_signature, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing HMAC-SHA256 signature")

    data = json.loads(raw_body.decode("utf-8"))
    source_wf = str(data.get("source_workflow", "unknown"))[:64]
    severity = str(data.get("severity", "info")).lower()
    if severity not in ("info", "warning", "critical"):
        severity = "info"
    event_type = str(data.get("event_type", "notification"))[:64]
    title = str(data.get("title", "DB Backup Notification"))[:250]
    summary = str(data.get("summary", ""))[:1000]
    artifact_id = data.get("artifact_id")

    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO alert_deliveries (
                    source_workflow, severity, event_type, title, summary,
                    artifact_id, hmac_verified, payload_json
                ) VALUES (%s, %s, %s, %s, %s, %s, TRUE, %s::jsonb)
                RETURNING id
                """,
                (source_wf, severity, event_type, title, summary, artifact_id, json.dumps(data)),
            )
            alert_id = cur.fetchone()[0]
        mconn.commit()

    return {"accepted": True, "alert_id": alert_id, "hmac_verified": True}


@app.get("/api/overview")
def api_overview():
    with pg_connect(META_PG) as mconn:
        with mconn.cursor() as cur:
            cur.execute(
                """
                SELECT artifact_id, database_name, status, file_size_bytes, raw_db_bytes,
                       compression_ratio, LEFT(sha256, 16), duration_ms, total_rows,
                       retention_tier, created_at
                FROM backup_artifacts
                WHERE is_synthetic = FALSE
                ORDER BY created_at DESC
                LIMIT 15
                """
            )
            artifacts = [
                {
                    "artifact_id": r[0], "database": r[1], "status": r[2],
                    "file_size_bytes": r[3], "raw_db_bytes": r[4],
                    "compression_ratio": r[5], "sha256_short": r[6],
                    "duration_ms": r[7], "total_rows": r[8],
                    "retention_tier": r[9], "created_at": r[10].isoformat(),
                }
                for r in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT run_id, artifact_id, status, checksum_verified, total_rto_ms,
                       tables_matched, tables_expected, rows_verified, hash_parity_ok,
                       fk_smoke_ok, executed_at
                FROM restore_test_runs
                ORDER BY executed_at DESC
                LIMIT 15
                """
            )
            restores = [
                {
                    "run_id": r[0], "artifact_id": r[1], "status": r[2],
                    "checksum_verified": r[3], "total_rto_ms": r[4],
                    "tables_matched": r[5], "tables_expected": r[6],
                    "rows_verified": r[7], "hash_parity_ok": r[8],
                    "fk_smoke_ok": r[9], "executed_at": r[10].isoformat(),
                }
                for r in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT id, source_workflow, severity, event_type, title, summary,
                       hmac_verified, received_at
                FROM alert_deliveries
                ORDER BY received_at DESC
                LIMIT 15
                """
            )
            alerts = [
                {
                    "id": r[0], "workflow": r[1], "severity": r[2],
                    "event_type": r[3], "title": r[4], "summary": r[5],
                    "hmac_verified": r[6], "received_at": r[7].isoformat(),
                }
                for r in cur.fetchall()
            ]
            cur.execute(
                """
                SELECT COUNT(*) FILTER (WHERE status = 'completed' AND is_synthetic = FALSE),
                       COUNT(*) FILTER (WHERE status = 'pruned'),
                       COALESCE(SUM(file_size_bytes) FILTER (WHERE status = 'completed' AND is_synthetic = FALSE), 0)
                FROM backup_artifacts
                """
            )
            active_cnt, pruned_cnt, vault_bytes = cur.fetchone()
            cur.execute(
                """
                SELECT COUNT(*), COUNT(*) FILTER (WHERE status = 'passed'),
                       COALESCE(ROUND(AVG(total_rto_ms) FILTER (WHERE status = 'passed')::numeric, 1), 0)
                FROM restore_test_runs
                """
            )
            rst_total, rst_passed, avg_rto = cur.fetchone()

    return {
        "kpis": {
            "active_backups": active_cnt,
            "pruned_backups": pruned_cnt,
            "vault_bytes": vault_bytes,
            "restore_tests_total": rst_total,
            "restore_tests_passed": rst_passed,
            "avg_rto_ms": float(avg_rto),
            "alert_sink_outage": STATE["alert_sink_outage"],
        },
        "artifacts": artifacts,
        "restores": restores,
        "alerts": alerts,
    }


@app.post("/api/ui/trigger/{workflow}")
async def ui_trigger_workflow(workflow: str):
    mapping = {
        "backup": "/webhook/dbbak-backup",
        "restore": "/webhook/dbbak-restore-test",
        "watchdog": "/webhook/dbbak-watchdog",
    }
    if workflow not in mapping:
        raise HTTPException(status_code=400, detail="Unknown workflow")
    url = N8N_INTERNAL_WEBHOOK_BASE.rstrip("/") + mapping[workflow]
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            url,
            headers={"X-DBBak-Token": DBBAK_API_TOKEN, "Content-Type": "application/json"},
            json={"source": "control-ui"},
        )
    return JSONResponse(status_code=resp.status_code, content={"workflow": workflow, "status_code": resp.status_code, "body": resp.text[:500]})


UI_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>n8n DB Backup &amp; Restore Control UI</title>
  <style>
    :root { --bg:#fafafa; --card:#ffffff; --ink:#111111; --muted:#555555; --line:#dddddd; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:var(--bg); color:var(--ink); }
    header { background:#111111; color:#ffffff; padding:14px 24px; display:flex; align-items:center; justify-content:space-between; }
    header h1 { margin:0; font-size:18px; letter-spacing:0.2px; }
    header .sub { font-size:12px; color:#cccccc; }
    .toolbar { display:flex; gap:8px; }
    button { background:#ffffff; color:#111111; border:1px solid #333333; padding:7px 12px; border-radius:4px; font-size:12px; font-weight:600; cursor:pointer; }
    button:hover { background:#e5e5e5; }
    button.primary { background:#222222; color:#ffffff; border-color:#ffffff; }
    button.primary:hover { background:#3a3a3a; }
    main { max-width:1240px; margin:16px auto; padding:0 20px 28px; }
    #status-bar { font-size:12px; color:var(--muted); margin-bottom:12px; min-height:18px; }
    .kpis { display:grid; grid-template-columns:repeat(5, 1fr); gap:12px; margin-bottom:16px; }
    .kpi { background:var(--card); border:1px solid var(--line); border-radius:6px; padding:12px 14px; }
    .kpi .lbl { font-size:11px; text-transform:uppercase; color:var(--muted); letter-spacing:0.5px; }
    .kpi .val { font-size:22px; font-weight:700; margin-top:4px; }
    .grid { display:grid; grid-template-columns:1fr 1fr; gap:14px; margin-bottom:14px; }
    .card { background:var(--card); border:1px solid var(--line); border-radius:6px; padding:14px; }
    .card h2 { margin:0 0 10px; font-size:14px; border-bottom:1px solid var(--line); padding-bottom:6px; }
    table { width:100%; border-collapse:collapse; font-size:12px; }
    th, td { text-align:left; padding:6px 6px; border-bottom:1px solid #eeeeee; }
    th { font-size:11px; text-transform:uppercase; color:var(--muted); }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size:11px; }
    .badge { display:inline-block; padding:2px 6px; border-radius:3px; font-size:10px; font-weight:700; text-transform:uppercase; border:1px solid #333; }
    .b-ok { background:#111; color:#fff; }
    .b-warn { background:#f0f0f0; color:#111; }
    .b-err { background:#fff; color:#111; border:2px solid #111; }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>n8n Automated Database Backups &amp; Restore Test</h1>
      <div class="sub">PostgreSQL 16 pg_dump / pg_restore Runner &middot; GFS Retention &middot; HMAC-SHA256 Alert Sink (127.0.0.1:8104)</div>
    </div>
    <div class="toolbar">
      <button class="primary" onclick="triggerWf('backup')">Run Backup (WF-01)</button>
      <button class="primary" onclick="triggerWf('restore')">Run Restore Test (WF-02)</button>
      <button onclick="triggerWf('watchdog')">Run Watchdog (WF-03)</button>
      <button onclick="refresh()">Refresh</button>
    </div>
  </header>
  <main>
    <div id="status-bar">Ready. Connected to internal Postgres 16 catalog (dbbak-meta-pg).</div>
    <div class="kpis">
      <div class="kpi"><div class="lbl">Active Backups</div><div class="val" id="k-active">-</div></div>
      <div class="kpi"><div class="lbl">Pruned (GFS)</div><div class="val" id="k-pruned">-</div></div>
      <div class="kpi"><div class="lbl">Vault Size</div><div class="val" id="k-vault">-</div></div>
      <div class="kpi"><div class="lbl">Restore Tests Passed</div><div class="val" id="k-restores">-</div></div>
      <div class="kpi"><div class="lbl">Mean RTO</div><div class="val" id="k-rto">-</div></div>
    </div>
    <div class="grid">
      <div class="card">
        <h2>Recent Backup Artifacts (pg_dump custom -Z 6)</h2>
        <table>
          <thead><tr><th>Artifact ID</th><th>Status</th><th>Size</th><th>Ratio</th><th>SHA-256</th><th>Tier</th></tr></thead>
          <tbody id="tb-artifacts"></tbody>
        </table>
      </div>
      <div class="card">
        <h2>Automated Restore Verification Runs (pg_restore)</h2>
        <table>
          <thead><tr><th>Run ID</th><th>Artifact</th><th>Status</th><th>RTO</th><th>Parity</th></tr></thead>
          <tbody id="tb-restores"></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <h2>HMAC-SHA256 Verified Alert Deliveries</h2>
      <table>
        <thead><tr><th>ID</th><th>Workflow</th><th>Severity</th><th>Event</th><th>Title</th><th>Summary</th><th>HMAC</th></tr></thead>
        <tbody id="tb-alerts"></tbody>
      </table>
    </div>
  </main>
  <script>
    function fmtBytes(b) {
      if (b >= 1048576) return (b / 1048576).toFixed(2) + " MiB";
      if (b >= 1024) return (b / 1024).toFixed(1) + " KiB";
      return b + " B";
    }
    function badge(st) {
      var s = (st || "").toLowerCase();
      if (["completed","passed","info","healthy"].indexOf(s) >= 0) return "<span class='badge b-ok'>" + s + "</span>";
      if (["pruned","warning","degraded"].indexOf(s) >= 0) return "<span class='badge b-warn'>" + s + "</span>";
      return "<span class='badge b-err'>" + s + "</span>";
    }
    async function refresh() {
      var r = await fetch("/api/overview");
      var d = await r.json();
      document.getElementById("k-active").textContent = d.kpis.active_backups;
      document.getElementById("k-pruned").textContent = d.kpis.pruned_backups;
      document.getElementById("k-vault").textContent = fmtBytes(d.kpis.vault_bytes);
      document.getElementById("k-restores").textContent = d.kpis.restore_tests_passed + " / " + d.kpis.restore_tests_total;
      document.getElementById("k-rto").textContent = d.kpis.avg_rto_ms.toFixed(1) + " ms";
      document.getElementById("tb-artifacts").innerHTML = d.artifacts.slice(0, 8).map(function(a) {
        return "<tr><td class='mono'>" + a.artifact_id + "</td><td>" + badge(a.status) + "</td><td class='mono'>" + fmtBytes(a.file_size_bytes) + "</td><td class='mono'>" + a.compression_ratio + "x</td><td class='mono'>" + a.sha256_short + "...</td><td class='mono'>" + a.retention_tier + "</td></tr>";
      }).join("");
      document.getElementById("tb-restores").innerHTML = d.restores.slice(0, 8).map(function(x) {
        return "<tr><td class='mono'>" + x.run_id + "</td><td class='mono'>" + x.artifact_id + "</td><td>" + badge(x.status) + "</td><td class='mono'>" + x.total_rto_ms.toFixed(1) + " ms</td><td class='mono'>" + x.tables_matched + "/" + x.tables_expected + " (" + x.rows_verified + " rows)</td></tr>";
      }).join("");
      document.getElementById("tb-alerts").innerHTML = d.alerts.slice(0, 8).map(function(a) {
        return "<tr><td class='mono'>#" + a.id + "</td><td class='mono'>" + a.workflow + "</td><td>" + badge(a.severity) + "</td><td class='mono'>" + a.event_type + "</td><td>" + a.title + "</td><td>" + a.summary + "</td><td class='mono'>" + (a.hmac_verified ? "OK" : "FAIL") + "</td></tr>";
      }).join("");
    }
    async function triggerWf(wf) {
      var sb = document.getElementById("status-bar");
      sb.textContent = "Triggering n8n workflow (" + wf + ")...";
      try {
        var r = await fetch("/api/ui/trigger/" + wf, { method: "POST" });
        var d = await r.json();
        sb.textContent = "Workflow " + wf + " finished (HTTP " + d.status_code + ").";
        await refresh();
      } catch (e) {
        sb.textContent = "Trigger error: " + e;
      }
    }
    refresh();
  </script>
</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(content=UI_HTML)
