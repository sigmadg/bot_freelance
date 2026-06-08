from __future__ import annotations

import logging
from typing import Any

from workana_bot.job_analysis import JobContext, analyze_job, personalized_hook
from workana_bot.llm import chat_completion, resolve_llm_provider

log = logging.getLogger(__name__)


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


def generate_message_reply(
    cfg: dict[str, Any],
    project_title: str,
    client_message: str,
    conversation_history: str,
) -> str:
    """Respuesta corta en el chat de mensajes."""
    profile = cfg["profile"]
    prefer_llm = cfg.get("messages", {}).get(
        "prefer_llm", cfg.get("application", {}).get("prefer_llm", True)
    )

    if prefer_llm and resolve_llm_provider(cfg):
        try:
            return _llm_message_reply(
                cfg, profile, project_title, client_message, conversation_history
            )
        except Exception as exc:
            log.warning("LLM mensaje no disponible, usando plantilla: %s", exc)

    name = profile.get("name", "Gaby")
    if _is_feminine(profile):
        return (
            f"Gracias por tu mensaje sobre «{project_title[:60]}». "
            f"Entiendo tu consulta y con gusto aclaro: {client_message[:120]}. "
            f"Quedo atenta para coordinar los siguientes pasos."
        )[:800]
    return (
        f"Gracias por tu mensaje sobre «{project_title[:60]}». "
        f"Con gusto aclaro tu consulta. Quedo atento para los siguientes pasos."
    )[:800]


def _llm_message_reply(
    cfg: dict[str, Any],
    profile: dict[str, Any],
    project_title: str,
    client_message: str,
    conversation_history: str,
) -> str:
    gender_note = (
        "Primera persona en femenino (Quedo atenta)."
        if _is_feminine(profile)
        else "Primera persona en masculino."
    )
    prompt = f"""Escribe UNA respuesta breve para el chat de Workana (máx 600 caracteres, español).
{gender_note}

Proyecto: {project_title}
Último mensaje del cliente: {client_message}
Historial reciente:
{conversation_history[:2000]}

REGLAS:
- Responde directamente lo que el cliente preguntó o comentó.
- Tono profesional, cercano y humano; sin emojis.
- Si habla de precio/presupuesto, sé clara y flexible sin comprometer calidad.
- Si pide disponibilidad o plazos, ofrece concretar en una llamada breve.
- NO repitas la propuesta completa; es un mensaje de chat.
- Firma solo con tu nombre: {profile.get("name", "")}
"""

    system = (
        "Eres una freelancer experta en IA y automatización. "
        "Respondes mensajes de clientes en Workana de forma natural y útil."
    )
    text = chat_completion(cfg, system=system, user=prompt, temperature=0.7, max_tokens=350)
    return text[:800]


def generate_invitation_response(
    cfg: dict[str, Any],
    job_title: str,
    job_description: str,
    has_attachment: bool,
) -> str:
    """Propuesta para invitaciones directas del cliente (tono más cercano)."""
    ctx = analyze_job(job_title, job_description or job_title)
    profile = cfg["profile"]
    prefer_llm = cfg.get("invitations", {}).get(
        "prefer_llm", cfg.get("application", {}).get("prefer_llm", True)
    )

    if prefer_llm and resolve_llm_provider(cfg):
        try:
            return _llm_invitation_response(cfg, ctx, profile, has_attachment)
        except Exception as exc:
            log.warning("LLM invitación no disponible, usando plantilla: %s", exc)

    hook = (
        f"Gracias por invitarme a «{ctx.title}». "
        f"Leí el brief y me interesa participar porque encaja con {ctx.stack_summary}."
    )
    text = _template_proposal(ctx, profile, has_attachment)
    return (hook + "\n\n" + text.split("\n\n", 1)[-1])[:2200]


def generate_proposal(
    cfg: dict[str, Any],
    job_title: str,
    job_description: str,
    has_attachment: bool,
) -> str:
    ctx = analyze_job(job_title, job_description or job_title)
    profile = cfg["profile"]

    prefer_llm = cfg.get("application", {}).get("prefer_llm", True)

    if prefer_llm and resolve_llm_provider(cfg):
        try:
            return _llm_proposal(cfg, ctx, profile, has_attachment)
        except Exception as exc:
            log.warning("LLM no disponible, usando plantilla local: %s", exc)

    text = _template_proposal(ctx, profile, has_attachment)
    return text[:2200]


def _llm_proposal(
    cfg: dict[str, Any],
    ctx: JobContext,
    profile: dict[str, Any],
    has_attachment: bool,
) -> str:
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

    skills = ", ".join(profile.get("skills_highlight") or [])

    prompt = f"""Escribe UNA propuesta única para Workana (máx 2200 caracteres, español).
{gender_note}

REGLAS OBLIGATORIAS:
- Personaliza TODO a este proyecto; NO repitas plantillas genéricas ni frases de bot.
- Abre con un gancho distinto que demuestre que leíste el brief (no "Hola, soy experto en...").
- Usa SOLO estas tecnologías detectadas (no inventes otras): {", ".join(ctx.technologies)}
- Mis habilidades destacadas: {skills}
- Temas del cliente: {", ".join(ctx.themes) or "ver descripción"}
- Necesidad del cliente: {ctx.client_need[:600]}
- Plan sugerido (puedes reformular): {" | ".join(ctx.plan_steps)}
- Título del proyecto: {ctx.title}
- Descripción completa: {ctx.description[:2500]}
- {attach_note}
- Cierre similar a: "{_closing_line(profile)}"
- Firma: {profile.get("name", "")}
- Menciona 2-3 detalles concretos sacados de la descripción del cliente.
- Tono profesional, cercano y directo; sin emojis.
"""

    system = (
        "Eres una freelancer experta en data science e IA. "
        "Cada propuesta debe ser distinta, citar el problema real del cliente "
        "y sonar escrita por una persona, no por IA. "
        "No menciones n8n ni LangChain si el proyecto no los requiere."
        if _is_feminine(profile)
        else "Eres un freelancer experto en data science e IA. "
        "Personaliza cada propuesta y hazla sonar humana, no automatizada."
    )

    text = chat_completion(cfg, system=system, user=prompt, temperature=0.78, max_tokens=950)
    return text[:2200]


def _llm_invitation_response(
    cfg: dict[str, Any],
    ctx: JobContext,
    profile: dict[str, Any],
    has_attachment: bool,
) -> str:
    attach_note = (
        "Menciona el ZIP adjunto como demo específica para ESTE proyecto."
        if has_attachment
        else "Incluye arquitectura en el texto."
    )
    gender_note = (
        "Eres mujer freelancer: primera persona en femenino (Quedo atenta)."
        if _is_feminine(profile)
        else "Primera persona en masculino."
    )
    skills = ", ".join(profile.get("skills_highlight") or [])

    prompt = f"""Escribe UNA respuesta a una INVITACIÓN directa de Workana (máx 2200 caracteres, español).
{gender_note}

CONTEXTO: El cliente te invitó personalmente. No es una postulación fría.
REGLAS:
- Agradece la invitación de forma natural (sin sonar robótica).
- Demuestra que leíste el proyecto citando 2-3 detalles concretos del brief.
- Tono entusiasta pero profesional; el cliente ya mostró interés en ti.
- Usa SOLO estas tecnologías: {", ".join(ctx.technologies)}
- Habilidades: {skills}
- Necesidad: {ctx.client_need[:600]}
- Título: {ctx.title}
- Descripción: {ctx.description[:2500]}
- {attach_note}
- Cierre: "{_closing_line(profile)}"
- Firma: {profile.get("name", "")}
- Sin emojis.
"""

    system = (
        "Eres una freelancer experta en IA y automatización. "
        "Respondes invitaciones de clientes con calidez y personalización real."
        if _is_feminine(profile)
        else "Eres un freelancer experto en IA. Respondes invitaciones con calidez y personalización."
    )

    text = chat_completion(cfg, system=system, user=prompt, temperature=0.8, max_tokens=950)
    return text[:2200]
