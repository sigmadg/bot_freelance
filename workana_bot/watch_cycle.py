from __future__ import annotations

import logging
from typing import Any

from playwright.sync_api import Page

from workana_bot.invitations import invitations_enabled, process_pending_invitations
from workana_bot.job_watcher import process_new_job_postings, watch_jobs_enabled
from workana_bot.messages import messages_enabled, process_pending_messages
from workana_bot.rate_limit import get_daily_count, remaining_today

log = logging.getLogger(__name__)


def watch_all_interval(cfg: dict[str, Any], override: int = 0) -> int:
    if override > 0:
        return override
    explicit = int((cfg.get("watch_all") or {}).get("poll_interval_seconds", 0))
    if explicit > 0:
        return explicit
    intervals = []
    if invitations_enabled(cfg):
        intervals.append(int(cfg.get("invitations", {}).get("poll_interval_seconds", 45)))
    if messages_enabled(cfg):
        intervals.append(int(cfg.get("messages", {}).get("poll_interval_seconds", 45)))
    if watch_jobs_enabled(cfg):
        from workana_bot.job_watcher import poll_interval_seconds

        intervals.append(poll_interval_seconds(cfg))
    return min(intervals) if intervals else 120


def anything_enabled(cfg: dict[str, Any]) -> bool:
    return invitations_enabled(cfg) or messages_enabled(cfg) or watch_jobs_enabled(cfg)


def run_watch_cycle(page: Page, cfg: dict[str, Any]) -> dict[str, Any]:
    """Un ciclo: invitaciones → mensajes → postulaciones nuevas del nicho."""
    stats: dict[str, Any] = {
        "invitations_ok": 0,
        "messages_ok": 0,
        "jobs_ok": 0,
        "daily_used": get_daily_count(cfg["paths"]["daily_counter"]),
        "daily_limit": cfg["application"]["daily_limit"],
        "daily_remaining": remaining_today(cfg),
    }

    if invitations_enabled(cfg):
        inv_results = process_pending_invitations(page, cfg)
        stats["invitations_ok"] = sum(1 for r in inv_results if r.get("success"))
        stats["invitations_total"] = len(inv_results)

    if messages_enabled(cfg):
        msg_results = process_pending_messages(page, cfg)
        stats["messages_ok"] = sum(1 for r in msg_results if r.get("success"))
        stats["messages_total"] = len(msg_results)

    if watch_jobs_enabled(cfg) and remaining_today(cfg) > 0:
        job_results = process_new_job_postings(page, cfg)
        stats["jobs_ok"] = sum(1 for r in job_results if r.get("success"))
        stats["jobs_total"] = len(job_results)
    elif watch_jobs_enabled(cfg):
        log.info("Cupo diario de postulaciones agotado")

    stats["daily_used"] = get_daily_count(cfg["paths"]["daily_counter"])
    stats["daily_remaining"] = remaining_today(cfg)
    return stats
