#!/usr/bin/env python3
"""Automated security & architecture gate checker for Project 14."""
import json
import os
import subprocess
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def dk_cmd(*args):
    cmd = ["docker", *args]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        res = subprocess.run(["sudo", "docker", *args], capture_output=True, text=True)
    return res.stdout.strip()


def main():
    env = load_env()
    runner = f"http://127.0.0.1:{env['RUNNER_HOST_PORT']}"
    n8n = f"http://127.0.0.1:{env['N8N_HOST_PORT']}"
    tok = env["DBBAK_API_TOKEN"]

    checks = []

    def rec(cid, title, passed, detail):
        checks.append({"id": cid, "title": title, "passed": bool(passed), "detail": detail})

    ps_ports = dk_cmd("ps", "--filter", "network=dbbak_net", "--format", "{{.Names}}={{.Ports}}")
    non_loopback = [line for line in ps_ports.splitlines() if "0.0.0.0:" in line or ":::" in line]
    rec("SEC-01", "All host-exposed ports bound strictly to 127.0.0.1", len(non_loopback) == 0, ps_ports)

    pg_exposed = []
    for c in ["dbbak-source-pg", "dbbak-restore-pg", "dbbak-meta-pg"]:
        p = dk_cmd("port", c)
        if p:
            pg_exposed.append(f"{c}:{p}")
    rec("SEC-02", "Source, restore, and metadata Postgres containers not host-exposed", len(pg_exposed) == 0, str(pg_exposed))

    r1 = requests.post(f"{n8n}/webhook/dbbak-backup", json={}, timeout=10)
    rec("SEC-03", "Missing X-DBBak-Token rejected with HTTP 401", r1.status_code == 401, f"HTTP {r1.status_code}")

    r2 = requests.post(f"{runner}/api/backup/run", headers={"X-DBBak-Token": "invalid"}, json={}, timeout=10)
    rec("SEC-04", "Invalid X-DBBak-Token rejected on runner with HTTP 401", r2.status_code == 401, f"HTTP {r2.status_code}")

    r3 = requests.post(f"{runner}/alerts/webhook", headers={"X-DBBak-Signature": "sha256=0000"}, json={"title": "forged"}, timeout=10)
    rec("SEC-05", "Forged HMAC-SHA256 alert signature rejected with HTTP 401", r3.status_code == 401, f"HTTP {r3.status_code}")

    r4 = requests.post(f"{n8n}/webhook/dbbak-restore-test", headers={"X-DBBak-Token": tok}, json={"artifact_id": "../../etc/passwd"}, timeout=10)
    r5 = requests.post(f"{runner}/api/restore-test/run", headers={"X-DBBak-Token": tok}, json={"artifact_id": "bak-1'; DROP TABLE backup_artifacts;--"}, timeout=10)
    rec("SEC-06", "Path-traversal and SQLi artifact_id rejected with HTTP 400", r4.status_code == 400 and r5.status_code == 400, f"n8n={r4.status_code}, runner={r5.status_code}")

    tracked = subprocess.check_output(["git", "-C", str(ROOT), "ls-files"], text=True).splitlines()
    rec("SEC-07", ".env and .runtime/ excluded from git tracking", ".env" not in tracked and not any(t.startswith(".runtime/") for t in tracked), f"tracked_files={len(tracked)}")

    mode = oct(os.stat(ROOT / ".env").st_mode & 0o777)
    rec("SEC-08", ".env restricted to owner-only permissions (0o600)", mode == "0o600", f"mode={mode}")

    scan = subprocess.run(["python3", str(ROOT / "scripts/scan-secrets.py")], capture_output=True, text=True)
    rec("SEC-09", "Zero hardcoded secret hits across tracked repo files", scan.returncode == 0, scan.stdout.strip().replace("\n", " | "))

    passed = sum(1 for c in checks if c["passed"])
    out = {"total": len(checks), "passed": passed, "failed": len(checks) - passed, "checks": checks}
    (ROOT / "benchmarks/security-checklist.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"Security checklist: {passed}/{len(checks)} PASSED")
    for c in checks:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['id']}: {c['title']} ({c['detail']})")
    if passed != len(checks):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
