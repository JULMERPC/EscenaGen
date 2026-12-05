import json
import logging
import math
import re
from collections import Counter
from typing import Any

from ...core import repo
from ...core.config import settings
from ...models.intelligence import ScriptDraft, ScriptSegment
from . import ollama_client
from .curiosity import validate_curiosity_narration, generation_plan

logger = logging.getLogger("ai-recap.script")

STYLE_HINTS = {
    "cinematic": "cinematográfico, visual, con frases cortas y ritmo creciente",
    "horror": "terror, suspenso, tensión creciente, silencios incómodos",
    "action": "acción, energía, frases rápidas y contundentes",
    "mystery": "misterio, preguntas sin respuesta, atmósfera enigmática",
    "drama": "drama emocional, conflicto humano, intimidad",
    "romance": "romance, deseo, distancia emocional, miradas",
    "recommendation": "recomendación entusiasta sin exagerar ni inventar",
}

SYSTEM_PROMPT = (
    "Eres un guionista experto en tráilers y videos cortos verticales en español. "
    "Escribes narraciones cinematográficas de 30 a 90 segundos. "
    "REGLA ABSOLUTA: no inventes hechos, personajes, escenas ni giros que no estén "
    "respaldados por el material proporcionado. Si falta información, sé ambiguo en vez de inventar. "
    "No reveles el final ni giros del tercer acto salvo que el nivel de spoiler lo permita."
    " Escribe español natural y coherente. La sinopsis del usuario es la fuente principal. "
    "La transcripción automática puede contener errores: nunca copies frases incoherentes, "
    "insultos ni repeticiones. No menciones plataformas de streaming no indicadas por el usuario."
)


def _scene_catalog(project_id: str, limit: int = 60, *, include_dialogue: bool = True) -> str:
    scenes = repo.list_scenes(project_id)
    if not scenes:
        return "(no hay escenas indexadas)"
    reliable_media = {
        media["id"] for media in repo.list_media(project_id)
        if (transcript := repo.get_transcript(media["id"]))
        and (transcript.get("language_probability") or 0) >= 0.6
    } if include_dialogue else set()
    lines = []
    for scene in scenes[:limit]:
        text = (scene.get("transcript") or "").replace("\n", " ").strip()[:100] if scene["media_id"] in reliable_media else ""
        lines.append(
            f"- id={scene['idx']} t={scene['start_time']:.1f}-{scene['end_time']:.1f}s"
            f" dur={scene['duration']:.1f}s texto=\"{text}\""
        )
    return "\n".join(lines)


def _transcript_excerpt(project_id: str, limit_chars: int = 3500) -> str:
    chunks: list[str] = []
    total = 0
    for media in repo.list_media(project_id):
        transcript = repo.get_transcript(media["id"])
        if not transcript or (transcript.get("language_probability") or 0) < 0.6:
            continue
        for segment in transcript.get("segments", []):
            line = f"[{segment['start']:.1f}-{segment['end']:.1f}] {segment['text']}"
            if total + len(line) > limit_chars:
                return "\n".join(chunks)
            chunks.append(line)
            total += len(line)
    return "\n".join(chunks) or "(sin transcripción disponible)"


def build_prompt(project: dict[str, Any]) -> str:
    if project.get('video_mode','narrated')!='narrated':
        from .objective_prompts import objective_prompt
        if project.get('video_mode')=='curiosities':
            return objective_prompt(project,_scene_catalog(project['id'],limit=12,include_dialogue=False),
                                    '(no se utiliza como fuente narrativa; desarrolla la pregunta y los hechos del usuario)')
        return objective_prompt(project,_scene_catalog(project['id']),_transcript_excerpt(project['id']))
    style = STYLE_HINTS.get(project["style"], project["style"])
    duration = project["duration_target"]
    spoiler = project["spoiler_level"]
    synopsis_provided = bool((project.get("synopsis") or "").strip())
    transcript_context = "Se usa la sinopsis proporcionada como fuente narrativa principal." if synopsis_provided else _transcript_excerpt(project["id"])
    spoiler_rule = {
        "none": "No reveles NADA del tercer acto ni el final.",
        "light": "Puedes insinuar un giro, pero no explicarlo ni revelar el final.",
        "medium": "Puedes mencionar un giro del segundo acto, nunca el final.",
    }.get(spoiler, "No reveles el final.")

    return f"""Escribe un guion promocional en español para un video vertical de {duration} segundos.

OBRA: {project['work_title']}
ESTILO: {style}
SPOILERS: {spoiler_rule}

SINOPSIS DEL USUARIO:
{project['synopsis'] or '(sin sinopsis)'}

TRANSCRIPCIÓN AUTOMÁTICA (referencia falible, no copiar literalmente; ignorar frases ininteligibles):
{transcript_context}

ESCENAS INDEXADAS (id, tiempos, duración, diálogo):
{_scene_catalog(project['id'], include_dialogue=not synopsis_provided)}

REQUISITOS:
- Gancho en los primeros 3 segundos que despierte curiosidad.
- Frases cortas, narración natural, suspenso creciente.
- Cada segmento debe durar entre 3 y 8 segundos.
- La suma de target_duration debe aproximarse a {duration} segundos.
- Crea exactamente {math.ceil(duration / 6)} segmentos, numerados desde 1.
- Cada target_duration debe ser {duration / math.ceil(duration / 6):g} segundos.
- Usa aproximadamente {round(duration * 3)} palabras en total en narration.
- Cada narration debe tener entre 16 y 20 palabras y formar una frase natural completa.
- No repitas el gancho: avanza desde el contexto hacia la amenaza y termina invitando a ver la obra por su título.
- Incluye el gancho y el cierre dentro de los segmentos narrados, no solo en hook y cta.
- visual_query_en: descripción visual en inglés, concreta, para buscar escenas con CLIP
  (ej: "a lone survivor walking through a destroyed city at night").
- visual_query_en debe ser SOLO una frase de entre 5 y 10 palabras, sin explicaciones ni repeticiones.
- No inventes personajes, escenas ni hechos. Si no hay respaldo, no lo afirmes.
- Cierre que motive a ver la obra, sin revelar el final.

Devuelve SOLO este JSON válido:
{{
  "title": "string",
  "hook": "string",
  "segments": [
    {{
      "id": 1,
      "narration": "string",
      "visual_query_en": "string",
      "target_duration": {duration / math.ceil(duration / 6):g}
    }}
  ]
}}"""


def _extract_json(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Ollama did not return a JSON object")
    return json.loads(text[start : end + 1])


def validate_generated_script(draft: ScriptDraft, project: dict[str, Any]) -> None:
    duration = project["duration_target"]
    if len(draft.segments) != math.ceil(duration / 6):
        raise ValueError(f"El guion debe tener {math.ceil(duration / 6)} segmentos completos")
    if len({s.id for s in draft.segments}) != len(draft.segments):
        raise ValueError("Los identificadores de segmento deben ser únicos")
    total = sum(s.target_duration for s in draft.segments)
    if not duration * 0.8 <= total <= duration * 1.2:
        raise ValueError(f"La duración planificada debe aproximarse a {duration} segundos")
    if project.get('video_mode')=='original':
        if any(not s.narration.strip() or len(s.narration)>500 for s in draft.segments):
            raise ValueError('Cada segmento necesita una nota de montaje de hasta 500 caracteres')
        return
    if project.get('video_mode')=='curiosities':
        validate_curiosity_narration(draft,project)
    words = sum(len(s.narration.split()) for s in draft.segments)
    if not duration * 2.4 <= words <= duration * 3.8:
        raise ValueError(f"Se recibieron {words} palabras; escribe aproximadamente {duration * 3} palabras en narration")
    if len({s.narration.strip().casefold() for s in draft.segments}) != len(draft.segments):
        raise ValueError("No repitas el mismo texto en varios segmentos")
    repeated_phrases = Counter(
        phrase.strip().casefold() for segment in draft.segments
        for phrase in re.split(r"[.!?¡¿]+", segment.narration)
        if len(phrase.split()) >= 3
    )
    if any(count > 2 for count in repeated_phrases.values()):
        raise ValueError("El guion contiene repeticiones de la misma frase; cada segmento debe avanzar la narración")
    text = " ".join([draft.title, draft.hook, draft.cta, *draft.hashtags, *(s.narration for s in draft.segments)]).casefold()
    synopsis = ((project.get("synopsis") or "")+' '+(project.get('facts_and_sources') or '')).casefold()
    for platform in ("netflix", "prime video", "disney", "crunchyroll", "hbo"):
        if platform in text and platform not in synopsis:
            raise ValueError("No inventes una plataforma de distribución")
    for segment in draft.segments:
        phrases = [p.strip().casefold() for p in re.split(r"[.!?¡¿]+", segment.narration) if p.strip()]
        if len(phrases) >= 3 and len(set(phrases)) < len(phrases) / 2:
            raise ValueError("La narración contiene repeticiones incoherentes")


def ensure_branded_closing(draft: ScriptDraft, project: dict[str, Any]) -> None:
    title = project["work_title"]
    if title.casefold() in draft.segments[-1].narration.casefold():
        draft.cta = draft.segments[-1].narration
        return
    closing = f"Descubre {title}. ¿Te atreves a entrar?"
    draft.segments.append(ScriptSegment(
        id=max(segment.id for segment in draft.segments) + 1,
        narration=closing,
        visual_query_en=draft.segments[-1].visual_query_en,
        target_duration=max(2.0, len(closing.split()) / 3),
        source_refs=[title],
    ))
    draft.cta = closing


def generate_script(
    project_id: str,
    *,
    model: str | None = None,
    temperature: float = 0.35,
    progress=None,
) -> dict[str, Any]:
    project = repo.get_project(project_id)
    if project is None:
        raise ValueError("Project not found")
    mode=project.get('video_mode','narrated')
    model=model or (settings.curiosity_model if mode=='curiosities' else settings.ollama_model)
    if mode=='curiosities' and not project.get('facts_and_sources','').strip():
        raise ValueError('Añade hechos, fuentes y la pregunta en Guion y voz antes de generar curiosidades.')
    if mode=='original' and not repo.list_scenes(project_id):
        raise ValueError('Detecta las escenas en Materiales antes de generar el guion de audio original.')
    if mode=='narrated' and not (project.get("synopsis") or "").strip() and _transcript_excerpt(project_id) == "(sin transcripción disponible)":
        raise ValueError("Añade una sinopsis: no se detectaron diálogos con un idioma suficientemente claro para escribir sin inventar.")

    if not ollama_client.is_available():
        raise RuntimeError(
            f"Ollama is not running at {settings.ollama_base_url}. Start it and pull the model."
        )

    prompt = build_prompt(project)
    schema = ScriptDraft.model_json_schema()
    schema["properties"] = {key: value for key, value in schema["properties"].items() if key in {"title", "hook", "segments"}}
    schema["properties"]["title"] = {"type": "string", "const": project["work_title"]}
    schema["additionalProperties"] = False
    count = math.ceil(project["duration_target"] / 6)
    question,low,high=generation_plan(project) if mode=='curiosities' else ('',0,0)
    generated_count=count-1 if question else count
    schema["properties"]["segments"].update(minItems=generated_count, maxItems=generated_count)
    segment_properties = schema["$defs"]["ScriptSegment"]["properties"]
    segment_properties = {key: value for key, value in segment_properties.items() if key in {"id", "narration", "visual_query_en", "target_duration"}}
    schema["$defs"]["ScriptSegment"]["properties"] = segment_properties
    schema["$defs"]["ScriptSegment"]["additionalProperties"] = False
    segment_properties["target_duration"] = {"type": "number", "const": project["duration_target"] / count}
    if mode in ('original','curiosities'):
        segment_properties['narration']={'type':'string','minLength':5,'maxLength':600 if mode=='curiosities' else 500}
        if question:
            segment_properties['id']={'type':'integer','enum':list(range(2,count+1))}
            word=r"[A-Za-zÀ-ÖØ-öø-ÿ0-9¿?¡!.,:;()«»'’–—%/\-]+"
            segment_properties['narration']={'type':'string','pattern':rf'^{word}( {word}){{{low-1},{high-1}}}$'}
            schema['properties']['hook']={'type':'string','const':question}
    else:
        segment_properties['narration']={"type": "string", "pattern": r'^[^ "\n\r\t\\]+( [^ "\n\r\t\\]+){15,19}$'}
    segment_properties["visual_query_en"].update(minLength=8, maxLength=120)
    schema["$defs"]["ScriptSegment"]["required"] = ["id", "narration", "visual_query_en", "target_duration"]
    feedback = ""
    for attempt in range(3):
        if progress:
            progress(f"Escribiendo {'la explicación de curiosidades' if mode=='curiosities' else 'el guion'} · intento {attempt+1} de 3",.1+attempt*.25)
        raw = ollama_client.generate_json(
            prompt + feedback, model=model, system=SYSTEM_PROMPT if mode=='narrated' else 'Eres un guionista y editor audiovisual. Sigue el objetivo indicado, escribe español claro y usa exclusivamente las fuentes aportadas. Devuelve el contrato JSON solicitado.',
            temperature=temperature if attempt == 0 else 0.2, schema=schema,
        )
        try:
            draft = ScriptDraft.model_validate(_extract_json(raw))
            if question:
                draft.segments.insert(0,ScriptSegment(id=1,narration=question,
                    visual_query_en=draft.segments[0].visual_query_en if draft.segments else '',
                    target_duration=project['duration_target']/count))
                draft.hook=question
            validate_generated_script(draft, project)
            break
        except ValueError as exc:
            review_dir = settings.path("projects", project_id, "script-drafts")
            (review_dir / f"rejected-{attempt + 1}.txt").write_text(raw, encoding="utf-8")
            if attempt == 2:
                raise ValueError(f"No se pudo obtener un guion válido: {exc}") from exc
            logger.warning("Rejected script attempt %d: %s", attempt + 1, exc)
            feedback += f"\nCORRECCIÓN OBLIGATORIA: {exc}. Reescribe el guion completo en español claro."

    if mode=='narrated':
        ensure_branded_closing(draft, project)
    total = sum(segment.target_duration for segment in draft.segments)
    payload = draft.model_dump()
    payload["meta"] = {
        "requested_duration": project["duration_target"],
        "planned_duration": round(total, 1),
        "style": project["style"],
        "spoiler_level": project["spoiler_level"],
        "model": model or settings.ollama_model,
        'video_mode':mode,
    }
    saved = repo.save_script(project_id, model or settings.ollama_model, payload)
    repo.set_project_status(project_id, "script_ready")
    if progress:progress('Guion comprobado y guardado',1)
    return saved


def run_generate_script(
    project_id: str,
    *,
    model: str | None = None,
    temperature: float = 0.35,
    progress=None,
) -> dict[str, Any]:
    try:
        return generate_script(project_id, model=model, temperature=temperature,progress=progress)
    except Exception:
        repo.set_project_status(project_id, "error")
        raise
