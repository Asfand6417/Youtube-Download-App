from __future__ import annotations

from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from .models import DownloadPreset, JobRecord, JobStatus, VideoMetadata
from .utils import iso_now


class JobRepository:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    preset TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL,
                    message TEXT,
                    title TEXT,
                    uploader TEXT,
                    thumbnail TEXT,
                    duration INTEGER,
                    output_path TEXT,
                    output_name TEXT,
                    error TEXT,
                    metadata_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)")

    def create_job(self, *, url: str, preset: DownloadPreset, metadata: VideoMetadata) -> JobRecord:
        job_id = uuid4().hex[:12]
        now = iso_now()
        metadata_json = metadata.model_dump_json()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, url, preset, status, progress, message, title, uploader, thumbnail,
                    duration, output_path, output_name, error, metadata_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    url,
                    preset.value,
                    JobStatus.queued.value,
                    0.0,
                    "Queued for download",
                    metadata.title,
                    metadata.uploader,
                    metadata.thumbnail,
                    metadata.duration,
                    None,
                    None,
                    None,
                    metadata_json,
                    now,
                    now,
                ),
            )

        job = self.get_job(job_id)
        if job is None:
            raise RuntimeError("Failed to create job record.")
        return job

    def list_jobs(self, limit: int = 20) -> list[JobRecord]:
        capped_limit = max(1, min(limit, 100))
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY datetime(created_at) DESC LIMIT ?",
                (capped_limit,),
            ).fetchall()
        return [JobRecord.from_row(row) for row in rows]

    def get_job(self, job_id: str) -> JobRecord | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if row is None:
            return None
        return JobRecord.from_row(row)

    def mark_running(self, job_id: str, message: str = "Downloading video") -> None:
        self._update(job_id, status=JobStatus.downloading, progress=0.0, message=message, error=None)

    def update_progress(self, job_id: str, progress: float | None, message: str | None = None) -> None:
        self._update(job_id, progress=progress, message=message)

    def mark_completed(self, job_id: str, output_path: Path, message: str = "Download complete") -> None:
        self._update(
            job_id,
            status=JobStatus.completed,
            progress=100.0,
            message=message,
            output_path=str(output_path),
            output_name=output_path.name,
            error=None,
        )

    def mark_failed(self, job_id: str, error: str, message: str | None = None) -> None:
        self._update(
            job_id,
            status=JobStatus.failed,
            message=message or "Download failed",
            error=error,
        )

    def _update(
        self,
        job_id: str,
        *,
        status: JobStatus | None = None,
        progress: float | None = None,
        message: str | None = None,
        output_path: str | None = None,
        output_name: str | None = None,
        error: str | None = None,
    ) -> None:
        columns: list[str] = []
        values: list[Any] = []

        def add(column: str, value: Any) -> None:
            columns.append(f"{column} = ?")
            values.append(value)

        if status is not None:
            add("status", status.value)
        if progress is not None:
            add("progress", progress)
        if message is not None:
            add("message", message)
        if output_path is not None:
            add("output_path", output_path)
        if output_name is not None:
            add("output_name", output_name)
        if error is not None:
            add("error", error)

        add("updated_at", iso_now())

        if not columns:
            return

        values.append(job_id)

        with self._connect() as conn:
            conn.execute(
                f"UPDATE jobs SET {', '.join(columns)} WHERE id = ?",
                values,
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn
