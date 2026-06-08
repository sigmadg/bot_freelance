from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import Locator, Page

from workana_bot.discover import JobListing, fetch_job_detail
from workana_bot.frames import find_bid_frame
from workana_bot.mini_project import build_mini_project
from workana_bot.proposal import generate_invitation_response, generate_proposal
from workana_bot.rate_limit import mark_applied
from workana_bot.workana_urls import bid_url_for_job, job_slug, proposal_form_urls

log = logging.getLogger(__name__)


def _debug_screenshot(page: Page, cfg: dict[str, Any], name: str) -> None:
    debug_dir = Path(cfg["paths"]["data_dir"]) / "debug"
    debug_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%H%M%S")
    path = debug_dir / f"{name}_{ts}.png"
    try:
        page.screenshot(path=str(path), full_page=True)
        log.info("Screenshot: %s", path)
    except Exception as e:
        log.warning("No screenshot: %s", e)


def _parse_number(text: str) -> float | None:
    if not text:
        return None
    cleaned = re.sub(r"[^\d.,]", "", text.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_minimum_from_page(page: Page) -> float | None:
    hints = page.get_by_text(
        re.compile(r"presupuesto mínimo|presupuesto minimo|minimum budget", re.I)
    )
    for i in range(min(hints.count(), 3)):
        txt = hints.nth(i).inner_text()
        for n in re.findall(r"[\d.,]+", txt):
            v = _parse_number(n)
            if v and v >= 10:
                return v
    return None


def _is_standard_bid_form(page: Page) -> bool:
    return page.locator('input[name="bid[amount]"]').count() > 0


def _find_minimum_bid(page: Page) -> float | None:
    v = _parse_minimum_from_page(page)
    if v:
        return v
    inputs = page.locator(
        'input[name*="amount"], input[name*="budget"], input[name*="price"], '
        'input[name*="bid"], input[id*="amount"], input[type="number"], '
        'input[inputmode="numeric"], input[inputmode="decimal"]'
    )
    for i in range(min(inputs.count(), 8)):
        el = inputs.nth(i)
        min_attr = el.get_attribute("min")
        placeholder = el.get_attribute("placeholder") or ""
        aria = el.get_attribute("aria-label") or ""
        for raw in (min_attr, placeholder, aria):
            if not raw:
                continue
            for token in re.findall(r"[\d.,]+", raw):
                v = _parse_number(token)
                if v and v > 0:
                    return v

    hints = page.get_by_text(re.compile(r"mínimo|minimo|minimum|desde", re.I))
    for i in range(min(hints.count(), 5)):
        txt = hints.nth(i).inner_text()
        for n in re.findall(r"[\d.,]+", txt):
            v = _parse_number(n)
            if v and v > 0:
                return v
    return None


def _fill_bid(page: Page, cfg: dict[str, Any]) -> None:
    minimum = _find_minimum_bid(page)
    amount = minimum if minimum else 10000
    val = str(int(amount) if amount == int(amount) else amount)

    # Panel derecho "Tu propuesta" en messages/bid
    aside = page.locator('[class*="sidebar"], aside, [class*="proposal"], [class*="bid"]')
    scopes = [page]
    if aside.count():
        scopes.insert(0, aside.first)

    selectors = [
        'input[name*="amount"]',
        'input[name*="budget"]',
        'input[name*="price"]',
        'input[name*="bid"]',
        'input[name*="value"]',
        'input[id*="amount"]',
        'input[type="number"]',
        'input[inputmode="numeric"]',
        'input[inputmode="decimal"]',
    ]
    for scope in scopes:
        for sel in selectors:
            loc = scope.locator(sel)
            for i in range(min(loc.count(), 6)):
                el = loc.nth(i)
                try:
                    if el.is_visible():
                        el.click()
                        el.fill(val)
                        return
                except Exception:
                    continue


def _fill_delivery_days(page: Page, cfg: dict[str, Any]) -> None:
    days = str(cfg["application"]["default_delivery_days"])
    for sel in (
        'input[name*="delivery"]',
        'input[name*="days"]',
        'input[id*="delivery"]',
        'select[name*="delivery"]',
        'select[name*="days"]',
    ):
        loc = page.locator(sel).first
        if loc.count() and loc.is_visible():
            tag = loc.evaluate("el => el.tagName.toLowerCase()")
            if tag == "select":
                try:
                    loc.select_option(label=days)
                except Exception:
                    loc.select_option(value=days)
            else:
                loc.fill(days)
            return


def _first_visible(loc: Locator, max_n: int = 8) -> Locator | None:
    for i in range(min(loc.count(), max_n)):
        el = loc.nth(i)
        try:
            if el.is_visible():
                return el
        except Exception:
            continue
    return None


def _message_composer(page: Page) -> Locator | None:
    """Caja 'Enviar mensaje' en messages/bid."""
    by_placeholder = page.get_by_placeholder(re.compile(r"enviar mensaje|mensaje", re.I))
    el = _first_visible(by_placeholder)
    if el:
        return el
    areas = page.locator(
        'textarea[placeholder*="mensaje"], textarea[placeholder*="message"], '
        'textarea[name*="message"], textarea[name*="proposal"], textarea'
    )
    return _first_visible(areas)


def _fill_proposal_text(page: Page, text: str) -> bool:
    el = _message_composer(page)
    if el:
        el.scroll_into_view_if_needed()
        el.click()
        el.fill(text)
        return True

    for sel in ('[contenteditable="true"]', '.ql-editor', '[role="textbox"]'):
        ed = _first_visible(page.locator(sel))
        if ed:
            ed.click()
            ed.fill(text)
            return True
    return False


def _wait_file_upload(page: Page, timeout_ms: int = 90000) -> None:
    uploading = page.get_by_text(
        re.compile(r"subiendo tu archivo|uploading|aguarda", re.I)
    )
    try:
        if uploading.count() and uploading.first.is_visible():
            uploading.first.wait_for(state="hidden", timeout=timeout_ms)
    except Exception:
        page.wait_for_timeout(5000)


def _dismiss_modals(page: Page) -> None:
    """Cierra diálogos que bloquean el formulario tras el primer envío."""
    for pat in (r"^no, cancelar$", r"^no cancelar$", r"^cancelar$", r"^×$"):
        btn = page.get_by_role("button", name=re.compile(pat, re.I))
        for i in range(min(btn.count(), 3)):
            try:
                el = btn.nth(i)
                if el.is_visible():
                    el.click()
                    page.wait_for_timeout(400)
            except Exception:
                pass


def _can_submit_new_bid(page: Page) -> bool:
    amt = page.locator('input[name="bid[amount]"]')
    submit = page.locator('input[type="submit"][value*="Enviar"]')
    try:
        return (
            amt.count() > 0
            and amt.first.is_visible()
            and submit.count() > 0
            and submit.first.is_visible()
        )
    except Exception:
        return False


def _wait_for_bid_form(page: Page, job_id: str, timeout_ms: int = 25000) -> bool:
    deadline = timeout_ms // 500
    for _ in range(deadline):
        if job_id in page.url and _can_submit_new_bid(page):
            return True
        if job_id in page.url and _already_has_proposal(page, job_id):
            return True
        page.wait_for_timeout(500)
    return _can_submit_new_bid(page)


def _already_has_proposal(page: Page, job_id: str) -> bool:
    """Solo True si en ESTE proyecto ya no se puede enviar presupuesto nuevo."""
    if job_id not in page.url:
        return False
    if _can_submit_new_bid(page):
        return False
    return page.get_by_role(
        "button", name=re.compile(r"mejorar propuesta", re.I)
    ).count() > 0 or page.get_by_text(
        re.compile(r"tu propuesta actual", re.I)
    ).count() > 0


def _attach_file(page: Page, zip_path: Path, cfg: dict[str, Any]) -> bool:
    if not zip_path.exists():
        return False
    max_mb = cfg["application"].get("max_attachment_mb", 5)
    if zip_path.stat().st_size / (1024 * 1024) > max_mb:
        return False

    # Botón que revela input file
    for btn_text in ("Adjuntar", "adjuntar", "Archivo", "archivo", "Attach"):
        btn = page.get_by_role("button", name=re.compile(btn_text, re.I))
        if btn.count():
            try:
                btn.first.click()
                page.wait_for_timeout(800)
            except Exception:
                pass

    # Clip junto a "Enviar mensaje"
    clip = page.locator(
        'button[aria-label*="adjunt"], button[aria-label*="attach"], '
        '[class*="attach"] button, label[for*="file"]'
    )
    if clip.count():
        try:
            clip.first.click()
            page.wait_for_timeout(500)
        except Exception:
            pass

    inputs = page.locator('input[type="file"]')
    for i in range(inputs.count()):
        inp = inputs.nth(i)
        try:
            inp.set_input_files(str(zip_path.resolve()))
            _wait_file_upload(page)
            return True
        except Exception:
            continue
    return False


def _click_submit(page: Page) -> bool:
    composer = _message_composer(page)
    if composer:
        # Botón enviar (avión) junto al textarea
        parent = composer.locator("xpath=ancestor::*[self::form or self::div][1]")
        for scope in (parent, page):
            send_btn = scope.locator(
                'button[type="submit"], button[class*="send"], '
                'button[class*="primary"]:not(:has-text("Mejorar"))'
            )
            el = _first_visible(send_btn)
            if el:
                try:
                    if "mejorar" in (el.inner_text() or "").lower():
                        continue
                except Exception:
                    pass
                el.scroll_into_view_if_needed()
                el.click()
                page.wait_for_timeout(5000)
                return True

    patterns = [
        re.compile(r"^enviar propuesta$", re.I),
        re.compile(r"enviar propuesta", re.I),
        re.compile(r"^enviar$", re.I),
        re.compile(r"postular", re.I),
    ]
    for pat in patterns:
        btn = page.get_by_role("button", name=pat)
        el = _first_visible(btn)
        if el:
            el.scroll_into_view_if_needed()
            el.click()
            page.wait_for_timeout(5000)
            return True
    return False


def _bid_context(page: Page):
    """Contexto DOM del wizard (main o iframe)."""
    fr = find_bid_frame(page)
    return fr


def _is_full_bid_wizard(page: Page) -> bool:
    ctx = _bid_context(page)
    if ctx.get_by_text(re.compile(r"enviar proposta|enviar propuesta", re.I)).count() > 0:
        return True
    if ctx.get_by_text(
        re.compile(
            r"detalhes da proposta|detalles de tu propuesta|"
            r"informações da proposta|información de la propuesta",
            re.I,
        )
    ).count() > 0:
        return True
    return False


def _has_proposal_form(page: Page) -> bool:
    if _is_standard_bid_form(page):
        return True
    if _is_full_bid_wizard(page):
        return True
    return False


def _fill_wizard_details(page: Page, text: str) -> bool:
    ctx = _bid_context(page)
    for pat in (
        r"detalhes da proposta",
        r"detalles de tu propuesta",
        r"detalles de la propuesta",
        r"describe tu propuesta",
        r"descreva sua proposta",
    ):
        label = ctx.get_by_text(re.compile(pat, re.I))
        if label.count():
            ta = label.first.locator("xpath=following::textarea[1]")
            if ta.count():
                ta.scroll_into_view_if_needed()
                ta.fill(text)
                return True

    for sel in ("textarea", '[contenteditable="true"]'):
        loc = ctx.locator(sel)
        best: Locator | None = None
        best_h = 0.0
        for i in range(loc.count()):
            el = loc.nth(i)
            try:
                if not el.is_visible():
                    continue
                box = el.bounding_box()
                if box and box["height"] > best_h:
                    best_h = box["height"]
                    best = el
            except Exception:
                continue
        if best and best_h > 60:
            best.scroll_into_view_if_needed()
            best.fill(text)
            return True
    return False


def _fill_wizard_days(page: Page, cfg: dict[str, Any]) -> None:
    ctx = _bid_context(page)
    days = str(cfg["application"]["default_delivery_days"])
    for pat in (
        r"quanto tempo você precisa",
        r"quanto tempo voce precisa",
        r"cuánto tiempo necesitas",
        r"cuanto tiempo necesitas",
    ):
        label = ctx.get_by_text(re.compile(pat, re.I))
        if label.count():
            inp = label.first.locator("xpath=following::input[1]")
            if inp.count():
                inp.fill(days)
                return
    for loc in ctx.locator('input[type="number"]'):
        try:
            if loc.is_visible():
                loc.fill(days)
                return
        except Exception:
            continue


def _attach_wizard_file(page: Page, zip_path: Path, cfg: dict[str, Any]) -> bool:
    ctx = _bid_context(page)
    for pat in (
        r"adicionar arquivo",
        r"agregar archivo",
        r"adjuntar archivo",
    ):
        btn = ctx.get_by_text(re.compile(pat, re.I))
        if btn.count():
            try:
                btn.first.click()
                page.wait_for_timeout(600)
            except Exception:
                pass
    inputs = ctx.locator('input[type="file"]')
    for i in range(inputs.count()):
        try:
            inputs.nth(i).set_input_files(str(zip_path.resolve()))
            _wait_file_upload(page)
            return True
        except Exception:
            continue
    return _attach_file(page, zip_path, cfg)


def _click_wizard_submit(page: Page) -> bool:
    ctx = _bid_context(page)
    for loc in (
        ctx.get_by_role("button", name=re.compile(r"enviar proposta|enviar propuesta", re.I)),
        ctx.get_by_text(re.compile(r"^enviar proposta$|^enviar propuesta$", re.I)),
    ):
        if loc.count():
            target = loc.last
            target.scroll_into_view_if_needed()
            page.wait_for_timeout(400)
            target.click()
            page.wait_for_timeout(6000)
            return True
    return False


def _apply_full_wizard(
    page: Page,
    cfg: dict[str, Any],
    job: JobListing,
    proposal_text: str,
    zip_path: Path | None,
) -> tuple[bool, bool, str | None]:
    """Formulario largo con Detalhes + botón Enviar propuesta."""
    has_attachment = False
    if zip_path and cfg["application"]["attach_mini_project"]:
        has_attachment = _attach_wizard_file(page, zip_path, cfg)

    if not _fill_wizard_details(page, proposal_text):
        return False, has_attachment, "campo_detalhes_no_encontrado"

    _fill_wizard_days(page, cfg)
    _fill_bid(page, cfg)
    _wait_file_upload(page)
    page.wait_for_timeout(500)

    if not _click_wizard_submit(page):
        return False, has_attachment, "boton_enviar_propuesta_no_encontrado"
    return True, has_attachment, None


def _apply_standard_bid_form(
    page: Page,
    cfg: dict[str, Any],
    proposal_text: str,
    zip_path: Path | None,
) -> tuple[bool, bool, str | None]:
    """Formulario messages/bid con bid[amount] y Enviar presupuesto."""
    amount = _find_minimum_bid(page) or 1050
    val = str(int(amount) if amount == int(amount) else amount)

    amt = page.locator('input[name="bid[amount]"]').first
    if amt.count() and amt.is_visible():
        amt.fill(val)

    days = cfg["application"]["default_delivery_days"]
    for sel in ('input[name="bid[deliveryTime]"]', 'input[name="bid[hours]"]'):
        dt = page.locator(sel).first
        if dt.count() and dt.is_visible():
            dt.fill(f"{days} días")
            break

    ta = page.locator("textarea:visible").first
    if not ta.count():
        return False, False, "textarea_propuesta_no_encontrada"
    ta.scroll_into_view_if_needed()
    ta.fill(proposal_text)

    has_attachment = False
    if zip_path and zip_path.exists():
        file_inp = page.locator(
            'input[name="message.attachments"], input[type="file"]'
        ).first
        if file_inp.count():
            try:
                file_inp.set_input_files(str(zip_path.resolve()))
                _wait_file_upload(page)
                has_attachment = True
            except Exception:
                pass

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(500)

    submit = page.locator(
        'input[type="submit"][value*="Enviar"], '
        'button:has-text("Enviar presupuesto"), '
        'button:has-text("Enviar propuesta")'
    ).first
    if not submit.count():
        return False, has_attachment, "boton_enviar_presupuesto_no_encontrado"

    submit.scroll_into_view_if_needed()
    submit.click()
    page.wait_for_timeout(6000)
    return True, has_attachment, None


def _apply_chat_bid(
    page: Page,
    cfg: dict[str, Any],
    proposal_text: str,
    zip_path: Path | None,
) -> tuple[bool, bool, str | None]:
    has_attachment = False
    if zip_path and cfg["application"]["attach_mini_project"]:
        has_attachment = _attach_file(page, zip_path, cfg)

    _fill_bid(page, cfg)
    _fill_delivery_days(page, cfg)

    if not _fill_proposal_text(page, proposal_text):
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(500)
        if not _fill_proposal_text(page, proposal_text):
            return False, has_attachment, "campo_mensaje_no_encontrado"

    _wait_file_upload(page)
    if not _click_submit(page):
        return False, has_attachment, "boton_enviar_no_encontrado"
    return True, has_attachment, None


def _open_via_job_page(page: Page, job: JobListing) -> bool:
    page.goto(job.url, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)

    # Enlace directo al editor
    edit_link = page.locator('a[href*="/ui/projects/"][href*="/edit"]').first
    if edit_link.count():
        href = edit_link.get_attribute("href") or ""
        if href:
            page.goto(href if href.startswith("http") else f"https://www.workana.com{href}")
            page.wait_for_timeout(3000)
            return _has_proposal_form(page)

    # Enlace de ESTE proyecto (no el primero de la página)
    bid_cta = page.locator(f'a[href*="/messages/bid/{job.job_id}"]').first
    if bid_cta.count() and bid_cta.is_visible():
        bid_cta.click()
        page.wait_for_timeout(5000)
        if _has_proposal_form(page):
            return True

    for pat in (
        re.compile(r"envía una propuesta", re.I),
        re.compile(r"enviar propuesta", re.I),
        re.compile(r"enviar uma proposta", re.I),
        re.compile(r"postular", re.I),
    ):
        btn = page.get_by_role("link", name=pat)
        if not btn.count():
            btn = page.get_by_role("button", name=pat)
        el = _first_visible(btn)
        if el:
            el.click()
            page.wait_for_timeout(5000)
            if _has_proposal_form(page):
                return True
            # Puede redirigir a login o ui/projects
            if "/ui/projects/" in page.url:
                return _has_proposal_form(page)

    return _has_proposal_form(page)


def open_proposal_form(page: Page, job: JobListing, cfg: dict[str, Any]) -> bool:
    """Abre el formulario bid[amount] del proyecto correcto."""
    _dismiss_modals(page)

    primary = bid_url_for_job(job.job_id)
    urls_to_try: list[str] = [primary]
    if job.proposal_url and job.proposal_url not in urls_to_try:
        urls_to_try.append(job.proposal_url)
    for u in proposal_form_urls(job.url):
        if u not in urls_to_try:
            urls_to_try.append(u)

    for form_url in urls_to_try:
        try:
            page.goto(form_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(2000)
            _dismiss_modals(page)
            if _wait_for_bid_form(page, job.job_id):
                log.info("Formulario listo en %s", page.url)
                return True
            if _already_has_proposal(page, job.job_id):
                log.info("Propuesta previa detectada en %s", page.url)
                return True
        except Exception as e:
            log.debug("URL falló %s: %s", form_url, e)

    if _open_via_job_page(page, job):
        _dismiss_modals(page)
        if _wait_for_bid_form(page, job.job_id) or _already_has_proposal(page, job.job_id):
            return True

    _debug_screenshot(page, cfg, f"no_form_{job_slug(job.url)}")
    return False


def _proposal_sent_ok(page: Page, job_id: str) -> bool:
    if _already_has_proposal(page, job_id):
        return True
    body = (page.content() or "").lower()
    if any(
        w in body
        for w in (
            "propuesta enviada",
            "presupuesto enviado",
            "propuesta fue enviada",
            "enviada con éxito",
            "enviada correctamente",
            "successfully",
            "ya enviaste",
            "tu propuesta actual",
            "mejorar propuesta",
        )
    ):
        return True
    # Tras enviar, el formulario bid[amount] suele desaparecer o deshabilitarse
    if _is_standard_bid_form(page):
        submit = page.locator('input[type="submit"][value*="Enviar"]')
        if submit.count() == 0 or not submit.first.is_visible():
            return True
    if page.get_by_text(re.compile(r"flujo piloto|LangChain|n8n", re.I)).count() > 0:
        if not page.get_by_text(re.compile(r"subiendo tu archivo", re.I)).count():
            return True
    return False


def apply_to_job(
    page: Page,
    cfg: dict[str, Any],
    job: JobListing,
    *,
    is_invitation: bool = False,
) -> dict[str, Any]:
    result = {
        "job_id": job.job_id,
        "url": job.url,
        "success": False,
        "error": None,
        "skipped": False,
        "attachment": False,
        "form_url": None,
    }

    try:
        job = fetch_job_detail(page, job)
    except Exception:
        pass

    if not open_proposal_form(page, job, cfg):
        result["error"] = "formulario_no_encontrado"
        return result

    result["form_url"] = page.url

    if _already_has_proposal(page, job.job_id):
        log.info("Ya existe propuesta en %s — omitiendo reenvío", job.job_id)
        mark_applied(
            cfg["paths"]["applied_db"],
            job.job_id,
            {"url": job.url, "title": job.title, "skipped": "ya_postulado"},
        )
        result["skipped"] = True
        result["success"] = False
        result["error"] = "ya_postulado"
        return result

    art_dir = Path(cfg["paths"]["artifacts_dir"])
    zip_path: Path | None = None
    attach = cfg["application"]["attach_mini_project"]
    if is_invitation:
        attach = cfg.get("invitations", {}).get(
            "attach_mini_project", attach
        )
    if attach:
        zip_path = build_mini_project(job.title, job.description, art_dir)

    if is_invitation:
        proposal_text = generate_invitation_response(
            cfg, job.title, job.description, bool(zip_path)
        )
    else:
        proposal_text = generate_proposal(
            cfg, job.title, job.description, bool(zip_path)
        )
    if zip_path:
        arch_dir = zip_path.parent / zip_path.stem.replace("_demo", "")
        arch_path = arch_dir / "ARCHITECTURE.md"
        if arch_path.exists():
            proposal_text += "\n\n---\n\n" + arch_path.read_text(encoding="utf-8")[:1500]

    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)

    if _is_standard_bid_form(page):
        log.info("Formulario estándar bid[amount] + Enviar presupuesto")
        ok, has_attachment, err = _apply_standard_bid_form(
            page, cfg, proposal_text, zip_path
        )
    elif _is_full_bid_wizard(page):
        log.info("Wizard completo de propuesta")
        ok, has_attachment, err = _apply_full_wizard(
            page, cfg, job, proposal_text, zip_path
        )
    else:
        log.info("Formulario chat messages/bid")
        ok, has_attachment, err = _apply_chat_bid(
            page, cfg, proposal_text, zip_path
        )

    result["attachment"] = has_attachment
    if not ok:
        result["error"] = err
        _debug_screenshot(page, cfg, f"fail_{job.job_id}")
        return result

    page.wait_for_timeout(3000)
    _dismiss_modals(page)
    result["success"] = _proposal_sent_ok(page, job.job_id)

    if not result["success"]:
        result["error"] = "envio_no_confirmado"
        _debug_screenshot(page, cfg, f"uncertain_{job.job_id}")
    else:
        mark_applied(
            cfg["paths"]["applied_db"],
            job.job_id,
            {
                "url": job.url,
                "title": job.title,
                "attachment": has_attachment,
                "form_url": result["form_url"],
                "source": "invitation" if is_invitation else "search",
            },
        )

    return result
