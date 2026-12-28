-- Source production database seeded deterministically (13,000 rows across 4 tables)
-- Used as the real pg_dump source for Project 14 backup & restore verification.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE customers (
    customer_id   SERIAL PRIMARY KEY,
    account_code  VARCHAR(24) NOT NULL UNIQUE,
    full_name     VARCHAR(120) NOT NULL,
    email         VARCHAR(160) NOT NULL UNIQUE,
    tier          VARCHAR(20) NOT NULL CHECK (tier IN ('starter', 'growth', 'enterprise')),
    region        VARCHAR(32) NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL
);

CREATE TABLE orders (
    order_id      SERIAL PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    order_number  VARCHAR(32) NOT NULL UNIQUE,
    status        VARCHAR(24) NOT NULL CHECK (status IN ('pending', 'paid', 'shipped', 'delivered', 'refunded')),
    subtotal_cents INTEGER NOT NULL CHECK (subtotal_cents >= 0),
    tax_cents     INTEGER NOT NULL CHECK (tax_cents >= 0),
    currency      CHAR(3) NOT NULL DEFAULT 'PHP',
    ordered_at    TIMESTAMPTZ NOT NULL
);

CREATE TABLE invoices (
    invoice_id    SERIAL PRIMARY KEY,
    order_id      INTEGER NOT NULL UNIQUE REFERENCES orders(order_id) ON DELETE RESTRICT,
    invoice_no    VARCHAR(32) NOT NULL UNIQUE,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
    paid_status   VARCHAR(20) NOT NULL CHECK (paid_status IN ('unpaid', 'paid', 'void')),
    issued_at     TIMESTAMPTZ NOT NULL,
    notes         TEXT NOT NULL
);

CREATE TABLE audit_events (
    event_id      BIGSERIAL PRIMARY KEY,
    customer_id   INTEGER NOT NULL REFERENCES customers(customer_id) ON DELETE RESTRICT,
    action        VARCHAR(48) NOT NULL,
    actor         VARCHAR(64) NOT NULL,
    payload_hash  CHAR(64) NOT NULL,
    details       TEXT NOT NULL,
    occurred_at   TIMESTAMPTZ NOT NULL
);

CREATE INDEX idx_orders_customer_id ON orders(customer_id);
CREATE INDEX idx_orders_ordered_at ON orders(ordered_at);
CREATE INDEX idx_invoices_issued_at ON invoices(issued_at);
CREATE INDEX idx_audit_events_customer_id ON audit_events(customer_id);
CREATE INDEX idx_audit_events_occurred_at ON audit_events(occurred_at);

-- 1,500 deterministic customers
INSERT INTO customers (account_code, full_name, email, tier, region, created_at)
SELECT
    'ACCT-' || LPAD(g::text, 6, '0'),
    'Customer ' || g || ' ' || (ARRAY['Santos', 'Reyes', 'Cruz', 'Bautista', 'Garcia', 'Mendoza', 'Torres', 'Flores'])[1 + (g % 8)],
    'customer' || g || '@example-prod.local',
    (ARRAY['starter', 'growth', 'enterprise'])[1 + (g % 3)],
    (ARRAY['ap-southeast-1', 'us-east-1', 'eu-central-1', 'ap-northeast-1'])[1 + (g % 4)],
    TIMESTAMPTZ '2025-01-01 00:00:00+08' + ((g * 37) || ' minutes')::interval
FROM generate_series(1, 1500) AS g;

-- 4,000 deterministic orders
INSERT INTO orders (customer_id, order_number, status, subtotal_cents, tax_cents, currency, ordered_at)
SELECT
    1 + ((g * 17) % 1500),
    'ORD-2026-' || LPAD(g::text, 6, '0'),
    (ARRAY['pending', 'paid', 'shipped', 'delivered', 'refunded'])[1 + (g % 5)],
    10000 + ((g * 7919) % 250000),
    1200 + ((g * 947) % 30000),
    'PHP',
    TIMESTAMPTZ '2025-06-01 00:00:00+08' + ((g * 29) || ' minutes')::interval
FROM generate_series(1, 4000) AS g;

-- 4,000 deterministic invoices (1:1 with orders)
INSERT INTO invoices (order_id, invoice_no, amount_cents, paid_status, issued_at, notes)
SELECT
    o.order_id,
    'INV-2026-' || LPAD(o.order_id::text, 6, '0'),
    o.subtotal_cents + o.tax_cents,
    CASE WHEN o.status IN ('paid', 'shipped', 'delivered') THEN 'paid'
         WHEN o.status = 'refunded' THEN 'void'
         ELSE 'unpaid' END,
    o.ordered_at + INTERVAL '15 minutes',
    'Deterministic billing ledger entry for ' || o.order_number || ' verified under Project 14 backup suite.'
FROM orders o
ORDER BY o.order_id;

-- 3,500 deterministic audit events
INSERT INTO audit_events (customer_id, action, actor, payload_hash, details, occurred_at)
SELECT
    1 + ((g * 23) % 1500),
    (ARRAY['login.success', 'order.created', 'invoice.settled', 'profile.updated', 'api.token.rotated'])[1 + (g % 5)],
    'svc-billing-' || (1 + (g % 4)),
    encode(digest('event-' || g::text || '-seed-v1', 'sha256'), 'hex'),
    'Structured audit record #' || g || ' for deterministic SHA-256 restore parity verification across backups.',
    TIMESTAMPTZ '2026-01-01 00:00:00+08' + ((g * 19) || ' minutes')::interval
FROM generate_series(1, 3500) AS g;

ANALYZE;
