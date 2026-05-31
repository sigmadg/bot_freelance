#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import load_config
from workana_bot.frames import find_bid_frame, iter_child_frames

cfg = load_config()
bid_url = "https://www.workana.com/messages/bid/desarrollo-de-sistema-para-automatizar-tareas-de-comunicacion-online"

pw, ctx, page = launch_context(cfg)
try:
    ensure_logged_in(page, cfg)
    page.goto(bid_url, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(8000)
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(2000)

    print("frames:", len(page.frames))
    for i, fr in enumerate(page.frames):
        print(f" [{i}] {fr.url[:100] if fr.url else 'main'}")
        try:
            print("   textarea", fr.locator("textarea").count(), "ce", fr.locator('[contenteditable="true"]').count())
            print("   enviar proposta", fr.get_by_text("Enviar proposta").count())
            print("   detalhes", fr.get_by_text("Detalhes").count())
        except Exception as e:
            print("   err", e)

    bf = find_bid_frame(page)
    print("bid_frame url:", bf.url)
    print("bid enviar:", bf.get_by_text("Enviar proposta").count())
finally:
    ctx.close()
    pw.stop()
