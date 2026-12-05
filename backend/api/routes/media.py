import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from ...core import repo
from ...core.config import settings
from ...models.schemas import MediaOut
from ...services.media_probe import MediaProbeError, probe_media, sha256_file

router = APIRouter(prefix="/api/projects/{project_id}/media", tags=["media"])


def _store_upload(project_id: str, upload: UploadFile) -> Path:
    safe_name = Path(upload.filename or "upload.bin").name
    if not safe_name:
        raise HTTPException(status_code=400, detail="Invalid filename")
    dest_dir = settings.path("projects", project_id, "media")
    # Reserve a unique path atomically, including concurrent homonymous uploads.
    dest = None
    try:
        with tempfile.NamedTemporaryFile(prefix='upload-',suffix=Path(safe_name).suffix,dir=dest_dir,delete=False) as handle:
            dest = Path(handle.name)
            shutil.copyfileobj(upload.file, handle)
    except BaseException:
        if dest is not None:
            dest.unlink(missing_ok=True)
        raise
    return dest


@router.post("", response_model=MediaOut, status_code=201)
async def add_media(
    project_id: str,
    path: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> dict:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    if file is None and not path:
        raise HTTPException(status_code=400, detail="Provide a local path or upload a file")

    if file is not None:
        dest = await run_in_threadpool(_store_upload, project_id, file)
    else:
        dest = Path(path).expanduser().resolve()
        if not dest.exists() or not dest.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {dest}")

    try:
        probe = await run_in_threadpool(probe_media, dest)
        digest = await run_in_threadpool(sha256_file, dest)
        name = Path(file.filename or 'upload.bin').name if file is not None else dest.name
        return await run_in_threadpool(repo.add_media,project_id,str(dest),name,digest,probe)
    except MediaProbeError as exc:
        if file is not None:
            dest.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except BaseException:
        if file is not None:
            dest.unlink(missing_ok=True)
        raise


@router.get("", response_model=list[MediaOut])
def list_media(project_id: str) -> list[dict]:
    if repo.get_project(project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return repo.list_media(project_id)
