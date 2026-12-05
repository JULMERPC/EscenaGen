import sqlite3
import json
from datetime import datetime, timezone
from contextlib import contextmanager
from typing import Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS edit_proposals (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    base_revision INTEGER NOT NULL,
    applied_revision INTEGER,
    status TEXT NOT NULL,
    provider TEXT NOT NULL,
    brief TEXT NOT NULL,
    plan TEXT NOT NULL,
    before_payload TEXT NOT NULL,
    after_payload TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timelines (
    project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS timeline_drafts (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    client_id TEXT NOT NULL,
    base_revision INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    payload TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY(project_id,client_id)
);
CREATE TABLE IF NOT EXISTS timeline_history (
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY(project_id,revision)
);
CREATE TRIGGER IF NOT EXISTS timeline_history_insert AFTER INSERT ON timelines
BEGIN
    INSERT OR IGNORE INTO timeline_history VALUES(NEW.project_id,NEW.revision,NEW.payload,strftime('%Y-%m-%dT%H:%M:%fZ','now'));
END;
CREATE TRIGGER IF NOT EXISTS timeline_history_update AFTER UPDATE ON timelines
WHEN NEW.revision <> OLD.revision OR NEW.payload <> OLD.payload
BEGIN
    INSERT OR IGNORE INTO timeline_history VALUES(NEW.project_id,NEW.revision,NEW.payload,strftime('%Y-%m-%dT%H:%M:%fZ','now'));
END;
CREATE TABLE IF NOT EXISTS timeline_assets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    duration REAL NOT NULL,
    UNIQUE(project_id, path)
);
CREATE TABLE IF NOT EXISTS projects (
    id              TEXT PRIMARY KEY,
    name            TEXT NOT NULL,
    work_title      TEXT NOT NULL,
    synopsis        TEXT NOT NULL DEFAULT '',
    duration_target INTEGER NOT NULL DEFAULT 30,
    style           TEXT NOT NULL DEFAULT 'cinematic',
    spoiler_level   TEXT NOT NULL DEFAULT 'none',
    voice           TEXT NOT NULL DEFAULT 'qwen:mi_voz',
    status          TEXT NOT NULL DEFAULT 'created',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS media (
    id               TEXT PRIMARY KEY,
    project_id       TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path             TEXT NOT NULL,
    filename         TEXT NOT NULL,
    sha256           TEXT NOT NULL,
    duration         REAL,
    width            INTEGER,
    height           INTEGER,
    fps              REAL,
    video_codec      TEXT,
    audio_codec      TEXT,
    audio_streams    INTEGER NOT NULL DEFAULT 0,
    subtitle_streams INTEGER NOT NULL DEFAULT 0,
    language         TEXT,
    created_at       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_media_project ON media(project_id);

CREATE TABLE IF NOT EXISTS scenes (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    media_id        TEXT NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    idx             INTEGER NOT NULL,
    start_time      REAL NOT NULL,
    end_time        REAL NOT NULL,
    duration        REAL NOT NULL,
    thumbnail_path  TEXT,
    frame_paths     TEXT NOT NULL DEFAULT '[]',
    transcript      TEXT NOT NULL DEFAULT '',
    embedding_path  TEXT,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scenes_media ON scenes(media_id, idx);

CREATE TABLE IF NOT EXISTS scripts (
    id          TEXT PRIMARY KEY,
    project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    model       TEXT NOT NULL,
    payload     TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scripts_project ON scripts(project_id);

CREATE TABLE IF NOT EXISTS transcripts (
    media_id             TEXT PRIMARY KEY REFERENCES media(id) ON DELETE CASCADE,
    project_id           TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    language             TEXT,
    language_probability REAL,
    duration             REAL,
    segments             TEXT NOT NULL,
    created_at           TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_transcripts_project ON transcripts(project_id);

CREATE TABLE IF NOT EXISTS renders (
    id          TEXT PRIMARY KEY,
    project_id  TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    path        TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_renders_project ON renders(project_id);

CREATE TABLE IF NOT EXISTS generated_montages (
    render_id TEXT PRIMARY KEY REFERENCES renders(id) ON DELETE CASCADE,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    script_id TEXT,
    script_fingerprint TEXT,
    payload TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id          TEXT PRIMARY KEY,
    project_id  TEXT,
    kind        TEXT NOT NULL,
    status      TEXT NOT NULL,
    progress    REAL NOT NULL DEFAULT 0,
    message     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_project ON jobs(project_id);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.db_path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(SCHEMA)
        columns={row[1] for row in conn.execute('PRAGMA table_info(projects)')}
        if 'output_format' not in columns:conn.execute("ALTER TABLE projects ADD COLUMN output_format TEXT NOT NULL DEFAULT 'vertical'")
        migrate_objectives='video_mode' not in columns
        if 'video_mode' not in columns:
            conn.execute("ALTER TABLE projects ADD COLUMN video_mode TEXT NOT NULL DEFAULT 'narrated'")
        if 'facts_and_sources' not in columns:
            conn.execute("ALTER TABLE projects ADD COLUMN facts_and_sources TEXT NOT NULL DEFAULT ''")
        if migrate_objectives:
            for row in conn.execute('SELECT id FROM projects').fetchall():
                objective=legacy_objective(conn,row['id'])
                if objective:
                    conn.execute('UPDATE projects SET video_mode=?,facts_and_sources=? WHERE id=?',(*objective,row['id']))
        conn.execute("INSERT OR IGNORE INTO timeline_history SELECT project_id,revision,payload,? FROM timelines",(datetime.now(timezone.utc).isoformat(),))
        if "result" not in {row[1] for row in conn.execute("PRAGMA table_info(jobs)")}:
            conn.execute("ALTER TABLE jobs ADD COLUMN result TEXT")
        job_columns={row[1] for row in conn.execute('PRAGMA table_info(jobs)')}
        if 'request' not in job_columns:conn.execute('ALTER TABLE jobs ADD COLUMN request TEXT')
        if 'cancel_requested' not in job_columns:conn.execute('ALTER TABLE jobs ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0')
        scene_columns={row[1] for row in conn.execute('PRAGMA table_info(scenes)')}
        if 'visual_description' not in scene_columns:conn.execute("ALTER TABLE scenes ADD COLUMN visual_description TEXT NOT NULL DEFAULT ''")
        if 'description_reviewed' not in scene_columns:conn.execute('ALTER TABLE scenes ADD COLUMN description_reviewed INTEGER NOT NULL DEFAULT 0')
        if 'description_query_en' not in scene_columns:conn.execute("ALTER TABLE scenes ADD COLUMN description_query_en TEXT NOT NULL DEFAULT ''")
        if 'description_revision' not in scene_columns:conn.execute('ALTER TABLE scenes ADD COLUMN description_revision INTEGER NOT NULL DEFAULT 0')
        # Upgrade legacy projects without changing generated audio or renders.
        conn.execute("UPDATE projects SET voice=? WHERE voice='ef_dora' OR voice LIKE 'kokoro:%'",(settings.tts_voice,))


def legacy_objective(conn,project_id):
    row=conn.execute("SELECT brief FROM edit_proposals WHERE project_id=? AND status='applied' ORDER BY applied_revision DESC,created_at DESC LIMIT 1",(project_id,)).fetchone()
    if not row:return None
    try:
        brief=json.loads(row['brief']);mode=brief.get('mode')
        if mode not in ('narrated','original','curiosities'):return None
        facts=brief.get('facts_and_sources','')
        return mode,facts if isinstance(facts,str) else ''
    except (ValueError,AttributeError):return None
