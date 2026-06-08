from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_BROWSERS = ROOT / "data" / "playwright-browsers"


def _chromium_installed(path: Path) -> bool:
    return any(path.glob("chromium-*/chrome-linux64/chrome"))


def _resolve_browsers_path() -> str | None:
    custom = os.getenv("PLAYWRIGHT_BROWSERS_PATH")
    if custom:
        p = Path(custom)
        return custom if _chromium_installed(p) else None
    if _chromium_installed(_DEFAULT_BROWSERS):
        return str(_DEFAULT_BROWSERS)
    return None


def launch_context(cfg: dict[str, Any]) -> tuple[Any, BrowserContext, Page]:
    browsers_path = _resolve_browsers_path()
    if browsers_path:
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = browsers_path
    else:
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
    pw = sync_playwright().start()
    stealth = cfg["stealth"]
    user_data = cfg["paths"]["browser_data_dir"]

    context = pw.chromium.launch_persistent_context(
        user_data_dir=user_data,
        headless=stealth["headless"],
        locale="es-MX",
        timezone_id="America/Mexico_City",
        viewport={
            "width": random.randint(1280, 1440),
            "height": random.randint(800, 900),
        },
        args=[
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
        slow_mo=random.randint(50, 120),
    )
    page = context.pages[0] if context.pages else context.new_page()
    page.set_default_timeout(stealth["page_load_timeout_ms"])
    return pw, context, page


def human_type(page: Page, locator, text: str, cfg: dict[str, Any]) -> None:
    lo = cfg["stealth"]["typing_delay_ms_min"]
    hi = cfg["stealth"]["typing_delay_ms_max"]
    locator.click()
    locator.fill("")
    for ch in text:
        locator.type(ch, delay=random.randint(lo, hi))


def ensure_logged_in(page: Page, cfg: dict[str, Any]) -> bool:
    email = cfg["env"]["email"]
    password = cfg["env"]["password"]
    if not email or not password:
        raise ValueError("WORKANA_EMAIL y WORKANA_PASSWORD requeridos en .env")

    page.goto("https://www.workana.com/dashboard", wait_until="domcontentloaded")
    page.wait_for_timeout(2000)

    if "login" not in page.url.lower() and page.locator('a[href*="logout"], [href*="sign_out"]').count() > 0:
        return True
    if "dashboard" in page.url and page.locator("text=Proyectos").count() > 0:
        return True

    page.goto("https://www.workana.com/login", wait_until="domcontentloaded")
    page.wait_for_timeout(1500)

    email_sel = page.locator('input[type="email"], input[name="email"], input[id*="email"]').first
    pass_sel = page.locator('input[type="password"]').first
    if email_sel.count() == 0:
        return False

    human_type(page, email_sel, email, cfg)
    human_type(page, pass_sel, password, cfg)

    for sel in (
        'button[type="submit"]',
        'input[type="submit"]',
        'button:has-text("Ingresar")',
        'button:has-text("Entrar")',
        'button:has-text("Iniciar")',
        'button:has-text("Continuar")',
    ):
        submit = page.locator(sel).first
        if submit.count() and submit.is_visible():
            submit.click()
            break
    page.wait_for_timeout(5000)

    if "login" in page.url.lower():
        return False
    page.goto("https://www.workana.com/dashboard", wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    return "login" not in page.url.lower()
