#!/usr/bin/env python3
"""
Bot unificado Workana — en un solo proceso:

  1. Responder invitaciones (propuesta personalizada con Ollama)
  2. Responder mensajes del cliente + aceptar ofertas
  3. Postular a proyectos nuevos del nicho (hasta 10/día por defecto)
"""
from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import ensure_dirs, load_config
from workana_bot.rate_limit import is_within_active_hours
from workana_bot.watch_cycle import anything_enabled, run_watch_cycle, watch_all_interval


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Bot Workana: invitaciones + mensajes + postulaciones (Ollama local)"
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="Segundos entre ciclos (0 = config.yaml watch_all.poll_interval_seconds)",
    )
    parser.add_argument("--once", action="store_true", help="Un ciclo y termina")
    parser.add_argument("--force-hours", action="store_true", help="Ignora horario activo")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    cfg = load_config()
    ensure_dirs(cfg)

    if not anything_enabled(cfg):
        print("Activa invitations, messages o watch_jobs en config.yaml")
        return 1

    interval = watch_all_interval(cfg, args.interval)
    daily_limit = cfg["application"]["daily_limit"]

    print("=" * 56)
    print("  Bot Workana — invitaciones + mensajes + postulaciones")
    print(f"  Ciclo cada {interval}s | Cupo postulaciones: {daily_limit}/día")
    print("  LLM: Ollama local (propuestas y mensajes personalizados)")
    print("=" * 56)

    while True:
        started = datetime.now().strftime("%H:%M:%S")

        if not args.force_hours and not is_within_active_hours(cfg):
            print(f"[{started}] Fuera de horario activo. Usa --force-hours.")
            if args.once:
                return 0
            time.sleep(interval)
            continue

        pw, context, page = launch_context(cfg)
        try:
            if not ensure_logged_in(page, cfg):
                print(f"[{started}] Error de login. Revisa .env.")
                return 1

            stats = run_watch_cycle(page, cfg)
            print(
                f"[{started}] "
                f"Invitaciones: {stats['invitations_ok']} | "
                f"Mensajes: {stats['messages_ok']} | "
                f"Postulaciones: {stats['jobs_ok']} | "
                f"Hoy: {stats['daily_used']}/{stats['daily_limit']}"
            )
        finally:
            context.close()
            pw.stop()

        if args.once:
            return 0

        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
