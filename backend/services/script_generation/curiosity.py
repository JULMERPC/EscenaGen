"""Check the narrated content, rather than a hook that never reaches the voice."""
import re
import unicodedata
import math
from collections import Counter


def normalized(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', text.casefold()) if not unicodedata.combining(c))


_STOPWORDS = set('puede pueden como donde cuando porque para por que quien cual cuales con sin del los las una uno unos unas este esta estos estas ese esa eso esos esas hay son ser sera seria han del sus mas muy todo toda todos todas algo algun alguna entre sobre hasta desde parece principal pregunta hechos confirmados fuente fuentes oficial obra trama historia aportada aportados explorar hipotesis'.split())


def keywords(text: str) -> set[str]:
    return {w for w in re.findall(r'[a-z0-9]+', normalized(text)) if len(w)>3 and w not in _STOPWORDS}


def primary_question(context: str) -> str:
    match = re.search(r'¿[^?]+\?', context)
    if match:
        return ' '.join(match.group().split())
    match = re.search(r'(?:pregunta(?: principal)?\s*:\s*)?([^\n?]+\?)', context, re.IGNORECASE)
    return ' '.join(match.group(1).split()) if match else ''


def generation_plan(project: dict) -> tuple[str,int,int]:
    question=primary_question(project.get('facts_and_sources',''))
    remaining=max(1,math.ceil(project['duration_target']/6)-1)
    average=(project['duration_target']*3-len(question.split()))/remaining
    low=max(6,math.floor(average)-2)
    return question,low,max(low,math.ceil(average)+2)


def validate_curiosity_narration(draft, project: dict) -> None:
    context = project.get('facts_and_sources', '').strip()
    if not context:
        raise ValueError('Añade la pregunta, los hechos y sus fuentes en Guion y voz.')
    if not draft.segments or '?' not in draft.segments[0].narration:
        raise ValueError('La pregunta debe estar narrada en el primer segmento; escribirla solo en el gancho no la incorpora a la voz.')
    question = primary_question(context)
    terms = keywords(question)
    first = keywords(draft.segments[0].narration)
    if terms and len(terms & first) < min(2, len(terms)):
        raise ValueError('La pregunta narrada no corresponde a la pregunta principal aportada. Conserva su tema en el primer segmento.')
    body = ' '.join(s.narration for s in draft.segments[1:])
    if re.search(r'[\u3400-\u9fff]',body):
        raise ValueError('La explicación debe estar escrita en español, sin fragmentos de otros alfabetos mezclados en las palabras.')
    source_terms = keywords(context)
    if not body.strip() or len(keywords(body) & source_terms) < min(3, len(source_terms)):
        raise ValueError('La explicación debe desarrollar los hechos y responder al tema aportado; no recopiles diálogos ajenos de la transcripción.')
    for name in re.findall(r'\bllamad[oa]\s+([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)',body):
        if normalized(name) not in normalized(context+' '+project.get('work_title','')):
            raise ValueError(f'No inventes nombres de personajes: «{name}» no aparece en los hechos aportados.')
    hypothesis = re.search(r'hipotesis[^:\n]*:\s*\S|que pasaria si', normalized(context))
    errors=[]
    if hypothesis and 'hipotesis' not in normalized(body):
        errors.append('Identifica expresamente como hipótesis la parte especulativa de la explicación.')
    questions=Counter(' '.join(re.sub(r'\b(usted|ustedes|tu)\b','',normalized(q)).split()) for q in re.findall(r'¿([^?]+)\?',body))
    if any(count>2 for count in questions.values()):
        errors.append('No repitas la misma pregunta retórica: desarrolla la explicación en cada segmento.')
    ending=normalized(draft.segments[-1].narration)
    if hypothesis and not any(word in ending for word in ('podria','sugiere','provisional','no sabemos','no confirma','no demuestra','no permite','sin asegurar','sin confirmar','sin conocer','con lo aportado','segun lo aportado','interpretacion','no garantiza','no prueba')):
        errors.append('Termina con una respuesta provisional o un límite de evidencia; no asegures una victoria ni inventes el desenlace.')
    if errors:raise ValueError(' '.join(errors))
