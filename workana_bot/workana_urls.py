from __future__ import annotations

from urllib.parse import urlparse

BASE = "https://www.workana.com"
INVITATIONS_URL = f"{BASE}/workers/invitations"
INBOX_URL = f"{BASE}/inbox"
MESSAGES_URL = f"{BASE}/users/messages"


def job_slug(url: str) -> str:
    path = urlparse(url).path.rstrip("/")
    parts = [p for p in path.split("/") if p]
    if "job" in parts:
        idx = parts.index("job")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    if "bid" in parts:
        idx = parts.index("bid")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return parts[-1] if parts else ""


def proposal_form_urls(job_url: str) -> list[str]:
    """URLs del editor de propuesta (Workana usa messages/bid principalmente)."""
    slug = job_slug(job_url)
    if not slug:
        return []
    return [
        f"https://www.workana.com/messages/bid/{slug}",
        f"https://www.workana.com/es/messages/bid/{slug}",
        f"https://www.workana.com/es/ui/projects/{slug}/edit",
        f"https://www.workana.com/ui/projects/{slug}/edit",
    ]


def bid_url_for_job(job_url_or_id: str) -> str:
    slug = job_slug(job_url_or_id)
    if not slug:
        slug = job_url_or_id
    return f"https://www.workana.com/messages/bid/{slug}"
