from __future__ import annotations

from pathlib import Path
import tempfile
import time
import unittest

from yt_downloader.config import Settings
from yt_downloader.downloader import DownloadOutcome
from yt_downloader.manager import JobManager
from yt_downloader.models import DownloadPreset, JobStatus, VideoMetadata
from yt_downloader.repository import JobRepository


class FakeDownloader:
    def __init__(self) -> None:
        self.inspect_calls: list[str] = []
        self.download_calls: list[tuple[str, DownloadPreset]] = []

    def inspect(self, url: str) -> VideoMetadata:
        self.inspect_calls.append(url)
        return VideoMetadata(
            title="Sample video",
            uploader="Demo Channel",
            duration=99,
            thumbnail="https://img.example/thumb.jpg",
            webpage_url=url,
        )

    def download(self, url: str, preset_key: DownloadPreset, output_dir: Path, progress_hook=None) -> DownloadOutcome:
        self.download_calls.append((url, preset_key))
        if progress_hook is not None:
            progress_hook({"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100, "speed": 25, "eta": 1})
            progress_hook({"status": "finished"})

        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / "sample.mp4"
        path.write_text("video", encoding="utf-8")
        return DownloadOutcome(path=path, source_url=url, title="Sample video", video_id="abc123")


class JobManagerTests(unittest.TestCase):
    def test_submit_download_processes_job(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            settings = Settings(
                app_name="TubeDock",
                data_dir=Path(tmp_dir),
                host="127.0.0.1",
                port=8000,
                max_queue_size=4,
            )
            settings.ensure_directories()

            repo = JobRepository(settings.db_path)
            repo.initialize()

            downloader = FakeDownloader()
            manager = JobManager(settings, repo, downloader)

            try:
                job = manager.submit_download("https://www.youtube.com/watch?v=abc123", DownloadPreset.fast_mp4)

                deadline = time.time() + 3
                current = None
                while time.time() < deadline:
                    current = repo.get_job(job.id)
                    if current is not None and current.status == JobStatus.completed:
                        break
                    time.sleep(0.05)

                self.assertIsNotNone(current)
                self.assertEqual(current.status, JobStatus.completed)
                self.assertEqual(current.output_name, "sample.mp4")
                self.assertGreaterEqual(current.progress or 0, 99.0)
                self.assertEqual(downloader.inspect_calls, ["https://www.youtube.com/watch?v=abc123"])
                self.assertEqual(len(downloader.download_calls), 1)
            finally:
                manager.close()


if __name__ == "__main__":
    unittest.main()

