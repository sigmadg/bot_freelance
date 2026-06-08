from __future__ import annotations

import logging
from typing import Any

import httpx

log = logging.getLogger(__name__)


def resolve_llm_provider(cfg: dict[str, Any]) -> str | None:
    """Devuelve 'ollama', 'openai' o None si no hay proveedor usable."""
    app = cfg.get("application", {})
    env = cfg.get("env", {})
    explicit = (app.get("llm_provider") or env.get("llm_provider") or "auto").lower()

    if explicit == "ollama":
        return "ollama" if _ollama_available(env) else None
    if explicit == "openai":
        return "openai" if env.get("openai_api_key") else None

    if _ollama_available(env):
        return "ollama"
    if env.get("openai_api_key"):
        return "openai"
    return None


def _ollama_available(env: dict[str, Any]) -> bool:
    host = (env.get("ollama_host") or "http://localhost:11434").rstrip("/")
    try:
        resp = httpx.get(f"{host}/api/tags", timeout=3.0)
        if resp.status_code != 200:
            return False
        models = {m.get("name", "") for m in resp.json().get("models", [])}
        model = env.get("ollama_model") or "gemma3:12b"
        return model in models or any(model.split(":")[0] in m for m in models)
    except Exception:
        return False


def chat_completion(
    cfg: dict[str, Any],
    *,
    system: str,
    user: str,
    temperature: float = 0.75,
    max_tokens: int = 950,
) -> str:
    provider = resolve_llm_provider(cfg)
    if provider == "ollama":
        return _ollama_chat(cfg, system=system, user=user, temperature=temperature, max_tokens=max_tokens)
    if provider == "openai":
        return _openai_chat(cfg, system=system, user=user, temperature=temperature, max_tokens=max_tokens)
    raise RuntimeError("no_llm_provider")


def _ollama_chat(
    cfg: dict[str, Any],
    *,
    system: str,
    user: str,
    temperature: float,
    max_tokens: int,
) -> str:
    env = cfg["env"]
    host = (env.get("ollama_host") or "http://localhost:11434").rstrip("/")
    model = env.get("ollama_model") or "gemma3:12b"

    resp = httpx.post(
        f"{host}/api/chat",
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        },
        timeout=180.0,
    )
    resp.raise_for_status()
    content = (resp.json().get("message") or {}).get("content") or ""
    text = content.strip()
    if not text:
        raise RuntimeError("ollama_empty_response")
    log.info("Propuesta generada con Ollama (%s)", model)
    return text


def _openai_chat(
    cfg: dict[str, Any],
    *,
    system: str,
    user: str,
    temperature: float,
    max_tokens: int,
) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=cfg["env"]["openai_api_key"])
    resp = client.chat.completions.create(
        model=cfg["env"]["openai_model"],
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=max_tokens,
        temperature=temperature,
    )
    text = (resp.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("openai_empty_response")
    log.info("Propuesta generada con OpenAI (%s)", cfg["env"]["openai_model"])
    return text
