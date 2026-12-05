import base64
import json
import httpx
from ..core import repo
from ..core.db import db
from ..core.config import settings
from ..core.gpu import heavy_task
from .scene_detection.detector import extract_thumbnail


def read(project_id,scene_id):
    scene=repo.get_scene(scene_id)
    if not scene or scene['project_id']!=project_id:raise LookupError('Escena no disponible en este proyecto')
    return scene


def save(project_id,scene_id,text,query,revision,reviewed=True):
    read(project_id,scene_id)
    with db() as conn:
        result=conn.execute('UPDATE scenes SET visual_description=?,description_query_en=?,description_reviewed=?,description_revision=description_revision+1 WHERE id=? AND project_id=? AND description_revision=?',
                            (text.strip(),query.strip(),int(reviewed and bool(text.strip())),scene_id,project_id,revision))
        if not result.rowcount:raise ValueError('La descripción cambió mientras trabajabas. Recarga la escena antes de guardar.')
    return read(project_id,scene_id)


def describe(project_id,scene_id,progress=None):
    progress=progress or (lambda *a:None);scene=read(project_id,scene_id)
    if scene.get('description_reviewed'):return {'notes':'Se conserva la descripción que ya revisaste. Puedes editarla manualmente.'}
    media=repo.get_media(scene['media_id']);images=[]
    folder=settings.path('cache','description-frames',scene_id)
    progress('Preparando fotogramas de la escena',.1)
    for i,fraction in enumerate((.15,.5,.85)):
        frame=folder/f'{i}.jpg'
        if not extract_thumbnail(media['path'],scene['start_time']+scene['duration']*fraction,frame):raise ValueError('No se pudieron preparar las imágenes de la escena.')
        images.append(base64.b64encode(frame.read_bytes()).decode())
    schema={'type':'object','properties':{'description':{'type':'string','minLength':10,'maxLength':1000},'visual_query_en':{'type':'string','maxLength':160}},'required':['description','visual_query_en'],'additionalProperties':False}
    progress('Qwen está describiendo acciones y personajes visibles',.3)
    with heavy_task():
        response=httpx.post(settings.ollama_base_url.rstrip('/')+'/api/chat',json={'model':settings.assistant_model,'stream':False,'think':False,'keep_alive':0,'format':schema,
            'messages':[{'role':'system','content':'Describe únicamente lo visible. No identifiques personas ni inventes nombres, motivos, diálogos o desenlaces. Escribe description en español y visual_query_en como una frase visual breve en inglés. Si algo no se distingue, indícalo.'},
                        {'role':'user','content':'Son tres fotogramas de una sola escena. Describe sus personajes, acciones, lugar y objetos observables.','images':images}],
            'options':{'temperature':.1,'num_predict':600,'num_ctx':4096,'num_thread':6,'num_gpu':0}},timeout=settings.assistant_timeout)
    response.raise_for_status();data=json.loads(response.json()['message']['content'])
    if not isinstance(data.get('description'),str) or not 10<=len(data['description'])<=1000 or not isinstance(data.get('visual_query_en'),str) or len(data['visual_query_en'])>160:raise ValueError('Qwen no devolvió una descripción válida. No se cambió la escena.')
    progress('Guardando sugerencia para revisión',.9)
    save(project_id,scene_id,data['description'],data['visual_query_en'],scene.get('description_revision',0),False)
    return {'notes':'Descripción sugerida lista. Revísala y guárdala para usarla en las próximas selecciones.'}
