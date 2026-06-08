from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from playwright.sync_api import Page

from workana_bot.messaging import (
    ChatMessage,
    click_accept_offer,
    client_waiting_reply,
    extract_thread_messages,
    find_accept_buttons,
    message_hash,
    send_inbox_message,
)
from workana_bot.proposal import generate_message_reply
from workana_bot.rate_limit import (
    already_replied_to_message,
    mark_message_replied,
    mark_offer_accepted,
    offer_already_accepted,
)
from workana_bot.workana_urls import BASE, INBOX_URL, job_slug

log = logging.getLogger(__name__)

WAITING_ANSWER_URL = (
    "https://www.workana.com/my_projects?type_company=worker&filter=waiting_answer"
)


@dataclass
class MessageThread:
    job_id: str
    title: str
    thread_url: str
    preview: str = ""
    needs_reply: bool = False
    has_client_offer: bool = False


def _messages_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return cfg.get("messages") or {}


def messages_enabled(cfg: dict[str, Any]) -> bool:
    return bool(_messages_cfg(cfg).get("enabled", False))


def auto_accept_enabled(cfg: dict[str, Any]) -> bool:
    return bool(_messages_cfg(cfg).get("auto_accept_client_offers", True))


def _worker_slug(cfg: dict[str, Any]) -> str:
    custom = _messages_cfg(cfg).get("worker_slug") or ""
    if custom:
        return custom.strip().lower()
    name = (cfg.get("profile") or {}).get("name", "freelancer")
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "freelancer"


def _thread_url(job_id: str, worker_slug: str) -> str:
    return f"{BASE}/inbox/{job_id}/{worker_slug}"


def discover_message_threads(page: Page, cfg: dict[str, Any]) -> list[MessageThread]:
    """Hilos con mensajes del cliente pendientes o ofertas por aceptar."""
    worker = _worker_slug(cfg)
    found: list[MessageThread] = []
    seen: set[str] = set()

    urls = [INBOX_URL, WAITING_ANSWER_URL]
    extra = _messages_cfg(cfg).get("inbox_urls") or []
    urls.extend(extra)

    for list_url in urls:
        page.goto(list_url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        links = page.locator('a[href*="/messages/index/"], a[href*="/inbox/"]')
        for i in range(links.count()):
            a = links.nth(i)
            try:
                href = (a.get_attribute("href") or "").strip()
                preview = re.sub(r"\s+", " ", (a.inner_text() or "").strip())
                if not href:
                    continue
                if not href.startswith("http"):
                    href = urljoin(BASE, href)

                job_id = job_slug(href)
                if not job_id or job_id in seen:
                    continue

                # "Nueva propuesta" = nosotros enviamos; "Nuevo mensaje" = cliente escribió
                if "Nueva propuesta" in preview and "Nuevo mensaje" not in preview:
                    continue

                needs_reply = "Nuevo mensaje" in preview
                has_offer = any(
                    w in preview.lower()
                    for w in (
                        "aceptar presupuesto",
                        "aceptar propuesta",
                        "te eligió",
                        "te eligio",
                        "oferta del cliente",
                    )
                )
                if not needs_reply and not has_offer:
                    continue

                seen.add(job_id)
                title = preview.split("|")[0].strip() if "|" in preview else job_id
                found.append(
                    MessageThread(
                        job_id=job_id,
                        title=title[:120],
                        thread_url=_thread_url(job_id, worker),
                        preview=preview[:300],
                        needs_reply=needs_reply,
                        has_client_offer=has_offer,
                    )
                )
            except Exception:
                continue

    log.info("Hilos de mensajes a revisar: %d", len(found))
    return found


def _load_thread_context(page: Page, thread: MessageThread) -> tuple[list[ChatMessage], str]:
    page.goto(thread.thread_url, wait_until="domcontentloaded")
    page.wait_for_timeout(3000)
    messages = extract_thread_messages(page)
    title = thread.title
    heading = page.locator("h1, h2, .project-title, [class*='title']").first
    if heading.count():
        try:
            t = heading.inner_text().strip()
            if t:
                title = t[:120]
        except Exception:
            pass
    return messages, title


def respond_to_thread(
    page: Page,
    cfg: dict[str, Any],
    thread: MessageThread,
) -> dict[str, Any]:
    result = {
        "job_id": thread.job_id,
        "title": thread.title,
        "success": False,
        "skipped": False,
        "error": None,
        "action": None,
    }
    db = cfg["paths"]["messages_db"]
    messages, title = _load_thread_context(page, thread)

    if auto_accept_enabled(cfg) and not offer_already_accepted(db, thread.job_id):
        if find_accept_buttons(page):
            if click_accept_offer(page):
                mark_offer_accepted(db, thread.job_id, {"title": title})
                result["success"] = True
                result["action"] = "accepted_offer"
                print(f"  Oferta aceptada: {title[:60]}")
                return result

    pending = client_waiting_reply(messages)
    if not pending:
        result["skipped"] = True
        result["error"] = "sin_mensaje_pendiente"
        return result

    msg_id = message_hash(pending.text)
    if already_replied_to_message(db, thread.job_id, msg_id):
        result["skipped"] = True
        result["error"] = "ya_respondido"
        return result

    history = "\n".join(
        f"{'Cliente' if m.sender == 'client' else 'Yo'}: {m.text[:400]}"
        for m in messages[-8:]
        if m.sender in ("client", "self")
    )
    reply = generate_message_reply(cfg, title, pending.text, history)
    if not send_inbox_message(page, reply):
        result["error"] = "no_se_pudo_enviar"
        return result

    mark_message_replied(
        db,
        thread.job_id,
        msg_id,
        {"title": title, "client_message": pending.text[:300], "reply": reply[:300]},
    )
    result["success"] = True
    result["action"] = "replied"
    return result


def process_pending_messages(page: Page, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    if not messages_enabled(cfg):
        return []

    results: list[dict[str, Any]] = []
    for thread in discover_message_threads(page, cfg):
        log.info("Procesando hilo: %s", thread.title[:70])
        res = respond_to_thread(page, cfg, thread)
        results.append(res)
        if res.get("success"):
            action = res.get("action") or "ok"
            print(f"  Mensaje OK ({action}): {thread.title[:60]}")
        elif res.get("skipped"):
            print(f"  Mensaje omitido: {thread.title[:60]} — {res.get('error')}")
        else:
            print(f"  Mensaje falló: {thread.title[:60]} — {res.get('error')}")
    return results
