from __future__ import annotations

from queue import Empty, Full, Queue
from threading import Event, Thread
import time
from typing import Any, Mapping

from .config import Settings
from .downloader import DownloadOutcome, YouTubeDownloader
from .models import DownloadPreset, JobRecord
from .repository import JobRepository
from .utils import format_bytes, format_duration


class JobManager:
    def __init__(self, settings: Settings, repository: JobRepository, downloader: YouTubeDownloader) -> None:
        self.settings = settings
        self.repository = repository
        self.downloader = downloader
        self.queue: Queue[str] = Queue(maxsize=settings.max_queue_size)
        self._stop_event = Event()
        self._worker = Thread(target=self._worker_loop, name="tube-dock-worker", daemon=True)
        self._worker.start()

    def submit_download(self, url: str, preset: DownloadPreset) -> JobRecord:
        metadata = self.downloader.inspect(url)
        job = self.repository.create_job(url=url, preset=preset, metadata=metadata)

        try:
            self.queue.put_nowait(job.id)
        except Full as exc:
            self.repository.mark_failed(job.id, "The queue is full. Try again in a moment.", message="Queue full")
            raise RuntimeError("The download queue is full.") from exc

        return self.repository.get_job(job.id) or job

    def close(self) -> None:
        self._stop_event.set()
        self._worker.join(timeout=2)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                job_id = self.queue.get(timeout=0.5)
            except Empty:
                continue

            try:
                self._process_job(job_id)
            finally:
                self.queue.task_done()

    def _process_job(self, job_id: str) -> None:
        job = self.repository.get_job(job_id)
        if job is None:
            return

        self.repository.mark_running(job_id)

        last_emit = {"percent": -1.0, "stamp": 0.0}

        def progress_hook(payload: Mapping[str, Any]) -> None:
            status = payload.get("status")
            if status == "finished":
                self.repository.update_progress(job_id, 99.0, "Finalizing the video")
                return

            if status != "downloading":
                return

            total = payload.get("total_bytes") or payload.get("total_bytes_estimate")
            downloaded = payload.get("downloaded_bytes") or 0
            percent = (float(downloaded) / float(total) * 100.0) if total else None
            speed = payload.get("speed")
            eta = payload.get("eta")

            now = time.monotonic()
            if percent is not None and (percent - last_emit["percent"] < 1.0) and (now - last_emit["stamp"] < 1.5):
                return

            last_emit["percent"] = float(percent or 0.0)
            last_emit["stamp"] = now

            parts = []
            if percent is not None:
                parts.append(f"{percent:.1f}%")
            if speed:
                parts.append(f"{format_bytes(speed)}/s")
            if eta is not None:
                parts.append(f"ETA {format_duration(eta)}")
            self.repository.update_progress(job_id, percent, " · ".join(parts) or "Downloading")

        try:
            outcome: DownloadOutcome = self.downloader.download(
                url=job.url,
                preset_key=job.preset,
                output_dir=self.settings.downloads_dir,
                progress_hook=progress_hook,
            )
            self.repository.mark_completed(job_id, outcome.path)
        except Exception as exc:
            self.repository.mark_failed(job_id, str(exc))

