from __future__ import annotations

from typing import Any

from workana_bot.job_analysis import JobContext, analyze_job, personalized_hook


def _is_feminine(profile: dict[str, Any]) -> bool:
    return (profile.get("gender") or "feminine").lower() in (
        "f",
        "femenino",
        "feminine",
        "female",
        "mujer",
    )


def _closing_line(profile: dict[str, Any]) -> str:
    if _is_feminine(profile):
        return "Quedo atenta para una llamada breve y afinar alcance."
    return "Quedo atento para una llamada breve y afinar alcance."


def _template_proposal(
    ctx: JobContext,
    profile: dict[str, Any],
    has_attachment: bool,
) -> str:
    hook = personalized_hook(ctx)
    attach_line = (
        f"Incluyo un ZIP adaptado a este proyecto ({ctx.demo_focus}): "
        "`main.py` + `ARCHITECTURE.md` con el enfoque y stack que mencionas."
        if has_attachment
        else "Detallo la arquitectura específica al final de esta propuesta."
    )

    plan = "\n".join(f"{i}. {step}" for i, step in enumerate(ctx.plan_steps, 1))

    understanding = (
        f"Leí su proyecto «{ctx.title}» y entiendo que buscan: "
        f"{ctx.client_need[:280]}{'…' if len(ctx.client_need) > 280 else ''}"
    )

    tech_line = ", ".join(ctx.technologies[:8])

    return f"""Hola,

{hook}

{understanding}

**Tecnologías que aplicaría en su caso**
{tech_line}

**Plan de trabajo (ajustado a su descripción)**
{plan}

**Por qué yo**
- Trabajo con el stack que el proyecto requiere, no un plantilla genérica.
- Tarifa alineada al presupuesto publicado.
- Entregas por hitos con algo verificable en la primera semana.

{attach_line}

**Resumen técnico**
→ Stack: {ctx.stack_summary}
→ Enfoque: {", ".join(ctx.themes[:3]) if ctx.themes else "solución a medida según su brief"}

{_closing_line(profile)}

Saludos,
{profile.get("name", "Freelancer")}
"""


def generate_proposal(
    cfg: dict[str, Any],
    job_title: str,
    job_description: str,
    has_attachment: bool,
) -> str:
    ctx = analyze_job(job_title, job_description or job_title)
    profile = cfg["profile"]

    api_key = cfg["env"].get("openai_api_key") or ""
    prefer_llm = cfg.get("application", {}).get("prefer_llm", True)

    if api_key and prefer_llm:
        try:
            return _llm_proposal(cfg, ctx, profile, has_attachment)
        except Exception:
            pass

    text = _template_proposal(ctx, profile, has_attachment)
    return text[:2200]


def _llm_proposal(
    cfg: dict[str, Any],
    ctx: JobContext,
    profile: dict[str, Any],
    has_attachment: bool,
) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=cfg["env"]["openai_api_key"])
    attach_note = (
        "Menciona el ZIP adjunto como demo específica para ESTE proyecto."
        if has_attachment
        else "Incluye arquitectura en el texto."
    )

    gender_note = (
        "Eres mujer freelancer: primera persona en femenino (Quedo atenta). "
        "No uses atento/a ni texto genérico de automatización si el proyecto no lo pide."
        if _is_feminine(profile)
        else "Primera persona en masculino."
    )

    prompt = f"""Escribe UNA propuesta única para Workana (máx 2200 caracteres, español).
{gender_note}

REGLAS OBLIGATORIAS:
- Personaliza TODO a este proyecto; NO repitas plantillas genéricas.
- Usa SOLO estas tecnologías detectadas (no inventes otras): {", ".join(ctx.technologies)}
- Temas del cliente: {", ".join(ctx.themes) or "ver descripción"}
- Necesidad del cliente: {ctx.client_need[:600]}
- Plan sugerido (puedes reformular): {" | ".join(ctx.plan_steps)}
- Título del proyecto: {ctx.title}
- Descripción completa: {ctx.description[:2500]}
- {attach_note}
- Cierre similar a: "{_closing_line(profile)}"
- Firma: {profile.get("name", "")}
- Menciona 1-2 detalles concretos sacados de la descripción del cliente.
"""

    system = (
        "Eres una freelancer experta en data science e IA. "
        "Cada propuesta debe ser distinta y citar el problema real del cliente. "
        "No menciones n8n ni LangChain si el proyecto no los requiere."
        if _is_feminine(profile)
        else "Eres un freelancer experto en data science e IA. Personaliza cada propuesta."
    )

    resp = client.chat.completions.create(
        model=cfg["env"]["openai_model"],
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        max_tokens=950,
        temperature=0.75,
    )
    text = (resp.choices[0].message.content or "").strip()
    if text:
        return text[:2200]
    return _template_proposal(ctx, profile, has_attachment)[:2200]
