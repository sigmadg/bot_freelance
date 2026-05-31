from __future__ import annotations

import re

from playwright.sync_api import Frame, Page


def iter_child_frames(page: Page) -> list[Frame]:
    return [f for f in page.frames if f != page.main_frame]


def find_frame_with_text(page: Page, pattern: str) -> Frame | None:
    rx = re.compile(pattern, re.I)
    for fr in page.frames:
        try:
            if fr.get_by_text(rx).count() > 0:
                return fr
        except Exception:
            continue
    return None


def find_bid_frame(page: Page) -> Frame:
    """Frame que contiene el wizard de propuesta (suele estar en iframe)."""
    for pat in (
        r"enviar proposta",
        r"enviar propuesta",
        r"detalhes da proposta",
        r"detalles de tu propuesta",
        r"informações da proposta",
    ):
        fr = find_frame_with_text(page, pat)
        if fr:
            return fr
    children = iter_child_frames(page)
    return children[0] if children else page.main_frame
