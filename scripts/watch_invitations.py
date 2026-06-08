#!/usr/bin/env python3
"""Alias: usa watch_inbox.py (invitaciones + mensajes)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from watch_inbox import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
