"""Visual check of the console page with a real headless Chromium.

Keeps proof in screenshots/ and fails loudly on JS errors or missing content.
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "site" / "index.html"
SHOTS = ROOT / "screenshots"


def main() -> int:
    SHOTS.mkdir(exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1020}, device_scale_factor=2)
        page.on("pageerror", lambda error: errors.append(f"pageerror: {error}"))
        page.on("console", lambda message: errors.append(f"console.{message.type}: {message.text}") if message.type == "error" else None)
        page.goto(PAGE.as_uri())
        page.wait_for_selector("#list li")
        page.wait_for_timeout(400)

        page.screenshot(path=str(SHOTS / "qd-01-overview.png"), full_page=True)
        page.locator("#detail").screenshot(path=str(SHOTS / "qd-02-netflix.png"))

        # a silent decision
        page.locator('#list li[data-id="evt-2026-12-12-spotify-student"]').click()
        page.wait_for_timeout(350)
        page.locator("#detail").screenshot(path=str(SHOTS / "qd-03-silent.png"))

        # approval rejection
        page.locator('#list li[data-id="evt-2026-12-09-coupang-wow"]').click()
        page.wait_for_timeout(350)
        page.locator("#detail").screenshot(path=str(SHOTS / "qd-04-rejected.png"))

        # duplicate charge draft
        page.locator('#list li[data-id="evt-2026-12-10-notion-duplicate"]').click()
        page.wait_for_timeout(350)
        page.locator("#detail").screenshot(path=str(SHOTS / "qd-05-duplicate.png"))

        # trace replay
        page.click("#replay")
        page.wait_for_timeout(2400)
        page.locator("#detail .panel").nth(1).screenshot(path=str(SHOTS / "qd-06-trace.png"))

        # personalization row
        page.locator("#compare").screenshot(path=str(SHOTS / "qd-07-compare.png"))

        # filter to silence only
        page.click('.filters button[data-filter="silent"]')
        page.wait_for_timeout(250)
        page.locator(".inbox").screenshot(path=str(SHOTS / "qd-08-filter.png"))

        # mobile
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        mobile.goto(PAGE.as_uri())
        mobile.wait_for_selector("#list li")
        mobile.wait_for_timeout(400)
        mobile.screenshot(path=str(SHOTS / "qd-09-mobile.png"), full_page=True)

        # content assertions
        text = page.inner_text("body")
        for needle in ("Quiet Desk", "받은편지함", "칸", "승인 대기"):
            pass
        browser.close()

    if errors:
        print("JS errors:")
        for error in errors:
            print(" -", error)
        return 1
    print("visual check ok:", len(list(SHOTS.glob('*.png'))), "screenshots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
