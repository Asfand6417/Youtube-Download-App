from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from yt_downloader.models import DownloadPreset, JobStatus, VideoMetadata
from yt_downloader.repository import JobRepository


class JobRepositoryTests(unittest.TestCase):
    def test_job_lifecycle_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            db_path = Path(tmp_dir) / "jobs.sqlite3"
            repo = JobRepository(db_path)
            repo.initialize()

            metadata = VideoMetadata(
                title="Demo clip",
                uploader="Example Channel",
                duration=125,
                thumbnail="https://img.example/thumb.jpg",
                webpage_url="https://www.youtube.com/watch?v=abc123",
            )

            job = repo.create_job(url=metadata.webpage_url, preset=DownloadPreset.fast_mp4, metadata=metadata)
            self.assertEqual(job.status, JobStatus.queued)

            repo.mark_running(job.id)
            running = repo.get_job(job.id)
            self.assertIsNotNone(running)
            self.assertEqual(running.status, JobStatus.downloading)

            repo.mark_completed(job.id, Path(tmp_dir) / "demo.mp4")
            completed = repo.get_job(job.id)
            self.assertIsNotNone(completed)
            self.assertEqual(completed.status, JobStatus.completed)
            self.assertEqual(completed.output_name, "demo.mp4")

            response = completed.to_response()
            self.assertEqual(response.download_url, f"/api/jobs/{job.id}/file")
            self.assertIsNotNone(response.metadata)
            self.assertEqual(response.metadata.title, "Demo clip")


if __name__ == "__main__":
    unittest.main()

