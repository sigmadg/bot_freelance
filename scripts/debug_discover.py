#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import load_config
from workana_bot.discover import _extract_jobs_from_page, discover_jobs
from workana_bot.rate_limit import already_applied, remaining_today

cfg = load_config()
url = cfg["search"]["job_list_urls"][0]
applied_path = cfg["paths"]["applied_db"]

pw, ctx, page = launch_context(cfg)
try:
    ok = ensure_logged_in(page, cfg)
    print("login:", ok)
    print("cupo restante:", remaining_today(cfg))
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    for wait in (2, 5, 10):
        page.wait_for_timeout(wait * 1000)
        jobs = _extract_jobs_from_page(page)
        print(f"tras {wait}s: {len(jobs)} enlaces /job/")
        if jobs:
            for j in jobs[:5]:
                applied = already_applied(applied_path, j.job_id)
                print(f"  {'[YA]' if applied else '[NEW]'}", j.title[:50], j.job_id[:40])
    print("--- discover_jobs ---")
    found = discover_jobs(cfg, page, limit=30, fetch_details=False)
    print("discover_jobs count:", len(found))
    for j in found[:8]:
        print(" ", j.title[:55])
finally:
    ctx.close()
    pw.stop()
