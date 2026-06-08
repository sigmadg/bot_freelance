from __future__ import annotations

import re
from typing import Any

# Palabras clave por defecto (ES + EN) — Python, IA, ML, automatización
DEFAULT_NICHE_KEYWORDS: list[str] = [
    "python",
    "machine learning",
    "deep learning",
    "inteligencia artificial",
    "artificial intelligence",
    " data science",
    "ciencia de datos",
    "automatizacion",
    "automatización",
    "automation",
    "n8n",
    "langchain",
    "llm",
    "gpt",
    "chatgpt",
    "openai",
    "claude",
    "chatbot",
    "agente de ia",
    "ai agent",
    "agentes de ia",
    "pytorch",
    "tensorflow",
    "scikit",
    "pandas",
    "nlp",
    "computer vision",
    "huggingface",
    "scraping",
    "web scraping",
    "rpa",
    "playwright",
    "selenium",
    "api",
    "fastapi",
    "flask",
    "django",
    "embeddings",
    "rag",
    "fine-tuning",
    "fine tuning",
    "modelo predictivo",
    "neural",
    "bot ",
    "whatsapp",
    "make.com",
    "zapier",
]

# Regex adicionales para detectar el nicho aunque no aparezca la keyword exacta
NICHE_PATTERNS: list[str] = [
    r"\bpython\b",
    r"\b(machine learning|deep learning|aprendizaje autom[aá]tico)\b",
    r"\b(inteligencia artificial|artificial intelligence|\bia\b|\bml\b)\b",
    r"\b(data science|ciencia de datos)\b",
    r"\b(automatiz|automation|rpa)\b",
    r"\b(n8n|langchain|llm|gpt[- ]?\d|chatgpt|openai|claude|anthropic)\b",
    r"\b(chatbot|agente[s]? de ia|ai agent[s]?)\b",
    r"\b(pytorch|tensorflow|scikit[- ]?learn|sklearn|pandas|numpy)\b",
    r"\b(nlp|procesamiento de lenguaje|computer vision|opencv)\b",
    r"\b(huggingface|transformers|embeddings|vector\s*db|chromadb|pinecone)\b",
    r"\b(scraping|web scraping|playwright|selenium)\b",
    r"\b(fastapi|flask|django|rest\s*api|webhook)\b",
    r"\b(fine[- ]?tuning|modelo predictivo|redes neuronales)\b",
    r"\b(streamlit|gradio|etl|pipeline de datos)\b",
]


def niche_keywords(cfg: dict[str, Any]) -> list[str]:
    custom = cfg.get("search", {}).get("keywords") or []
    return custom if custom else DEFAULT_NICHE_KEYWORDS


def niche_filter_enabled(cfg: dict[str, Any]) -> bool:
    return bool(cfg.get("search", {}).get("require_keywords", True))


def matches_niche(text: str, cfg: dict[str, Any]) -> bool:
    """True si el proyecto encaja con Python / IA / ML / automatización."""
    if not niche_filter_enabled(cfg):
        return True
    if not text or not text.strip():
        return False

    t = text.lower()
    for kw in niche_keywords(cfg):
        if kw.lower().strip() in t:
            return True
    for pattern in NICHE_PATTERNS:
        if re.search(pattern, text, re.I):
            return True
    return False


def matches_niche_job(job_title: str, job_id: str, description: str, cfg: dict[str, Any]) -> bool:
    slug_text = job_id.replace("-", " ")
    combined = f"{job_title} {slug_text} {description}"
    return matches_niche(combined, cfg)
