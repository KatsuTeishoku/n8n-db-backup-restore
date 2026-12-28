# Project 14 Benchmark Summary

- **Measured (UTC):** 2026-12-21T06:28:07.628596+00:00
- **Backup (pg_dump custom -Z 6, 20 runs):** 20/20 (100.0%), pg_dump p50=133.32 ms / p95=145.2 ms, throughput=83.64 MB/s (3.82 runs/s), avg compressed=389413 B vs raw DB=11893783 B (**30.54x compression ratio**), SHA-256 p50=0.43 ms.
- **Restore Verification (pg_restore + 4-table SHA-256 parity + FK smoke, 10 runs):** 10/10 (100.0%), **100% parity** (10/10, 13000 rows), **RTO p50=165.94 ms / p95=178.57 ms** (pg_restore p50=118.23 ms, integrity p50=46.09 ms).
- **GFS Retention (30 synthetic historical snapshots, 7d/4w/3m):** 14/14 retained, 16/16 pruned (**100.0% exact**), safety floor protected=1.
- **Corrupt/Tampered Backup Detection:** 16 bytes flipped -> checksum_failed caught BEFORE pg_restore in 78.68 ms (**100.0% detection**), critical HMAC alert delivered=True.
- **Watchdog 503 Outage & Recovery:** Outage (HTTP 503 -> critical) in 76.75 ms; recovery (HTTP 200 -> healthy) in 67.99 ms.
- **Security Gates:** Missing token HTTP 401, invalid HMAC HTTP 401, path traversal HTTP 400.
- **Resources & Cost:** Total RAM across 6 containers = **814.53 MiB**, monthly software cost = **PHP 0/mo**.
