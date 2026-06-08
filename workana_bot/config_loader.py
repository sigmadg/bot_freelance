from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def load_config(path: Path | None = None) -> dict[str, Any]:
    load_dotenv(ROOT / ".env")
    cfg_path = path or ROOT / "config.yaml"
    with open(cfg_path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for key in ("data_dir", "artifacts_dir", "applied_db", "daily_counter", "messages_db"):
        rel = cfg["paths"][key]
        cfg["paths"][key] = str((ROOT / rel).resolve())
    cfg["paths"]["browser_data_dir"] = os.getenv(
        "BROWSER_DATA_DIR", str(ROOT / "data/browser_profile")
    )
    cfg["env"] = {
        "email": os.getenv("WORKANA_EMAIL", ""),
        "password": os.getenv("WORKANA_PASSWORD", ""),
        "llm_provider": os.getenv("LLM_PROVIDER", ""),
        "ollama_host": os.getenv("OLLAMA_HOST", "http://localhost:11434"),
        "ollama_model": os.getenv("OLLAMA_MODEL", "gemma3:12b"),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    }
    return cfg


def ensure_dirs(cfg: dict[str, Any]) -> None:
    for p in (
        cfg["paths"]["data_dir"],
        cfg["paths"]["artifacts_dir"],
        cfg["paths"]["browser_data_dir"],
    ):
        Path(p).mkdir(parents=True, exist_ok=True)
