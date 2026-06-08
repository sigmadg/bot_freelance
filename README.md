# Workana — postulación automática (30/día por defecto)

Automatiza postulaciones en [Workana](https://www.workana.com) para proyectos de **Python, LLM, n8n, LangChain, ML y automatización**, con:

- Presupuesto al **mínimo permitido** por el formulario
- **Mini-proyecto ZIP** adjunto (`main.py` + `ARCHITECTURE.md`) o arquitectura en el texto
- **Hook distinto** por propuesta
- Máximo **30 envíos por día** (configurable), pausas aleatorias y perfil de navegador persistente

## Requisitos

- Python 3.11+
- Cuenta Workana activa

## Instalación

```bash
cd "/Users/sigmadg/Documents/Aplicacion automatica"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PLAYWRIGHT_BROWSERS_PATH=./data/playwright-browsers playwright install chromium
cp .env.example .env
# Edita .env con WORKANA_EMAIL y WORKANA_PASSWORD
```

Por defecto usa **Ollama** local (`gemma3:12b`) para personalizar cada propuesta. Asegúrate de tener Ollama corriendo (`ollama serve`). Alternativa: `OPENAI_API_KEY` en `.env` con `LLM_PROVIDER=openai`.

## Bot unificado (recomendado)

Un solo script hace **todo** en ciclos automáticos:

| Acción | Detalle |
|--------|---------|
| **Invitaciones** | Responde con propuesta Ollama + ZIP |
| **Mensajes** | Responde chats del cliente con Ollama |
| **Ofertas** | Acepta propuestas del cliente si aparece el botón |
| **Postulaciones** | Hasta **10/día**, solo nicho Python/IA/ML, en cuanto se publican |

```bash
cd "/home/sigmadg/Bot Freelance"
source .venv/bin/activate

# Dejar corriendo (recomendado)
python scripts/bot.py --force-hours

# Un solo ciclo de prueba
python scripts/bot.py --once --force-hours -v
```

Intervalo entre ciclos: `watch_all.poll_interval_seconds` en `config.yaml` (por defecto **120 s**).

Los scripts `watch_inbox.py`, `watch_jobs.py` y `watch_all.py` son alias del mismo bot.

## Uso manual (opcional)

```bash
# Probar sin enviar (solo lista proyectos)
python -m workana_bot.run --dry-run

# Probar postulación a 1 solo proyecto (recomendado la primera vez)
python scripts/apply_one.py

# Ejecutar postulaciones (hasta cupo diario)
python -m workana_bot.run --force-hours -v

# Forzar fuera del horario 9–21h
python -m workana_bot.run --force-hours

# Solo 3 en esta sesión
python -m workana_bot.run --limit 3
```

La primera vez se abre Chromium con sesión persistente en `data/browser_profile`. Si el login automático falla, inicia sesión manual en esa ventana y vuelve a ejecutar.

## Programar varias veces al día (macOS)

Con 30 propuestas y pausas de 45–180 s, conviene repartir en 2–4 ejecuciones (el contador diario evita pasarte del límite).

```bash
crontab -e
```

Ejemplo (10:30 y 16:00, lunes–viernes):

```cron
30 10 * * 1-5 cd "/Users/sigmadg/Documents/Aplicacion automatica" && .venv/bin/python -m workana_bot.run >> data/cron.log 2>&1
0 16 * * 1-5 cd "/Users/sigmadg/Documents/Aplicacion automatica" && .venv/bin/python -m workana_bot.run >> data/cron.log 2>&1
```

## Configuración

Edita `config.yaml`:

- `search.job_list_urls` — categoría o búsquedas (ej. Data Science + IA en Workana)
- `search.require_keywords` — `false` postula a todos los del listado; `true` filtra por `keywords`
- `application.daily_limit` — por defecto 10
- `stealth.min_delay_seconds` / `max_delay_seconds` — pausa entre postulaciones

## Datos locales

| Archivo | Uso |
|---------|-----|
| `data/applied.json` | IDs ya postulados (no repite) |
| `data/daily_counter.json` | Contador por día |
| `data/artifacts/` | ZIPs generados por proyecto |

## Riesgos

El uso automatizado puede ir contra los términos de Workana y provocar restricciones de cuenta. Usas este software bajo tu responsabilidad.

## Si busca pero no postula

El formulario real al postular está en:

`https://www.workana.com/messages/bid/{slug-del-proyecto}`

Campos clave que usa el bot:

- `bid[amount]` — presupuesto (mínimo detectado en la página, ej. MX$ 1,050)
- `bid[deliveryTime]` — plazo en días
- `textarea` — texto de la propuesta + hook
- `message.attachments` — ZIP del mini-proyecto
- Botón **`Enviar presupuesto`** (no “Enviar propuesta”)

Si falla, revisa capturas en `data/debug/` y ejecuta:

```bash
python scripts/apply_one.py
```

## Ajustar selectores

Workana cambia el HTML con frecuencia. Si falla `formulario_no_encontrado`, abre DevTools en la página “Enviar propuesta” y actualiza selectores en `workana_bot/apply.py`.
