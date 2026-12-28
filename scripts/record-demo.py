#!/usr/bin/env python3
"""
Records a 1280x720 Playwright portfolio demo for Project 14 touring:
  1. Backup/Restore Control UI & HMAC-SHA256 Alert Sink (127.0.0.1:8104)
  2. Grafana DB Backup & Restore Overview Dashboard (127.0.0.1:3006)
  3. Standalone n8n Active Workflow 01 Canvas (127.0.0.1:5684)
Outputs demo/demo.mp4 (H.264 yuv420p), demo/demo.gif (<5 MiB), and demo/screenshots/*.png.
"""
import os
import shutil
import subprocess
from pathlib import Path
import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / "demo"
SHOTS_DIR = DEMO_DIR / "screenshots"
SHOTS_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR = DEMO_DIR / "_tmp_video"
if TMP_DIR.exists():
    shutil.rmtree(TMP_DIR)
TMP_DIR.mkdir(parents=True, exist_ok=True)


def load_env():
    env = dict(os.environ)
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        env[k.strip()] = v.strip()
    return env


ENV = load_env()
UI_URL = f"http://127.0.0.1:{ENV.get('RUNNER_HOST_PORT', '8104')}"
GRAFANA_URL = f"http://127.0.0.1:{ENV.get('GRAFANA_HOST_PORT', '3006')}"
N8N_URL = f"http://127.0.0.1:{ENV.get('N8N_HOST_PORT', '5684')}"


def ensure_n8n_owner():
    try:
        requests.post(
            f"{N8N_URL}/rest/owner/setup",
            json={
                "email": ENV.get("N8N_OWNER_EMAIL", "admin@dbbak.local"),
                "firstName": "Jhaycee",
                "lastName": "Acain",
                "password": ENV["N8N_OWNER_PASSWORD"],
            },
            timeout=10,
        )
    except Exception:
        pass


def main():
    ensure_n8n_owner()
    with sync_playwright() as p:
        exe = "/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None
        browser = p.chromium.launch(headless=True, executable_path=exe)
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            record_video_dir=str(TMP_DIR),
            record_video_size={"width": 1280, "height": 720},
        )
        page = context.new_page()

        # 1. Control UI & Alert Sink
        page.goto(UI_URL, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(1500)
        page.get_by_text("Run Backup (WF-01)").click()
        page.wait_for_timeout(2000)
        page.get_by_text("Run Restore Test (WF-02)").click()
        page.wait_for_timeout(2200)
        page.screenshot(path=str(SHOTS_DIR / "control-ui.png"))
        page.evaluate("window.scrollTo(0, 320)")
        page.wait_for_timeout(1500)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(800)

        # 2. Grafana Dashboard
        page.goto(f"{GRAFANA_URL}/login", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(1000)
        try:
            page.locator('input[name="user"]').fill(ENV.get("GRAFANA_ADMIN_USER", "admin"))
            page.locator('input[name="password"]').fill(ENV["GRAFANA_ADMIN_PASSWORD"])
            page.locator('button[type="submit"]').click()
            page.wait_for_timeout(2500)
        except Exception:
            pass
        page.goto(f"{GRAFANA_URL}/d/dbbak-overview?kiosk", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3500)
        page.screenshot(path=str(SHOTS_DIR / "grafana-dashboard.png"))
        page.evaluate("window.scrollTo(0, 420)")
        page.wait_for_timeout(1800)

        # 3. Standalone n8n Workflow 01 Canvas (authenticate via /rest/login API so session cookie is set)
        page.request.post(
            f"{N8N_URL}/rest/login",
            data={"emailOrLdapLoginId": ENV.get("N8N_OWNER_EMAIL", "admin@dbbak.local"), "password": ENV["N8N_OWNER_PASSWORD"]},
        )
        page.goto(f"{N8N_URL}/workflow/dbbak-wf-01", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(4000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS_DIR / "n8n-workflow.png"))
        page.wait_for_timeout(1500)

        video_path = page.video.path()
        context.close()
        browser.close()

    mp4_path = DEMO_DIR / "demo.mp4"
    gif_path = DEMO_DIR / "demo.gif"
    palette_path = TMP_DIR / "palette.png"

    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(video_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "24", "-preset", "fast",
            "-movflags", "+faststart", str(mp4_path),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path),
            "-vf", "fps=8,scale=960:-1:flags=lanczos,palettegen=max_colors=128",
            str(palette_path),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(mp4_path), "-i", str(palette_path),
            "-lavfi", "fps=8,scale=960:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=3",
            str(gif_path),
        ],
        check=True,
        capture_output=True,
    )

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print(f"Recorded demo.mp4 ({mp4_path.stat().st_size / 1024:.1f} KiB) and demo.gif ({gif_path.stat().st_size / 1024:.1f} KiB)")


if __name__ == "__main__":
    main()
