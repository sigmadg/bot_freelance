#!/usr/bin/env python3
"""Prueba postulación a 1 proyecto (--force-hours -v)."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from workana_bot.apply import apply_to_job
from workana_bot.browser import ensure_logged_in, launch_context
from workana_bot.config_loader import ensure_dirs, load_config
from workana_bot.discover import discover_jobs

logging.basicConfig(level=logging.DEBUG, format="%(levelname)s %(message)s")


def main():
    cfg = load_config()
    ensure_dirs(cfg)
    pw, ctx, page = launch_context(cfg)
    try:
        if not ensure_logged_in(page, cfg):
            print("Login falló")
            return 1
        jobs = discover_jobs(cfg, page, limit=1)
        if not jobs:
            print("Sin proyectos")
            return 1
        j = jobs[0]
        print(f"Proyecto: {j.title}\nURL: {j.url}\nForm: {j.proposal_url}")
        res = apply_to_job(page, cfg, j)
        print("Resultado:", res)
        return 0 if res["success"] else 1
    finally:
        ctx.close()
        pw.stop()


if __name__ == "__main__":
    sys.exit(main())
