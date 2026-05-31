from __future__ import annotations

import re
import zipfile
from pathlib import Path

from workana_bot.job_analysis import JobContext, analyze_job


def _slug(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", text.lower()).strip("_")
    return (s[:max_len] or "demo_proyecto").rstrip("_")


def _demo_main_py(ctx: JobContext) -> str:
    need = (ctx.client_need or ctx.title)[:400].replace('"', "'")
    techs = ", ".join(ctx.technologies[:6])
    focus = ctx.demo_focus

    if focus == "statistics":
        return f'''"""
Demo — análisis estadístico / datos
Proyecto: {ctx.title[:80]}
Stack: {techs}
"""
import json

def analysis_plan(dataset_notes: str) -> dict:
    """Plan de análisis alineado al brief del cliente."""
    return {{
        "objetivo": dataset_notes[:200],
        "pasos": [
            "Definir variables y calidad de datos",
            "Estadístico descriptivo + supuestos",
            "Modelo o tablas según hipótesis del cliente",
            "Informe con conclusiones accionables",
        ],
        "herramientas": {ctx.technologies[:4]!r},
    }}

if __name__ == "__main__":
    print(json.dumps(analysis_plan("""{need}"""), indent=2, ensure_ascii=False))
'''

    if focus == "messaging":
        return f'''"""
Demo — bot / canal mensajería
Proyecto: {ctx.title[:80]}
"""
import json

def conversation_flow(incoming: str) -> dict:
    """Flujo ejemplo: clasificar intención y responder."""
    intent = "consulta" if "?" in incoming else "seguimiento"
    return {{
        "canal": "whatsapp/social",
        "intent": intent,
        "accion": "respuesta_plantilla_o_llm_validado",
        "stack": {ctx.technologies[:5]!r},
        "brief": """{need}"""[:150],
    }}

if __name__ == "__main__":
    print(json.dumps(conversation_flow("Hola, necesito información"), indent=2, ensure_ascii=False))
'''

    if focus in ("ml", "cv"):
        return f'''"""
Demo — pipeline ML / visión
Proyecto: {ctx.title[:80]}
"""
import json

def ml_pipeline() -> dict:
    return {{
        "etapas": ["datos", "features", "train/val split", "métricas", "export modelo"],
        "stack": {ctx.technologies[:6]!r},
        "objetivo_proyecto": """{need}"""[:200],
    }}

if __name__ == "__main__":
    print(json.dumps(ml_pipeline(), indent=2, ensure_ascii=False))
'''

    if focus == "data_science":
        return f'''"""
Demo — pipeline de datos
Proyecto: {ctx.title[:80]}
"""
import json

def data_pipeline() -> dict:
    return {{
        "ingesta": "fuentes del cliente",
        "transform": "limpieza + reglas de negocio",
        "salida": "reporte, dashboard o dataset modelado",
        "stack": {ctx.technologies[:6]!r},
        "contexto": """{need}"""[:200],
    }}

if __name__ == "__main__":
    print(json.dumps(data_pipeline(), indent=2, ensure_ascii=False))
'''

    if focus == "automation":
        return f'''"""
Demo — automatización a medida
Proyecto: {ctx.title[:80]}
"""
import json

def automation_blueprint() -> dict:
    return {{
        "trigger": "webhook o cron según proyecto",
        "pasos": {ctx.plan_steps[:4]!r},
        "stack": {ctx.technologies[:6]!r},
        "need": """{need}"""[:200],
    }}

if __name__ == "__main__":
    print(json.dumps(automation_blueprint(), indent=2, ensure_ascii=False))
'''

    # llm / general
    return f'''"""
Demo — solución IA aplicada al brief
Proyecto: {ctx.title[:80]}
"""
import json

def solution_sketch() -> dict:
    return {{
        "problema": """{need}"""[:250],
        "componentes": {ctx.technologies[:6]!r},
        "entregable_piloto": "script o flujo verificable en 1 semana",
    }}

if __name__ == "__main__":
    print(json.dumps(solution_sketch(), indent=2, ensure_ascii=False))
'''


def _architecture_md(ctx: JobContext) -> str:
    tech_rows = "\n".join(
        f"| {t} | Uso en este proyecto | Según brief del cliente |"
        for t in ctx.technologies[:6]
    )
    plan = "\n".join(f"- {s}" for s in ctx.plan_steps)

    return f"""# Arquitectura — {ctx.title}

## Necesidad detectada
{ctx.client_need[:500]}

## Stack (extraído de la vacante, no genérico)
| Tecnología | Rol |
|------------|-----|
{tech_rows}

## Plan
{plan}

## Demo incluida
- `main.py` — esqueleto ejecutable para **{ctx.demo_focus}**
- Ajustado a: {", ".join(ctx.themes[:4]) or "alcance del proyecto"}

## Fases sugeridas
1. Alineación y acceso a datos/canales
2. Piloto acotado al entregable que describe el cliente
3. Ajustes + documentación
"""


def build_mini_project(
    job_title: str,
    job_description: str,
    out_dir: Path,
) -> Path:
    ctx = analyze_job(job_title, job_description or job_title)
    slug = _slug(job_title)
    project_dir = out_dir / slug
    project_dir.mkdir(parents=True, exist_ok=True)

    (project_dir / "main.py").write_text(_demo_main_py(ctx), encoding="utf-8")
    (project_dir / "ARCHITECTURE.md").write_text(_architecture_md(ctx), encoding="utf-8")
    (project_dir / "README.md").write_text(
        f"# Demo — {ctx.title[:60]}\n\n"
        f"Enfoque: {ctx.demo_focus}\n"
        f"Stack: {ctx.stack_summary}\n\n"
        "Ejecutar: `python main.py`\n",
        encoding="utf-8",
    )

    zip_path = out_dir / f"{slug}_demo.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in project_dir.rglob("*"):
            if f.is_file():
                zf.write(f, f.relative_to(project_dir))
    return zip_path
