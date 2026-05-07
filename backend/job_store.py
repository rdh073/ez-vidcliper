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
                    video_path TEXT,
                    transcript_json TEXT,
                    scenes_json TEXT,
                    in_w INTEGER,
                    in_h INTEGER,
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
                    reason TEXT NOT NULL DEFAULT '',
                    virality_score INTEGER NOT NULL DEFAULT 0,
                    start REAL NOT NULL DEFAULT 0,
                    end REAL NOT NULL DEFAULT 0,
                    duration REAL NOT NULL DEFAULT 0,
                    format TEXT NOT NULL DEFAULT '',
                    reframe TEXT NOT NULL DEFAULT '',
                    clip_path TEXT NOT NULL DEFAULT '',
                    srt_path TEXT NOT NULL DEFAULT '',
                    thumbnail_path TEXT NOT NULL DEFAULT '',
                    liked INTEGER,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_created_at
                    ON jobs(created_at DESC);

                CREATE INDEX IF NOT EXISTS idx_clips_job_id
                    ON clips(job_id, clip_index);

                CREATE INDEX IF NOT EXISTS idx_clips_score
                    ON clips(job_id, virality_score DESC);

                CREATE TABLE IF NOT EXISTS agent_sessions (
                    id TEXT PRIMARY KEY,
                    job_id TEXT,
                    title TEXT NOT NULL DEFAULT '',
                    provider TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT '',
                    tokens_in INTEGER NOT NULL DEFAULT 0,
                    tokens_out INTEGER NOT NULL DEFAULT 0,
                    cost_usd REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS agent_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    tokens_in INTEGER,
                    tokens_out INTEGER,
                    cost_usd REAL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES agent_sessions(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_agent_msg_session
                    ON agent_messages(session_id, id);

                CREATE TABLE IF NOT EXISTS broll_assets (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL DEFAULT 'upload',
                    source_path TEXT NOT NULL DEFAULT '',
                    source_url TEXT NOT NULL DEFAULT '',
                    duration REAL NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    keywords TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS brand_templates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    caption_font_name TEXT NOT NULL DEFAULT 'Arial Black',
                    caption_font_size_pct REAL NOT NULL DEFAULT 0.05,
                    caption_primary_color TEXT NOT NULL DEFAULT '&H0000FFFF',
                    caption_secondary_color TEXT NOT NULL DEFAULT '&H00FFFFFF',
                    caption_outline_color TEXT NOT NULL DEFAULT '&H00000000',
                    caption_outline_width INTEGER NOT NULL DEFAULT 6,
                    caption_shadow_color TEXT NOT NULL DEFAULT '&H64000000',
                    caption_margin_v_pct REAL NOT NULL DEFAULT 0.22,
                    hook_font_size_pct REAL NOT NULL DEFAULT 0.055,
                    hook_box_alpha REAL NOT NULL DEFAULT 0.55,
                    logo_path TEXT NOT NULL DEFAULT '',
                    logo_position TEXT NOT NULL DEFAULT 'top-right',
                    logo_scale_pct REAL NOT NULL DEFAULT 0.08,
                    logo_opacity REAL NOT NULL DEFAULT 0.85,
                    cta_text TEXT NOT NULL DEFAULT '',
                    cta_duration_s REAL NOT NULL DEFAULT 3.0,
                    intro_path TEXT NOT NULL DEFAULT '',
                    outro_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

            # Idempotent ALTERs for older databases
            for col, ddl in [
                ("video_path", "ALTER TABLE jobs ADD COLUMN video_path TEXT"),
                ("transcript_json", "ALTER TABLE jobs ADD COLUMN transcript_json TEXT"),
                ("scenes_json", "ALTER TABLE jobs ADD COLUMN scenes_json TEXT"),
                ("in_w", "ALTER TABLE jobs ADD COLUMN in_w INTEGER"),
                ("in_h", "ALTER TABLE jobs ADD COLUMN in_h INTEGER"),
            ]:
                try:
                    db.execute(ddl)
                except sqlite3.OperationalError:
                    pass  # column already exists
            for col, ddl in [
                ("reason", "ALTER TABLE clips ADD COLUMN reason TEXT NOT NULL DEFAULT ''"),
                ("liked", "ALTER TABLE clips ADD COLUMN liked INTEGER"),
                ("updated_at", "ALTER TABLE clips ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''"),
                ("thumbnail_path", "ALTER TABLE clips ADD COLUMN thumbnail_path TEXT NOT NULL DEFAULT ''"),
            ]:
                try:
                    db.execute(ddl)
                except sqlite3.OperationalError:
                    pass
            # Phase 4 brand-template additions: logo / CTA / intro / outro
            for ddl in (
                "ALTER TABLE brand_templates ADD COLUMN logo_path TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE brand_templates ADD COLUMN logo_position TEXT NOT NULL DEFAULT 'top-right'",
                "ALTER TABLE brand_templates ADD COLUMN logo_scale_pct REAL NOT NULL DEFAULT 0.08",
                "ALTER TABLE brand_templates ADD COLUMN logo_opacity REAL NOT NULL DEFAULT 0.85",
                "ALTER TABLE brand_templates ADD COLUMN cta_text TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE brand_templates ADD COLUMN cta_duration_s REAL NOT NULL DEFAULT 3.0",
                "ALTER TABLE brand_templates ADD COLUMN intro_path TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE brand_templates ADD COLUMN outro_path TEXT NOT NULL DEFAULT ''",
            ):
                try:
                    db.execute(ddl)
                except sqlite3.OperationalError:
                    pass

            # Per-session opt-in to provider-side built-in tools (web_search,
            # web_fetch). Stored as JSON list of strings.
            for ddl in (
                "ALTER TABLE agent_sessions ADD COLUMN builtin_tools_json TEXT NOT NULL DEFAULT '[]'",
            ):
                try:
                    db.execute(ddl)
                except sqlite3.OperationalError:
                    pass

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
                        job_id, clip_index, title, hook, reason, virality_score,
                        start, end, duration, format, reframe, clip_path,
                        srt_path, thumbnail_path, metadata_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        int(clip.get("index", 0)),
                        str(clip.get("title", "")),
                        str(clip.get("hook", "")),
                        str(clip.get("reason", "")),
                        int(clip.get("virality_score", 0)),
                        float(clip.get("start", 0)),
                        float(clip.get("end", 0)),
                        float(clip.get("duration", 0)),
                        str(clip.get("format", "")),
                        str(clip.get("reframe", "")),
                        str(clip.get("clip_path", "")),
                        str(clip.get("srt_path", "")),
                        str(clip.get("thumbnail_path", "")),
                        json.dumps(clip, ensure_ascii=False),
                        now,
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

    def update_job(self, job_id: str, *, force: bool = False, **fields: Any) -> None:
        """Patch a job row.

        Status invariant: once a job reaches a terminal status (``completed``
        or ``failed``), it can't transition out without ``force=True``. Stops
        accidental regression if a stale background task lands a write after
        the job already terminated.
        """
        if not fields:
            return

        allowed = {
            "status", "progress", "message", "result_json", "error", "completed_at",
            "video_path", "transcript_json", "scenes_json", "in_w", "in_h",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return

        # Forward-only status guard. Read the current row once; if it's
        # already terminal AND the caller is trying to change status (or any
        # other field), refuse unless force=True.
        if not force:
            new_status = updates.get("status")
            if new_status is not None and new_status != "completed" and new_status != "failed":
                current = self.get_job(job_id)
                if current and current.get("status") in TERMINAL_STATUSES:
                    raise ValueError(
                        f"job {job_id} is already {current['status']}; "
                        f"refusing transition to {new_status!r} without force=True"
                    )

        updates["updated_at"] = _now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values()) + [job_id]
        with self._connect() as db:
            db.execute(f"UPDATE jobs SET {assignments} WHERE id = ?", values)

    def save_job_context(
        self,
        job_id: str,
        *,
        video_path: str,
        transcript: dict,
        scenes: list,
        in_w: int,
        in_h: int,
    ) -> None:
        """Persist post-ingest context so a clip can be re-rendered without re-running it all."""
        self.update_job(
            job_id,
            video_path=video_path,
            transcript_json=json.dumps(transcript, ensure_ascii=False),
            scenes_json=json.dumps(scenes, ensure_ascii=False),
            in_w=in_w,
            in_h=in_h,
        )

    def update_job_settings(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        """Patch the decoded ``settings`` object for a job.

        Keeps the ``settings_json`` storage detail inside the repository so
        routes/tools don't reach through private connection helpers.
        """
        job = self.get_job(job_id)
        if job is None:
            return None

        settings = dict(job.get("settings") or {})
        settings.update(fields)
        with self._connect() as db:
            db.execute(
                "UPDATE jobs SET settings_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(settings, ensure_ascii=False), _now(), job_id),
            )
        return self.get_job(job_id)

    def find_job_by_setting(self, key: str, value: Any) -> dict[str, Any] | None:
        """Return the newest job whose decoded settings contain ``key == value``."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC"
            ).fetchall()
        for row in rows:
            job = _decode_job(row)
            if job.get("settings", {}).get(key) == value:
                return job
        return None

    def get_job_transcript(self, job_id: str) -> dict[str, Any] | None:
        """Return a decoded transcript for a job, or ``None`` if job is missing."""
        with self._connect() as db:
            row = db.execute(
                "SELECT transcript_json FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        if row is None:
            return None
        raw = row["transcript_json"]
        if not raw:
            return {"segments": [], "words": []}
        try:
            transcript = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"transcript JSON is corrupt for job: {job_id}") from exc
        if not isinstance(transcript, dict):
            raise ValueError(f"transcript JSON is not an object for job: {job_id}")
        return transcript

    def get_clip(self, clip_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        return _decode_clip(row) if row else None

    def update_clip(self, clip_id: int, **fields: Any) -> dict[str, Any] | None:
        """Patch one clip row.

        Invariants enforced here so every caller (route, agent tool, future
        worker / migration script) gets the same guarantees:

          - ``start`` and ``end`` are joint — if either is touched, the new
            window must satisfy ``start < end``. Raises :class:`ValueError`
            on violation; callers should treat it as a 422-equivalent.
          - ``duration`` is recomputed from the new (or persisted) start/end
            whenever either bound moves, so callers never have to remember.
          - Unknown fields are silently dropped (whitelist below).
        """
        allowed = {
            "title", "hook", "reason", "start", "end", "duration",
            "virality_score", "format", "reframe",
            "clip_path", "srt_path", "thumbnail_path", "liked", "metadata_json",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return self.get_clip(clip_id)

        # Joint start/end check + duration recompute.
        if "start" in updates or "end" in updates:
            current = self.get_clip(clip_id)
            if current is None:
                return None
            new_start = float(updates.get("start", current["start"]))
            new_end = float(updates.get("end", current["end"]))
            if new_end <= new_start:
                raise ValueError(
                    f"clip window invalid: end ({new_end}) must be greater "
                    f"than start ({new_start})"
                )
            updates["duration"] = round(new_end - new_start, 2)

        updates["updated_at"] = _now()
        assignments = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [clip_id]
        with self._connect() as db:
            db.execute(f"UPDATE clips SET {assignments} WHERE id = ?", values)
        return self.get_clip(clip_id)

    def set_clip_reaction(self, clip_id: int, liked: bool | None) -> dict[str, Any] | None:
        """liked: True / False / None (clears)."""
        value = None if liked is None else (1 if liked else 0)
        return self.update_clip(clip_id, liked=value)

    # ── brand templates ────────────────────────────────────────────────────────

    _TEMPLATE_FIELDS = (
        "name",
        "caption_font_name", "caption_font_size_pct",
        "caption_primary_color", "caption_secondary_color",
        "caption_outline_color", "caption_outline_width", "caption_shadow_color",
        "caption_margin_v_pct",
        "hook_font_size_pct", "hook_box_alpha",
        # Phase 4 — logo / CTA / intro / outro
        "logo_path", "logo_position", "logo_scale_pct", "logo_opacity",
        "cta_text", "cta_duration_s",
        "intro_path", "outro_path",
    )

    def create_template(self, **fields: Any) -> dict[str, Any]:
        if not fields.get("name"):
            raise ValueError("template name is required")

        cols = ["name"]
        values: list[Any] = [str(fields["name"])]
        for col in self._TEMPLATE_FIELDS:
            if col == "name":
                continue
            if col in fields and fields[col] is not None:
                cols.append(col)
                values.append(fields[col])

        cols.extend(["created_at", "updated_at"])
        now = _now()
        values.extend([now, now])
        placeholders = ", ".join("?" for _ in cols)
        with self._connect() as db:
            cursor = db.execute(
                f"INSERT INTO brand_templates ({', '.join(cols)}) VALUES ({placeholders})",
                values,
            )
            tid = cursor.lastrowid
        result = self.get_template(int(tid))
        if result is None:
            raise RuntimeError("failed to create template")
        return result

    def list_templates(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM brand_templates ORDER BY id ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_template(self, template_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM brand_templates WHERE id = ?", (template_id,)
            ).fetchone()
        return dict(row) if row else None

    def update_template(self, template_id: int, **fields: Any) -> dict[str, Any] | None:
        updates = {k: v for k, v in fields.items()
                   if k in self._TEMPLATE_FIELDS and v is not None}
        if not updates:
            return self.get_template(template_id)
        updates["updated_at"] = _now()
        assignments = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [template_id]
        with self._connect() as db:
            db.execute(
                f"UPDATE brand_templates SET {assignments} WHERE id = ?", values
            )
        return self.get_template(template_id)

    def delete_template(self, template_id: int) -> bool:
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM brand_templates WHERE id = ?", (template_id,)
            )
        return cur.rowcount > 0

    # ── B-roll assets (Phase 7) ───────────────────────────────────────────────

    _BROLL_FIELDS = (
        "name", "source_type", "source_path", "source_url",
        "duration", "width", "height", "keywords",
    )

    def create_broll_asset(self, **fields: Any) -> dict[str, Any]:
        if not fields.get("name"):
            raise ValueError("broll asset name is required")
        cols = ["name"]
        values: list[Any] = [str(fields["name"])]
        for col in self._BROLL_FIELDS:
            if col == "name":
                continue
            if col in fields and fields[col] is not None:
                cols.append(col)
                values.append(fields[col])
        cols.extend(["created_at", "updated_at"])
        now = _now()
        values.extend([now, now])
        placeholders = ", ".join("?" for _ in cols)
        with self._connect() as db:
            cur = db.execute(
                f"INSERT INTO broll_assets ({', '.join(cols)}) VALUES ({placeholders})",
                values,
            )
            aid = cur.lastrowid
        result = self.get_broll_asset(int(aid))
        if result is None:
            raise RuntimeError("failed to create broll asset")
        return result

    def list_broll_assets(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM broll_assets ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_broll_asset(self, asset_id: int) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM broll_assets WHERE id = ?", (asset_id,)
            ).fetchone()
        return dict(row) if row else None

    def delete_broll_asset(self, asset_id: int) -> bool:
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM broll_assets WHERE id = ?", (asset_id,)
            )
        return cur.rowcount > 0

    # ── agent sessions / messages ──────────────────────────────────────────────

    def create_agent_session(
        self,
        session_id: str,
        *,
        provider: str,
        model: str,
        job_id: str | None = None,
        title: str = "",
        builtin_tools: list[str] | None = None,
    ) -> dict[str, Any]:
        now = _now()
        builtin_json = json.dumps(list(builtin_tools or []), ensure_ascii=False)
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO agent_sessions (
                    id, job_id, title, provider, model,
                    tokens_in, tokens_out, cost_usd,
                    builtin_tools_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?)
                """,
                (session_id, job_id, title, provider, model, builtin_json, now, now),
            )
        result = self.get_agent_session(session_id)
        if result is None:
            raise RuntimeError(f"failed to create agent session: {session_id}")
        return result

    def get_agent_session(self, session_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM agent_sessions WHERE id = ?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        data = dict(row)
        # Decode builtin_tools_json into a Python list at the storage boundary
        # so callers (route, runtime) never have to remember to parse it.
        raw = data.pop("builtin_tools_json", "[]")
        try:
            data["builtin_tools"] = json.loads(raw) if raw else []
        except (TypeError, json.JSONDecodeError):
            data["builtin_tools"] = []
        return data

    def list_agent_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM agent_sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            data = dict(row)
            raw = data.pop("builtin_tools_json", "[]")
            try:
                data["builtin_tools"] = json.loads(raw) if raw else []
            except (TypeError, json.JSONDecodeError):
                data["builtin_tools"] = []
            out.append(data)
        return out

    def append_agent_message(
        self,
        session_id: str,
        *,
        role: str,
        content: dict[str, Any] | list | str,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost_usd: float | None = None,
    ) -> dict[str, Any]:
        if role not in ("user", "assistant", "tool", "system"):
            raise ValueError(f"invalid role: {role!r}")
        now = _now()
        with self._connect() as db:
            cur = db.execute(
                """
                INSERT INTO agent_messages (
                    session_id, role, content_json,
                    tokens_in, tokens_out, cost_usd, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id, role,
                    json.dumps(content, ensure_ascii=False),
                    tokens_in, tokens_out, cost_usd,
                    now,
                ),
            )
            mid = cur.lastrowid
            db.execute(
                """
                UPDATE agent_sessions SET
                    tokens_in = tokens_in + COALESCE(?, 0),
                    tokens_out = tokens_out + COALESCE(?, 0),
                    cost_usd = cost_usd + COALESCE(?, 0),
                    updated_at = ?
                WHERE id = ?
                """,
                (tokens_in, tokens_out, cost_usd, now, session_id),
            )
        return self._get_agent_message(int(mid))

    def get_agent_messages(self, session_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM agent_messages WHERE session_id = ? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [_decode_agent_message(row) for row in rows]

    def _get_agent_message(self, message_id: int) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM agent_messages WHERE id = ?", (message_id,)
            ).fetchone()
        if row is None:
            raise RuntimeError(f"agent message disappeared: {message_id}")
        return _decode_agent_message(row)

    def update_agent_message_content(
        self,
        message_id: int,
        *,
        content: dict[str, Any] | list | str,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        cost_usd: float | None = None,
    ) -> dict[str, Any]:
        now = _now()
        with self._connect() as db:
            row = db.execute(
                "SELECT session_id FROM agent_messages WHERE id = ?",
                (message_id,),
            ).fetchone()
            if row is None:
                raise RuntimeError(f"agent message not found: {message_id}")
            session_id = row["session_id"]
            db.execute(
                """
                UPDATE agent_messages SET
                    content_json = ?,
                    tokens_in = CASE
                        WHEN ? IS NULL THEN tokens_in
                        ELSE COALESCE(tokens_in, 0) + ?
                    END,
                    tokens_out = CASE
                        WHEN ? IS NULL THEN tokens_out
                        ELSE COALESCE(tokens_out, 0) + ?
                    END,
                    cost_usd = CASE
                        WHEN ? IS NULL THEN cost_usd
                        ELSE COALESCE(cost_usd, 0) + ?
                    END
                WHERE id = ?
                """,
                (
                    json.dumps(content, ensure_ascii=False),
                    tokens_in, tokens_in,
                    tokens_out, tokens_out,
                    cost_usd, cost_usd,
                    message_id,
                ),
            )
            db.execute(
                """
                UPDATE agent_sessions SET
                    tokens_in = tokens_in + COALESCE(?, 0),
                    tokens_out = tokens_out + COALESCE(?, 0),
                    cost_usd = cost_usd + COALESCE(?, 0),
                    updated_at = ?
                WHERE id = ?
                """,
                (tokens_in, tokens_out, cost_usd, now, session_id),
            )
        return self._get_agent_message(int(message_id))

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

    def get_clips(self, job_id: str, sort: str = "chrono") -> list[dict[str, Any]]:
        """sort: 'chrono' (clip_index asc) or 'score' (virality_score desc)."""
        order_by = (
            "virality_score DESC, clip_index ASC, id ASC"
            if sort == "score"
            else "start ASC, clip_index ASC, id ASC"
        )
        with self._connect() as db:
            rows = db.execute(
                f"SELECT * FROM clips WHERE job_id = ? ORDER BY {order_by}",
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


def _decode_agent_message(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    content_json = data.pop("content_json", None)
    try:
        data["content"] = json.loads(content_json) if content_json else None
    except json.JSONDecodeError:
        data["content"] = content_json  # fall back to raw on corruption
    return data


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")
