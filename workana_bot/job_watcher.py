from __future__ import annotations

import logging
import time
from typing import Any

from playwright.sync_api import Page

from workana_bot.apply import apply_to_job
from workana_bot.discover import discover_fresh_jobs
from workana_bot.invitations import invitations_enabled, process_pending_invitations
from workana_bot.messages import messages_enabled, process_pending_messages
from workana_bot.rate_limit import (
    get_daily_count,
    increment_daily,
    remaining_today,
)
from workana_bot.workana_urls import bid_url_for_job

log = logging.getLogger(__name__)


def _watch_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg.get("watch_jobs") or {}


def watch_jobs_enabled(cfg: dict[str, Any]) -> bool:
    return bool(_watch_cfg(cfg).get("enabled", False))


def poll_interval_seconds(cfg: dict[str, Any]) -> int:
    return int(_watch_cfg(cfg).get("poll_interval_seconds", 180))


def apply_delay_seconds(cfg: dict[str, Any]) -> float:
    """Pausa breve tras postular (el cupo diario ya limita el ritmo)."""
    return float(_watch_cfg(cfg).get("apply_delay_seconds", 30))


def process_new_job_postings(page: Page, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Postula a proyectos nuevos en la primera página del listado."""
    remaining = remaining_today(cfg)
    if remaining <= 0:
        log.info("Cupo diario agotado (%s)", cfg["application"]["daily_limit"])
        return []

    batch = min(remaining, int(_watch_cfg(cfg).get("max_apply_per_cycle", 3)))
    jobs = discover_fresh_jobs(cfg, page, limit=batch)
    if not jobs:
        return []

    results: list[dict[str, Any]] = []
    for job in jobs:
        if remaining_today(cfg) <= 0:
            break

        log.info("Proyecto nuevo (nicho IA/ML/Python): %s", job.title[:70])
        print(f"  Postulando: {job.title[:60]}")
        print(f"  → {bid_url_for_job(job.job_id)}")

        res = apply_to_job(page, cfg, job)
        results.append(res)

        if res.get("success"):
            increment_daily(cfg["paths"]["daily_counter"])
            att = "con ZIP" if res.get("attachment") else "sin adjunto"
            used = get_daily_count(cfg["paths"]["daily_counter"])
            limit = cfg["application"]["daily_limit"]
            print(f"  OK ({used}/{limit}) — {att}")
            delay = apply_delay_seconds(cfg)
            if delay > 0 and remaining_today(cfg) > 0:
                time.sleep(delay)
        elif res.get("skipped"):
            print("  Omitido: ya postulado")
        else:
            print(f"  Falló: {res.get('error')}")

    return results


def process_inbox_side_tasks(page: Page, cfg: dict[str, Any]) -> None:
    if invitations_enabled(cfg):
        process_pending_invitations(page, cfg)
    if messages_enabled(cfg):
        process_pending_messages(page, cfg)
