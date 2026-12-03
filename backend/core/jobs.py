import inspect
import json
import logging
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from .config import settings
from .db import db

logger = logging.getLogger("ai-recap.jobs")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobRunner:
    """Runs heavy work sequentially and tracks progress in memory + SQLite."""

    def __init__(self, max_workers: int = 1) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="heavy")
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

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
        with db() as conn:
            conn.execute(
                "INSERT INTO jobs (id, project_id, kind, status, progress, message, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (job_id, project_id, kind, "queued", 0.0, "", now, now),
            )
        self._pool.submit(self._run, job_id, fn, args, kwargs)
        return job_id

    def _run(
        self,
        job_id: str,
        fn: Callable[..., Any],
        args: tuple[Any, ...],
        kwargs: dict[str, Any],
    ) -> None:
        self._update(job_id, status="running", progress=0.01)
        kwargs = dict(kwargs)
        try:
            accepts_progress = "progress" in inspect.signature(fn).parameters
        except (TypeError, ValueError):
            accepts_progress = False
        if accepts_progress and kwargs.get("progress") is None:
            kwargs["progress"] = lambda message, progress: self._update(
                job_id,
                message=message,
                progress=max(0.01, min(0.99, float(progress))),
            )
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - surfaced to the client
            logger.error("job %s failed: %s\n%s", job_id, exc, traceback.format_exc())
            self._update(job_id, status="error", message=str(exc))
            return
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
                "UPDATE jobs SET status=?, progress=?, message=?, updated_at=?, result=? WHERE id=?",
                (
                    job["status"],
                    job["progress"],
                    job["message"],
                    now,
                    json.dumps(job["result"], ensure_ascii=False),
                    job_id,
                ),
            )

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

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
