-- Metadata catalog for Project 14: n8n Automated Database Backups & Restore Test
-- Backs backup-runner, n8n workflows 01-03, and Grafana dashboard.

CREATE TABLE IF NOT EXISTS backup_artifacts (
    artifact_id         VARCHAR(80) PRIMARY KEY,
    database_name       VARCHAR(80) NOT NULL,
    file_name           VARCHAR(160) NOT NULL,
    file_path           TEXT NOT NULL,
    backup_format       VARCHAR(32) NOT NULL DEFAULT 'pg_dump_custom_c6',
    status              VARCHAR(32) NOT NULL CHECK (status IN ('completed', 'failed', 'pruned', 'corrupted')),
    file_size_bytes     BIGINT NOT NULL DEFAULT 0,
    raw_db_bytes        BIGINT NOT NULL DEFAULT 0,
    compression_ratio   DOUBLE PRECISION NOT NULL DEFAULT 1.0,
    sha256              CHAR(64) NOT NULL,
    duration_ms         DOUBLE PRECISION NOT NULL DEFAULT 0,
    checksum_ms         DOUBLE PRECISION NOT NULL DEFAULT 0,
    table_counts_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    table_hashes_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    total_rows          BIGINT NOT NULL DEFAULT 0,
    retention_tier      VARCHAR(24) NOT NULL DEFAULT 'daily',
    is_synthetic        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    pruned_at           TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_backup_artifacts_created_at ON backup_artifacts(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_backup_artifacts_status ON backup_artifacts(status);

CREATE TABLE IF NOT EXISTS retention_prune_log (
    id                  BIGSERIAL PRIMARY KEY,
    run_id              VARCHAR(64) NOT NULL,
    artifact_id         VARCHAR(80) NOT NULL,
    decision            VARCHAR(32) NOT NULL CHECK (decision IN ('retained', 'pruned', 'protected_floor')),
    tier_matched        VARCHAR(24) NOT NULL,
    reason              TEXT NOT NULL,
    file_size_bytes     BIGINT NOT NULL DEFAULT 0,
    evaluated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_retention_prune_log_eval ON retention_prune_log(evaluated_at DESC);

CREATE TABLE IF NOT EXISTS restore_test_runs (
    id                  BIGSERIAL PRIMARY KEY,
    run_id              VARCHAR(64) NOT NULL UNIQUE,
    artifact_id         VARCHAR(80) NOT NULL,
    target_db           VARCHAR(120) NOT NULL,
    status              VARCHAR(32) NOT NULL CHECK (status IN ('passed', 'checksum_failed', 'restore_failed', 'parity_failed')),
    checksum_verified   BOOLEAN NOT NULL DEFAULT FALSE,
    expected_sha256     CHAR(64) NOT NULL,
    actual_sha256       CHAR(64) NOT NULL,
    checksum_ms         DOUBLE PRECISION NOT NULL DEFAULT 0,
    restore_ms          DOUBLE PRECISION NOT NULL DEFAULT 0,
    integrity_ms        DOUBLE PRECISION NOT NULL DEFAULT 0,
    total_rto_ms        DOUBLE PRECISION NOT NULL DEFAULT 0,
    tables_matched      INTEGER NOT NULL DEFAULT 0,
    tables_expected     INTEGER NOT NULL DEFAULT 4,
    rows_verified       BIGINT NOT NULL DEFAULT 0,
    hash_parity_ok      BOOLEAN NOT NULL DEFAULT FALSE,
    fk_smoke_ok         BOOLEAN NOT NULL DEFAULT FALSE,
    error_message       TEXT,
    executed_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_restore_test_runs_exec ON restore_test_runs(executed_at DESC);

CREATE TABLE IF NOT EXISTS alert_deliveries (
    id                  BIGSERIAL PRIMARY KEY,
    source_workflow     VARCHAR(64) NOT NULL,
    severity            VARCHAR(20) NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    event_type          VARCHAR(64) NOT NULL,
    title               TEXT NOT NULL,
    summary             TEXT NOT NULL,
    artifact_id         VARCHAR(80),
    hmac_verified       BOOLEAN NOT NULL DEFAULT FALSE,
    payload_json        JSONB NOT NULL DEFAULT '{}'::jsonb,
    received_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alert_deliveries_recv ON alert_deliveries(received_at DESC);

CREATE TABLE IF NOT EXISTS watchdog_runs (
    id                      BIGSERIAL PRIMARY KEY,
    status                  VARCHAR(24) NOT NULL CHECK (status IN ('healthy', 'degraded', 'critical')),
    rpo_age_minutes         DOUBLE PRECISION,
    rpo_ok                  BOOLEAN NOT NULL DEFAULT TRUE,
    restore_age_minutes     DOUBLE PRECISION,
    restore_fresh_ok        BOOLEAN NOT NULL DEFAULT TRUE,
    alert_sink_http_status  INTEGER NOT NULL DEFAULT 200,
    alert_sink_ok           BOOLEAN NOT NULL DEFAULT TRUE,
    postgres_ok             BOOLEAN NOT NULL DEFAULT TRUE,
    vault_files             INTEGER NOT NULL DEFAULT 0,
    vault_bytes             BIGINT NOT NULL DEFAULT 0,
    notes                   TEXT,
    checked_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_watchdog_runs_checked ON watchdog_runs(checked_at DESC);
