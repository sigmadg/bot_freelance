from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class JobContext:
    """Análisis del proyecto para personalizar propuesta y demo."""
    title: str
    description: str
    technologies: list[str] = field(default_factory=list)
    themes: list[str] = field(default_factory=list)
    client_need: str = ""
    plan_steps: list[str] = field(default_factory=list)
    stack_summary: str = ""
    demo_focus: str = "general_ia"


# (regex en descripción/título, etiqueta, tema interno para demo)
_TECH_PATTERNS: list[tuple[str, str, str]] = [
    (r"\bpython\b", "Python", "python"),
    (r"\b(pandas|numpy|scipy)\b", "Pandas/NumPy", "data_science"),
    (r"\b(scikit[- ]?learn|sklearn)\b", "scikit-learn", "ml"),
    (r"\b(tensorflow|keras)\b", "TensorFlow", "ml"),
    (r"\b(pytorch|torch)\b", "PyTorch", "ml"),
    (r"\b(machine learning|ml|aprendizaje autom[aá]tico)\b", "Machine Learning", "ml"),
    (r"\b(deep learning|redes neuronales)\b", "Deep Learning", "ml"),
    (r"\b(data science|ciencia de datos|an[aá]lisis de datos)\b", "Data Science", "data_science"),
    (r"\b(spss|idb analyzer)\b", "SPSS / análisis estadístico", "statistics"),
    (r"\b(sql|postgresql|mysql|bigquery|snowflake)\b", "SQL / bases de datos", "data_science"),
    (r"\b(power bi|tableau|looker)\b", "BI / visualización", "data_science"),
    (r"\brstudio\b|\br programming\b", "R", "statistics"),
    (r"\bopenai\b|\bgpt[- ]?\d|\bchatgpt\b", "OpenAI / GPT", "llm"),
    (r"\bclaude\b|\banthropic\b", "Claude", "llm"),
    (r"\blangchain\b", "LangChain", "llm"),
    (r"\b(llm|ia generativa|inteligencia artificial|artificial intelligence)\b", "IA / LLM", "llm"),
    (r"\bn8n\b", "n8n", "automation"),
    (r"\b(zapier|make\.com|integromat)\b", "Integración no-code", "automation"),
    (r"\bwhatsapp\b", "WhatsApp", "messaging"),
    (r"\b(telegram|instagram|facebook|meta)\b", "Redes sociales", "messaging"),
    (r"\bchatbot\b|\bbot\b", "Chatbot", "messaging"),
    (r"\b(playwright|selenium|rpa)\b", "RPA / automatización web", "automation"),
    (r"\b(api|rest|webhook|fastapi|flask|django)\b", "APIs / backend", "python"),
    (r"\b(react|node\.?js|javascript|typescript)\b", "Web / JS", "web"),
    (r"\b(opencv|computer vision|visi[oó]n por computador)\b", "Computer Vision", "cv"),
    (r"\b(nlp|procesamiento de lenguaje)\b", "NLP", "nlp"),
    (r"\b(aws|azure|gcp|google cloud)\b", "Cloud", "cloud"),
    (r"\b(docker|kubernetes)\b", "Contenedores", "cloud"),
    (r"\b(streamlit|gradio|dashboard)\b", "Dashboard / UI datos", "data_science"),
    (r"\b(huggingface|transformers)\b", "Hugging Face", "llm"),
    (r"\b(embeddings|vector|pinecone|chromadb)\b", "RAG / vectores", "llm"),
    (r"\b(etl|pipeline de datos)\b", "ETL", "data_science"),
    (r"\b(ocr|pdf|documentos)\b", "Procesamiento documentos", "nlp"),
    (r"\b(video|ffmpeg|edicion)\b", "Video / multimedia", "multimedia"),
    (r"\b(security|seguridad|cctv)\b", "Seguridad / IoT", "security"),
]

_THEME_PATTERNS: list[tuple[str, str]] = [
    (r"\b(predicci[oó]n|forecast|clasificaci[oó]n|regresi[oó]n)\b", "modelado predictivo"),
    (r"\b(chatbot|atenci[oó]n al cliente|respuestas autom[aá]ticas)\b", "atención automatizada"),
    (r"\b(scraping|extracci[oó]n de datos|web scraping)\b", "extracción de datos"),
    (r"\b(reportes?|informes?|dashboard)\b", "reporting y métricas"),
    (r"\b(integraci[oó]n|sincronizaci[oó]n|crm|erp)\b", "integración de sistemas"),
    (r"\b(entrenamiento|fine[- ]?tuning|dataset)\b", "entrenamiento de modelos"),
    (r"\b(consultor[ií]a|mentor[ií]a|clases|capacitaci[oó]n)\b", "consultoría / formación"),
    (r"\b(mvp|prototipo|piloto|proof of concept)\b", "MVP / piloto"),
]


def _normalize_text(title: str, description: str) -> str:
    return f"{title}\n{description}".lower()


def analyze_job(job_title: str, job_description: str) -> JobContext:
    text = _normalize_text(job_title, job_description)
    techs: list[str] = []
    themes: list[str] = []
    demo_focus = "general_ia"
    seen: set[str] = set()

    for pattern, label, focus in _TECH_PATTERNS:
        if re.search(pattern, text, re.I) and label not in seen:
            seen.add(label)
            techs.append(label)
            if demo_focus == "general_ia" or focus in (
                "statistics",
                "messaging",
                "cv",
                "multimedia",
                "security",
            ):
                demo_focus = focus

    for pattern, label in _THEME_PATTERNS:
        if re.search(pattern, text, re.I) and label not in themes:
            themes.append(label)

    if not techs:
        techs = ["Python", "IA aplicada al caso de uso del cliente"]

    # Priorizar demo según señales fuertes
    if re.search(r"\b(spss|estad[ií]stic|idb)\b", text, re.I):
        demo_focus = "statistics"
    elif re.search(r"\bwhatsapp|instagram|chatbot\b", text, re.I):
        demo_focus = "messaging"
    elif re.search(r"\b(tensorflow|pytorch|vision|imagen)\b", text, re.I):
        demo_focus = "cv" if re.search(r"vision|imagen|opencv", text, re.I) else "ml"
    elif re.search(r"\bn8n|automatiz", text, re.I):
        demo_focus = "automation"

    client_need = _extract_client_need(job_title, job_description)
    plan_steps = _build_plan_steps(techs, themes, demo_focus, client_need)
    stack_summary = ", ".join(techs[:6])

    return JobContext(
        title=job_title,
        description=job_description,
        technologies=techs,
        themes=themes,
        client_need=client_need,
        plan_steps=plan_steps,
        stack_summary=stack_summary,
        demo_focus=demo_focus,
    )


def _extract_client_need(title: str, description: str) -> str:
    desc = (description or "").strip()
    if len(desc) < 40:
        return title
    # Primer párrafo sustancial
    chunks = re.split(r"\n{2,}|\.\s+", desc)
    for ch in chunks:
        ch = ch.strip()
        if len(ch) > 60:
            return ch[:350]
    return desc[:350]


def _build_plan_steps(
    techs: list[str],
    themes: list[str],
    demo_focus: str,
    client_need: str,
) -> list[str]:
    steps: list[str] = []
    need_short = client_need[:120] + ("…" if len(client_need) > 120 else "")

    steps.append(
        f"**Alineación** — confirmar contigo el alcance: {need_short}"
    )

    if demo_focus == "statistics":
        steps.append(
            "**Datos** — limpieza, variables y diseño del análisis (SPSS/SQL/Python según tu entorno)."
        )
        steps.append(
            "**Modelado / informes** — estadísticos o predictivos con tablas y conclusiones accionables."
        )
    elif demo_focus == "messaging":
        steps.append(
            "**Canal** — flujo en WhatsApp/redes: recepción, clasificación y respuesta (bot + handoff humano si aplica)."
        )
        steps.append(
            "**IA opcional** — plantillas + LLM solo donde aporta, con validación de salida."
        )
    elif demo_focus == "ml" or demo_focus == "cv":
        steps.append(
            "**Datos y baseline** — dataset, métricas objetivo y primer modelo (Python + stack que pidas)."
        )
        steps.append(
            "**Iteración** — ajuste, evaluación y entrega reproducible (notebook o script + README)."
        )
    elif demo_focus == "data_science":
        steps.append(
            "**Pipeline de datos** — ingesta, transformación y calidad (Python/SQL/BI según el proyecto)."
        )
        steps.append(
            "**Entrega analítica** — dashboards, reportes o modelos según lo que describes en la vacante."
        )
    elif demo_focus == "automation":
        steps.append(
            "**Automatización** — flujo piloto (n8n y/o Python) conectando las fuentes que mencionas."
        )
        steps.append(
            "**Robustez** — logs, reintentos y prueba en un caso real antes de escalar."
        )
    else:
        steps.append(
            f"**Solución a medida** — implementación con {', '.join(techs[:3])} según tu descripción."
        )
        steps.append(
            "**Piloto verificable** — entrega pequeña pero funcional antes de ampliar scope."
        )

    if themes:
        steps.append(f"**Enfoque del proyecto** — {themes[0]}" + (
            f" y {themes[1]}" if len(themes) > 1 else ""
        ) + ".")

    steps.append(
        "**Cierre** — documentación breve, handoff y soporte para dudas post-entrega."
    )
    return steps[:5]


def personalized_hook(ctx: JobContext) -> str:
    title = ctx.title[:80]
    tech = ctx.technologies[0] if ctx.technologies else "tu stack"
    hooks_by_focus = {
        "statistics": (
            f"Para «{title}», propongo un análisis claro con {tech} "
            "y entregables que puedas usar en decisiones, no solo tablas sueltas."
        ),
        "messaging": (
            f"Vi tu necesidad en «{title}»: puedo dejar un flujo de respuestas "
            f"en canal ({tech}) medible en la primera semana."
        ),
        "ml": (
            f"«{title}» encaja con un MVP de modelo en {ctx.stack_summary} "
            "y métricas definidas desde el día uno."
        ),
        "cv": (
            f"En «{title}» priorizo un pipeline de visión con {ctx.stack_summary} "
            "y pruebas en datos reales tuyos."
        ),
        "data_science": (
            f"Leí «{title}»: mi enfoque es pipeline de datos + entrega "
            f"({ctx.stack_summary}) alineada a lo que pides."
        ),
        "automation": (
            f"Para «{title}», automatización con {ctx.stack_summary} "
            "y un piloto que puedas validar antes de escalar."
        ),
        "llm": (
            f"«{title}»: IA aplicada con {ctx.stack_summary}, "
            "con límites claros para que la salida sea confiable."
        ),
    }
    base = hooks_by_focus.get(ctx.demo_focus) or hooks_by_focus["llm"]
    idx = sum(ord(c) for c in ctx.title) % 3
    variants = [base, base, base.replace("propongo", "mi plan es").replace("puedo dejar", "armo")]
    return variants[idx]
