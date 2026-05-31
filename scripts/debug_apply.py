#!/usr/bin/env python3
"""Diagnóstico: inspecciona URLs y formulario de propuesta en Workana."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import ensure_dirs, load_config
from workana_bot.discover import _extract_jobs_from_page, discover_jobs

OUT = Path(__file__).parent.parent / "data" / "debug_apply.json"


def main():
    cfg = load_config()
    ensure_dirs(cfg)
    pw, ctx, page = launch_context(cfg)
    report = {"login": False, "jobs_sample": [], "proposal_probe": []}
    try:
        report["login"] = ensure_logged_in(page, cfg)
        page.goto(
            "https://www.workana.com/jobs?language=es&q=automatizacion",
            wait_until="domcontentloaded",
        )
        page.wait_for_timeout(3000)
        jobs = _extract_jobs_from_page(page)[:3]
        report["jobs_sample"] = [{"url": j.url, "title": j.title} for j in jobs]

        for job in jobs:
            probe = {"url": job.url, "final_url": None, "buttons": [], "links_bid": [], "textareas": 0, "inputs": []}
            page.goto(job.url, wait_until="domcontentloaded")
            page.wait_for_timeout(2500)
            probe["final_url"] = page.url

            for sel, label in [
                ('a, button', r'propuesta|postular|aplicar|bid|cotiz'),
                ('a[href*="bid"]', None),
                ('a[href*="proposal"]', None),
                ('a[href*="/ui/"]', None),
            ]:
                loc = page.locator("a[href*='bid'], a[href*='proposal'], a[href*='/ui/projects']")
                for i in range(min(loc.count(), 15)):
                    el = loc.nth(i)
                    txt = (el.inner_text() or "")[:80]
                    href = el.get_attribute("href") or ""
                    if href and href not in probe["links_bid"]:
                        probe["links_bid"].append({"text": txt, "href": href})

            btns = page.locator("a, button")
            for i in range(min(btns.count(), 40)):
                t = (btns.nth(i).inner_text() or "").strip()
                if t and re.search(r"propuesta|postular|aplicar|cotiz", t, re.I):
                    href = btns.nth(i).get_attribute("href") or ""
                    probe["buttons"].append({"text": t[:60], "href": href})

            # Intentar URL ui/projects
            slug = job.url.rstrip("/").split("/")[-1]
            candidates = [
                f"https://www.workana.com/es/ui/projects/{slug}/edit",
                f"https://www.workana.com/ui/projects/{slug}/edit",
                f"https://www.workana.com/job/{slug}/bid",
            ]
            for cand in candidates:
                try:
                    page.goto(cand, wait_until="domcontentloaded", timeout=30000)
                    page.wait_for_timeout(2000)
                    ta = page.locator("textarea").count()
                    inp = page.locator("input").count()
                    if ta or inp > 5:
                        probe["form_url"] = cand
                        probe["textareas"] = ta
                        probe["page_title"] = page.title()
                        break
                except Exception as e:
                    probe.setdefault("errors", []).append(str(e))

            if probe.get("form_url"):
                for ta in range(min(page.locator("textarea").count(), 3)):
                    el = page.locator("textarea").nth(ta)
                    probe["inputs"].append({
                        "tag": "textarea",
                        "name": el.get_attribute("name"),
                        "id": el.get_attribute("id"),
                        "visible": el.is_visible(),
                    })

            report["proposal_probe"].append(probe)

        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report, indent=2, ensure_ascii=False))
    finally:
        ctx.close()
        pw.stop()


if __name__ == "__main__":
    main()
