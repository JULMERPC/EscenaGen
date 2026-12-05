import logging
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.routes import intelligence, media, pipeline, projects, render, scenes, script, timeline, assistant
from .core.config import settings
from .core.db import init_db
from .core.jobs import runner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("ai-recap")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.path("logs")
    settings.path("cache")
    settings.path("projects")
    settings.path("output")
    init_db()
    runner.recover_interrupted()
    logger.info("AI Recap Studio backend ready at http://%s:%s", settings.app_host, settings.app_port)
    yield


app = FastAPI(title="AI Recap Studio", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(media.router)
app.include_router(scenes.router)
app.include_router(intelligence.router)
app.include_router(script.router)
app.include_router(render.router)
app.include_router(pipeline.router)
app.include_router(timeline.router)
app.include_router(assistant.router)


def _ffmpeg_ok() -> bool:
    try:
        proc = subprocess.run(
            [settings.ffmpeg_bin, "-version"], capture_output=True, timeout=10
        )
        return proc.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "ffmpeg": _ffmpeg_ok(),
        "data_dir": str(settings.root),
    }


@app.get("/api/readiness")
def readiness() -> dict:
    import httpx
    models = []
    available = False
    try:
        response = httpx.get(f"{settings.ollama_base_url}/api/tags", timeout=3)
        response.raise_for_status()
        models = [model["name"] for model in response.json().get("models", [])]
        available = True
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return {"ollama": available, "script_model": settings.ollama_model,
            "script_model_ready": settings.ollama_model in models,
            'curiosity_model':settings.curiosity_model,'curiosity_model_ready':settings.curiosity_model in models}


FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend" / "dist"
STATIC_DIR = FRONTEND_DIR if (FRONTEND_DIR / "index.html").exists() else Path(__file__).resolve().parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")
