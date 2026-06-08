from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from playwright.sync_api import Page

from workana_bot.apply import apply_to_job
from workana_bot.discover import JobListing
from workana_bot.rate_limit import already_applied
from workana_bot.workana_urls import BASE, job_slug

log = logging.getLogger(__name__)

DEFAULT_INVITATIONS_URL = "https://www.workana.com/workers/invitations"


@dataclass
class Invitation:
    job_id: str
    url: str
    title: str
    description: str = ""


def _invitations_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg.get("invitations") or {}


def invitations_enabled(cfg: dict[str, Any]) -> bool:
    return bool(_invitations_cfg(cfg).get("enabled", False))


def invitations_url(cfg: dict[str, Any]) -> str:
    return _invitations_cfg(cfg).get("url") or DEFAULT_INVITATIONS_URL


def discover_invitations(page: Page, cfg: dict[str, Any]) -> list[Invitation]:
    """Lista invitaciones pendientes en /workers/invitations."""
    url = invitations_url(cfg)
    page.goto(url, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    applied_path = cfg["paths"]["applied_db"]
    found: list[Invitation] = []
    seen: set[str] = set()
    items = page.locator(".project-item")
    count = items.count()

    for i in range(count):
        item = items.nth(i)
        link = item.locator('a[href*="/job/"]').first
        if not link.count():
            continue

        href = (link.get_attribute("href") or "").strip()
        if not href:
            continue
        if not href.startswith("http"):
            href = urljoin(BASE, href)

        job_id = job_slug(href)
        if not job_id or job_id in seen:
            continue
        seen.add(job_id)

        if already_applied(applied_path, job_id):
            continue

        raw_title = link.inner_text().strip()
        title = re.sub(r"\s+", " ", raw_title.split("\n")[0]).strip() or job_id
        snippet = re.sub(r"\s+", " ", item.inner_text().strip())[:800]

        found.append(
            Invitation(
                job_id=job_id,
                url=href,
                title=title,
                description=snippet,
            )
        )

    log.info("Invitaciones pendientes: %d (de %d en página)", len(found), count)
    return found


def respond_to_invitation(
    page: Page,
    cfg: dict[str, Any],
    invitation: Invitation,
) -> dict[str, Any]:
    job = JobListing(
        job_id=invitation.job_id,
        url=invitation.url,
        title=invitation.title,
        description=invitation.description,
        proposal_url="",
    )
    return apply_to_job(page, cfg, job, is_invitation=True)


def process_pending_invitations(page: Page, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Responde de inmediato a todas las invitaciones sin postular."""
    if not invitations_enabled(cfg):
        return []

    results: list[dict[str, Any]] = []
    for invitation in discover_invitations(page, cfg):
        log.info("Respondiendo invitación: %s", invitation.title[:70])
        res = respond_to_invitation(page, cfg, invitation)
        results.append(res)
        if res.get("success"):
            print(f"  Invitación OK: {invitation.title[:60]}")
        elif res.get("skipped"):
            print(f"  Invitación omitida (ya respondida): {invitation.title[:60]}")
        else:
            print(f"  Invitación falló: {invitation.title[:60]} — {res.get('error')}")
    return results
