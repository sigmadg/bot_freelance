#!/usr/bin/env python3
"""Ejecuta el ciclo diario: descubrir → postular (máx según daily_limit en config)."""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime

from workana_bot.apply import apply_to_job
from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import ensure_dirs, load_config
from workana_bot.discover import discover_jobs
from workana_bot.invitations import invitations_enabled, process_pending_invitations
from workana_bot.messages import messages_enabled, process_pending_messages
from workana_bot.workana_urls import bid_url_for_job
from workana_bot.rate_limit import (
    get_daily_count,
    human_delay,
    increment_daily,
    is_within_active_hours,
    remaining_today,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Workana auto-apply (límite diario en config.yaml)")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Solo descubre proyectos, no envía propuestas",
    )
    parser.add_argument(
        "--force-hours",
        action="store_true",
        help="Ignora ventana horaria activa",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Máximo en esta ejecución (0 = hasta cupo diario)",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Más logs y detalle de errores",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    cfg = load_config()
    ensure_dirs(cfg)

    daily_limit = cfg["application"]["daily_limit"]
    remaining = remaining_today(cfg)
    if remaining <= 0:
        print(f"[{datetime.now():%H:%M}] Cupo diario agotado ({daily_limit}/día).")
        return 0

    if not args.force_hours and not is_within_active_hours(cfg):
        print(
            f"[{datetime.now():%H:%M}] Fuera de horario activo "
            f"({cfg['stealth']['active_hours_start']}-{cfg['stealth']['active_hours_end']}h). "
            "Usa --force-hours para forzar."
        )
        return 0

    run_limit = args.limit if args.limit > 0 else remaining
    run_limit = min(run_limit, remaining)

    print(f"Inicio — cupo restante hoy: {remaining}/{daily_limit}")

    pw, context, page = launch_context(cfg)
    try:
        if not ensure_logged_in(page, cfg):
            print("Error: no se pudo iniciar sesión. Revisa .env o inicia sesión manual en el navegador.")
            return 1

        if invitations_enabled(cfg):
            inv_results = process_pending_invitations(page, cfg)
            inv_ok = sum(1 for r in inv_results if r.get("success"))
            if inv_results:
                print(f"Invitaciones respondidas al inicio: {inv_ok}/{len(inv_results)}")

        if messages_enabled(cfg):
            msg_results = process_pending_messages(page, cfg)
            msg_ok = sum(1 for r in msg_results if r.get("success"))
            if msg_results:
                print(f"Mensajes/aceptaciones al inicio: {msg_ok}/{len(msg_results)}")

        # Buscar más candidatos que el cupo por si algunos fallan o ya estaban postulados
        pool = min(run_limit * 4, 120)
        jobs = discover_jobs(cfg, page, limit=pool, fetch_details=False)
        if not jobs:
            print(
                "No se encontraron proyectos nuevos en la categoría. "
                "Revisa login, la URL en config.yaml o data/applied.json."
            )
            return 0

        print(f"Encontrados {len(jobs)} candidatos nuevos (objetivo: {run_limit} envíos).")
        if args.dry_run:
            for j in jobs[:run_limit]:
                print(f"  - {j.title[:60]} → {j.url}")
            return 0

        applied = 0
        skipped = 0
        failed = 0
        for idx, job in enumerate(jobs, start=1):
            if remaining_today(cfg) <= 0:
                print("Cupo diario alcanzado.")
                break
            if applied >= run_limit:
                break

            if idx % 2 == 0:
                if invitations_enabled(cfg):
                    inv_results = process_pending_invitations(page, cfg)
                    inv_ok = sum(1 for r in inv_results if r.get("success"))
                    if inv_ok:
                        print(f"  Invitaciones nuevas respondidas: {inv_ok}")
                if messages_enabled(cfg):
                    msg_results = process_pending_messages(page, cfg)
                    msg_ok = sum(1 for r in msg_results if r.get("success"))
                    if msg_ok:
                        print(f"  Mensajes/aceptaciones procesados: {msg_ok}")

            print(f"[{idx}/{len(jobs)}] Postulando: {job.title[:50]}...")
            print(f"  → {bid_url_for_job(job.job_id)}")
            res = apply_to_job(page, cfg, job)
            if res.get("skipped"):
                skipped += 1
                print("  Omitido: ya tenías propuesta en este proyecto.")
                continue
            if res["success"]:
                applied += 1
                increment_daily(cfg["paths"]["daily_counter"])
                att = "con ZIP" if res.get("attachment") else "sin adjunto"
                print(f"  OK ({applied}/{run_limit}) — {att}")
            else:
                failed += 1
                err = res.get("error")
                print(f"  Falló: {err}")
                if res.get("form_url"):
                    print(f"  URL: {res['form_url']}")
                print("  Ver data/debug/ si hay captura.")

            if applied < run_limit and remaining_today(cfg) > 0:
                human_delay(cfg)

        if applied == 0 and jobs:
            print(
                f"Aviso: 0 envíos nuevos ({skipped} omitidos, {failed} fallidos). "
                "Vuelve a ejecutar con -v o revisa data/debug/."
            )

        print(
            f"Fin — enviadas esta sesión: {applied}. "
            f"Total hoy: {get_daily_count(cfg['paths']['daily_counter'])}/{daily_limit}"
        )
    finally:
        context.close()
        pw.stop()

    return 0


if __name__ == "__main__":
    sys.exit(main())
