from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any

from playwright.sync_api import Page

log = logging.getLogger(__name__)


@dataclass
class ChatMessage:
    text: str
    sender: str  # client | self | proposal
    raw_class: str = ""


def _clean_message_text(text: str) -> str:
    text = re.sub(r"\s+Hace\s+.+$", "", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip()


def extract_thread_messages(page: Page) -> list[ChatMessage]:
    messages: list[ChatMessage] = []
    loc = page.locator(".message")
    for i in range(loc.count()):
        el = loc.nth(i)
        try:
            parent_cls = el.evaluate(
                "el => (el.parentElement && el.parentElement.className) || ''"
            )
            raw = el.inner_text()
            text = _clean_message_text(raw)
            if not text:
                continue
            if "bid-proposal" in parent_cls:
                sender = "proposal"
            elif "other" in parent_cls.split():
                sender = "client"
            else:
                sender = "self"
            messages.append(
                ChatMessage(text=text, sender=sender, raw_class=parent_cls or "")
            )
        except Exception:
            continue
    return messages


def client_waiting_reply(messages: list[ChatMessage]) -> ChatMessage | None:
    """Último mensaje del cliente sin respuesta nuestra después."""
    if not messages:
        return None
    for msg in reversed(messages):
        if msg.sender == "self":
            return None
        if msg.sender == "client":
            return msg
        # proposal inicial: seguir buscando mensajes del cliente
    return None


def message_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def send_inbox_message(page: Page, text: str) -> bool:
    composer = page.get_by_placeholder(
        re.compile(r"responder mensaje|enviar mensaje", re.I)
    )
    if not composer.count():
        composer = page.locator("textarea").last
    if not composer.count():
        log.warning("Composer de mensaje no encontrado")
        return False

    box = composer.first
    box.scroll_into_view_if_needed()
    box.click()
    box.fill(text)

    for sel in (
        "button.btn-send",
        'button[class*="btn-send"]',
        'button[type="submit"]',
    ):
        btn = page.locator(sel)
        for i in range(min(btn.count(), 4)):
            el = btn.nth(i)
            try:
                if el.is_visible():
                    el.click()
                    page.wait_for_timeout(3500)
                    return True
            except Exception:
                continue
    return False


def find_accept_buttons(page: Page) -> list[Any]:
    patterns = [
        re.compile(r"aceptar\s+(presupuesto|propuesta|proyecto|oferta)", re.I),
        re.compile(r"aceptar\s+trabajo", re.I),
        re.compile(r"iniciar\s+proyecto", re.I),
        re.compile(r"confirmar\s+(contrat|proyecto|acept)", re.I),
        re.compile(r"^aceptar$", re.I),
        re.compile(r"^aceitar$", re.I),
    ]
    found = []
    for pat in patterns:
        for loc in (
            page.get_by_role("button", name=pat),
            page.get_by_role("link", name=pat),
            page.locator("button, a").filter(has_text=pat),
        ):
            for i in range(min(loc.count(), 3)):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        label = re.sub(r"\s+", " ", (el.inner_text() or "").strip())
                        found.append((label, el))
                except Exception:
                    pass
    return found


def click_accept_offer(page: Page) -> bool:
    buttons = find_accept_buttons(page)
    if not buttons:
        return False
    label, el = buttons[0]
    log.info("Aceptando oferta del cliente: %s", label)
    el.scroll_into_view_if_needed()
    el.click()
    page.wait_for_timeout(2500)
    _confirm_accept_dialog(page)
    page.wait_for_timeout(3000)
    return True


def _confirm_accept_dialog(page: Page) -> None:
    for pat in (
        r"^s[ií],?\s*acept",
        r"^aceptar$",
        r"^confirmar$",
        r"^continuar$",
        r"^aceitar$",
    ):
        btn = page.get_by_role("button", name=re.compile(pat, re.I))
        for i in range(min(btn.count(), 3)):
            try:
                el = btn.nth(i)
                if el.is_visible():
                    el.click()
                    page.wait_for_timeout(1500)
                    return
            except Exception:
                pass
