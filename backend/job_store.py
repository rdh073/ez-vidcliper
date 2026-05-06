from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TERMINAL_STATUSES = {"completed", "failed"}


class JobStore:
    """Small SQLite repository for local-first job and clip state."""

    def __init__(self, db_path: str = "data/vidcliper.db") -> None:
        self.db_path = Path(db_path)

    def init_schema(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    settings_json TEXT NOT NULL,
                    result_json TEXT,
                    error TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS clips (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    clip_index INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    hook TEXT NOT NULL DEFAULT '',
                    virality_score INTEGER NOT NULL DEFAULT 0,
                    start REAL NOT NULL DEFAULT 0,
                    end REAL NOT NULL DEFAULT 0,
                    duration REAL NOT NULL DEFAULT 0,
                    format TEXT NOT NULL DEFAULT '',
                    reframe TEXT NOT NULL DEFAULT '',
                    clip_path TEXT NOT NULL DEFAULT '',
                    srt_path TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_created_at
                    ON jobs(created_at DESC);

                CREATE INDEX IF NOT EXISTS idx_clips_job_id
                    ON clips(job_id, clip_index);
                """
            )

    def create_job(self, job_id: str, source: str, settings: dict[str, Any]) -> dict[str, Any]:
        now = _now()
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO jobs (
                    id, source, status, progress, message, settings_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    source,
                    "queued",
                    0,
                    "Queued",
                    json.dumps(settings, ensure_ascii=False),
                    now,
                    now,
                ),
            )
        job = self.get_job(job_id)
        if job is None:
            raise RuntimeError(f"Failed to create job: {job_id}")
        return job

    def mark_running(self, job_id: str, message: str = "Pipeline is running") -> None:
        self.update_job(job_id, status="processing", progress=5, message=message, error=None)

    def complete_job(self, job_id: str, clips: list[dict[str, Any]]) -> None:
        now = _now()
        with self._connect() as db:
            db.execute("DELETE FROM clips WHERE job_id = ?", (job_id,))
            for clip in clips:
                db.execute(
                    """
                    INSERT INTO clips (
                        job_id, clip_index, title, hook, virality_score,
                        start, end, duration, format, reframe, clip_path,
                        srt_path, metadata_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        int(clip.get("index", 0)),
                        str(clip.get("title", "")),
                        str(clip.get("hook", "")),
                        int(clip.get("virality_score", 0)),
                        float(clip.get("start", 0)),
                        float(clip.get("end", 0)),
                        float(clip.get("duration", 0)),
                        str(clip.get("format", "")),
                        str(clip.get("reframe", "")),
                        str(clip.get("clip_path", "")),
                        str(clip.get("srt_path", "")),
                        json.dumps(clip, ensure_ascii=False),
                        now,
                    ),
                )
            db.execute(
                """
                UPDATE jobs
                SET status = ?, progress = ?, message = ?, result_json = ?,
                    error = NULL, updated_at = ?, completed_at = ?
                WHERE id = ?
                """,
                (
                    "completed",
                    100,
                    f"Completed {len(clips)} clips",
                    json.dumps(clips, ensure_ascii=False),
                    now,
                    now,
                    job_id,
                ),
            )

    def fail_job(self, job_id: str, error: str) -> None:
        self.update_job(
            job_id,
            status="failed",
            progress=100,
            message="Pipeline failed",
            error=error,
            completed_at=_now(),
        )

    def update_job(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return

        allowed = {"status", "progress", "message", "result_json", "error", "completed_at"}
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return

        updates["updated_at"] = _now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values()) + [job_id]
        with self._connect() as db:
            db.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _decode_job(row) if row else None

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT j.*, COUNT(c.id) AS clip_count
                FROM jobs j
                LEFT JOIN clips c ON c.job_id = j.id
                GROUP BY j.id
                ORDER BY j.created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [_decode_job(row) for row in rows]

    def get_clips(self, job_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT * FROM clips
                WHERE job_id = ?
                ORDER BY clip_index ASC, id ASC
                """,
                (job_id,),
            ).fetchall()
        return [_decode_clip(row) for row in rows]

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db


def _decode_job(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    data["settings"] = json.loads(data.pop("settings_json") or "{}")
    result_json = data.pop("result_json", None)
    data["result"] = json.loads(result_json) if result_json else None
    return data


def _decode_clip(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    metadata_json = data.pop("metadata_json", None)
    data["metadata"] = json.loads(metadata_json) if metadata_json else {}
    return data


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")
