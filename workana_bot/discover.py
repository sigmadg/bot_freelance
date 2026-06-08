from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

from playwright.sync_api import Page

from workana_bot.niche_filter import matches_niche_job, niche_filter_enabled
from workana_bot.workana_urls import bid_url_for_job, proposal_form_urls

BASE = "https://www.workana.com"


@dataclass
class JobListing:
    job_id: str
    url: str
    title: str
    description: str = ""
    proposal_url: str = ""


def _job_id_from_url(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    slug = path.split("/")[-1]
    return slug or url


def _normalize_job_url(href: str) -> str | None:
    if "/job/" not in href or "/jobs" in href:
        return None
    full = urljoin(BASE, href.split("?")[0])
    path = urlparse(full).path
    if not re.search(r"/job/[^/]+$", path):
        return None
    return full


def _passes_niche(job: JobListing, cfg: dict[str, Any]) -> bool:
    return matches_niche_job(job.title, job.job_id, job.description, cfg)


def _extract_jobs_from_page(page: Page) -> list[JobListing]:
    jobs: list[JobListing] = []
    anchors = page.locator('a[href*="/job/"]')
    seen: set[str] = set()

    for i in range(anchors.count()):
        href = anchors.nth(i).get_attribute("href") or ""
        full = _normalize_job_url(href)
        if not full:
            continue
        jid = _job_id_from_url(full)
        if jid in seen or len(jid) < 5:
            continue
        seen.add(jid)
        title = (anchors.nth(i).inner_text() or "").strip()[:200]
        if not title:
            title = jid.replace("-", " ").title()
        jobs.append(
            JobListing(
                job_id=jid,
                url=full,
                title=title,
                proposal_url=bid_url_for_job(jid),
            )
        )

    return jobs


def _load_listing_page(page: Page, url: str, *, fast: bool = False) -> None:
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    if fast:
        page.wait_for_timeout(1500)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(800)
        return
    page.wait_for_timeout(3500)
    for _ in range(4):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(1200)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(800)


def fetch_job_detail(page: Page, job: JobListing) -> JobListing:
    try:
        page.goto(job.url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)
        title_el = page.locator("h1").first
        if title_el.count():
            job.title = (title_el.inner_text() or job.title).strip()

        bid_link = page.locator(f'a[href*="/messages/bid/{job.job_id}"]').first
        if bid_link.count():
            href = bid_link.get_attribute("href") or ""
            if href:
                job.proposal_url = href if href.startswith("http") else urljoin(BASE, href)
        if not job.proposal_url:
            edit = page.locator('a[href*="/ui/projects/"][href*="/edit"]').first
            if edit.count():
                href = edit.get_attribute("href") or ""
                if href:
                    job.proposal_url = href if href.startswith("http") else urljoin(BASE, href)

        desc_parts: list[str] = []
        for sel in (
            '[class*="description"]',
            '[class*="project"]',
            "article",
            ".markdown",
            "main",
        ):
            loc = page.locator(sel)
            if loc.count():
                txt = (loc.first.inner_text() or "")[:4000]
                if len(txt) > 80:
                    desc_parts.append(txt)
                    break
        if desc_parts:
            job.description = desc_parts[0]
        elif job.description:
            pass
        else:
            job.description = job.title
    except Exception:
        job.description = job.title

    if not job.proposal_url:
        purls = proposal_form_urls(job.url)
        job.proposal_url = purls[0] if purls else ""
    return job


def discover_jobs(
    cfg: dict[str, Any],
    page: Page,
    limit: int,
    *,
    fetch_details: bool = False,
) -> list[JobListing]:
    """Lista proyectos desde el buscador. Por defecto NO abre cada ficha (eso va en apply)."""
    from workana_bot.rate_limit import already_applied

    urls = cfg["search"]["job_list_urls"]
    max_pages = cfg["search"]["max_pages_per_url"]
    applied_path = cfg["paths"]["applied_db"]

    result: list[JobListing] = []
    seen: set[str] = set()

    for list_url in urls:
        if len(result) >= limit:
            break
        for page_num in range(1, max_pages + 1):
            if len(result) >= limit:
                break
            sep = "&" if "?" in list_url else "?"
            url = f"{list_url}{sep}page={page_num}" if page_num > 1 else list_url
            try:
                _load_listing_page(page, url)
            except Exception:
                continue

            for job in _extract_jobs_from_page(page):
                if job.job_id in seen or already_applied(applied_path, job.job_id):
                    continue
                if niche_filter_enabled(cfg) and not _passes_niche(job, cfg):
                    continue
                seen.add(job.job_id)
                if fetch_details:
                    job = fetch_job_detail(page, job)
                    if niche_filter_enabled(cfg) and not _passes_niche(job, cfg):
                        seen.discard(job.job_id)
                        continue
                result.append(job)
                if len(result) >= limit:
                    break

    return result[:limit]


def discover_fresh_jobs(
    cfg: dict[str, Any],
    page: Page,
    limit: int = 1,
) -> list[JobListing]:
    """Primera página — proyectos recién publicados del nicho (Python/IA/ML/automatización)."""
    from workana_bot.rate_limit import already_applied

    urls = cfg["search"]["job_list_urls"]
    applied_path = cfg["paths"]["applied_db"]

    result: list[JobListing] = []
    seen: set[str] = set()

    for list_url in urls:
        if len(result) >= limit:
            break
        try:
            _load_listing_page(page, list_url, fast=True)
        except Exception:
            continue

        for job in _extract_jobs_from_page(page):
            if job.job_id in seen or already_applied(applied_path, job.job_id):
                continue
            seen.add(job.job_id)

            # Filtro rápido por título + slug (sin abrir ficha)
            if niche_filter_enabled(cfg) and not _passes_niche(job, cfg):
                continue

            # Confirmar con descripción completa
            job = fetch_job_detail(page, job)
            if niche_filter_enabled(cfg) and not _passes_niche(job, cfg):
                continue

            result.append(job)
            if len(result) >= limit:
                break

    return result[:limit]
