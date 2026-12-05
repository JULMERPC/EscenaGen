import inspect
import json
import logging
import threading
import traceback
import uuid
import importlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from .config import settings
from .db import db

logger = logging.getLogger("ai-recap.jobs")
_context=threading.local()
PERSISTENT_TASKS={
    ('backend.services.pipeline','generate_video'),
    ('backend.services.script_generation.script_service','run_generate_script'),
    ('backend.services.transcription.whisper_service','run_transcription'),
    ('backend.services.scene_detection.detector','process_media_scenes'),
    ('backend.services.visual_analysis.clip_encoder','embed_project_scenes'),
    ('backend.services.timeline_service','export_timeline'),
    ('backend.services.rendering.project_render','run_render'),
    ('backend.services.scene_description','describe'),
}


class JobCancelled(BaseException):
    pass


def remember_script(script_id):
    callback=getattr(_context,'remember',None)
    if callback:callback(script_id)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobRunner:
    """Runs heavy work sequentially and tracks progress in memory + SQLite."""

    def __init__(self, max_workers: int = 1) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="heavy")
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._requests={};self._events={};self._futures={}

    def submit(
        self,
        kind: str,
        fn: Callable[..., Any],
        *args: Any,
        project_id: str | None = None,
        **kwargs: Any,
    ) -> str:
        job_id = uuid.uuid4().hex[:12]
        now = _now()
        job = {
            "id": job_id,
            "project_id": project_id,
            "kind": kind,
            "status": "queued",
            "progress": 0.0,
            "message": "",
            "result": None,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._requests[job_id]=(fn,args,dict(kwargs))
            self._events[job_id]=threading.Event()
        with db() as conn:
            conn.execute(
                "INSERT INTO jobs (id, project_id, kind, status, progress, message, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (job_id, project_id, kind, "queued", 0.0, "", now, now),
            )
        request={'module':fn.__module__,'name':fn.__name__,'args':args,'kwargs':kwargs}
        try:
            encoded=json.dumps(request,default=lambda obj:obj.model_dump() if hasattr(obj,'model_dump') else str(obj))
            with db() as conn:conn.execute('UPDATE jobs SET request=? WHERE id=?',(encoded,job_id))
        except (TypeError,ValueError):pass
        self._futures[job_id]=self._pool.submit(self._run, job_id, fn, args, kwargs)
        return job_id

    def _run(
        self,
        job_id: str,
        fn: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> None:
        if self._events[job_id].is_set():
            self._update(job_id,status='cancelled',message='Tarea pendiente cancelada.');return
        self._update(job_id, status="running", progress=0.01)
        kwargs = dict(kwargs)
        try:
            accepts_progress = "progress" in inspect.signature(fn).parameters
        except (TypeError, ValueError):
            accepts_progress = False
        if accepts_progress and kwargs.get("progress") is None:
            def advance(message,progress):
                if self._events[job_id].is_set():raise JobCancelled()
                self._update(job_id,message=message,progress=max(.01,min(.99,float(progress))))
            kwargs['progress']=advance
        try:
            if self._events[job_id].is_set():raise JobCancelled()
            _context.remember=lambda script_id:self._remember_script(job_id,script_id)
            result = fn(*args, **kwargs)
            if self._events[job_id].is_set():raise JobCancelled()
        except JobCancelled:
            self._update(job_id,status='cancelled',message='Cancelada al terminar la fase en curso. Los resultados ya completados se conservan.')
            return
        except Exception as exc:  # noqa: BLE001 - surfaced to the client
            logger.error("job %s failed: %s\n%s", job_id, exc, traceback.format_exc())
            self._update(job_id, status="error", message=str(exc))
            return
        finally:_context.remember=None
        self._update(job_id, status="done", progress=1.0, result=result)

    def _update(self, job_id: str, **fields: Any) -> None:
        now = _now()
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            job.update(fields)
            job["updated_at"] = now
        with db() as conn:
            conn.execute(
                "UPDATE jobs SET status=?, progress=?, message=?, updated_at=?, result=?,cancel_requested=? WHERE id=?",
                (
                    job["status"],
                    job["progress"],
                    job["message"],
                    now,
                    json.dumps(job["result"], ensure_ascii=False),
                    int(job.get('cancel_requested',False)),
                    job_id,
                ),
            )

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def cancel(self,job_id):
        job=self.get(job_id)
        if not job:raise ValueError('Esta tarea ya no está activa en este servidor.')
        if job['status'] not in ('queued','running'):raise ValueError('La tarea ya terminó.')
        self._events[job_id].set()
        future=self._futures.get(job_id)
        if job['status']=='queued' and future and future.cancel():
            self._update(job_id,status='cancelled',cancel_requested=True,message='Tarea pendiente cancelada.')
        else:self._update(job_id,cancel_requested=True,message='Cancelación solicitada: esperando el final de la fase actual.')
        return self.get(job_id)

    def _remember_script(self,job_id,script_id):
        fn,args,kwargs=self._requests[job_id];kwargs['script_id']=script_id
        with db() as conn:
            row=conn.execute('SELECT request FROM jobs WHERE id=?',(job_id,)).fetchone()
            if row and row['request']:
                request=json.loads(row['request']);request['kwargs']['script_id']=script_id
                conn.execute('UPDATE jobs SET request=? WHERE id=?',(json.dumps(request),job_id))

    def retry(self,job_id):
        with db() as conn:row=conn.execute('SELECT * FROM jobs WHERE id=?',(job_id,)).fetchone()
        if not row or row['status'] not in ('error','cancelled'):raise ValueError('Solo se reintentan tareas fallidas o canceladas.')
        if job_id in self._requests:fn,args,kwargs=self._requests[job_id]
        else:
            request=json.loads(row['request'] or '{}');key=(request.get('module'),request.get('name'))
            if key not in PERSISTENT_TASKS:raise ValueError('Esta tarea antigua no conserva parámetros de reintento. Iníciala desde su pantalla.')
            fn=getattr(importlib.import_module(key[0]),key[1]);args=request['args'];kwargs=request['kwargs']
        return self.submit(row['kind'],fn,*args,project_id=row['project_id'],**kwargs)

    def list_jobs(self,project_id=None):
        with db() as conn:
            rows=conn.execute('SELECT * FROM jobs '+('WHERE project_id=? ' if project_id else '')+'ORDER BY created_at DESC LIMIT 30', (project_id,) if project_id else ()).fetchall()
        result=[]
        for row in rows:
            item=dict(row);request=json.loads(item.pop('request',None) or '{}');item.pop('result',None)
            item['can_retry']=item['status'] in ('error','cancelled') and (item['id'] in self._requests or (request.get('module'),request.get('name')) in PERSISTENT_TASKS)
            result.append(item)
        return result

    def recover_interrupted(self) -> None:
        with db() as conn:
            conn.execute(
                "UPDATE projects SET status='error' WHERE id IN "
                "(SELECT project_id FROM jobs WHERE status IN ('queued','running'))"
            )
            conn.execute(
                "UPDATE jobs SET status='error', message=?, updated_at=? "
                "WHERE status IN ('queued','running')",
                ("El servidor se reinició. Vuelve a iniciar la tarea.", _now()),
            )


runner = JobRunner(settings.max_workers)
