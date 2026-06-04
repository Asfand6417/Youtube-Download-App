from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import Settings
from .downloader import YouTubeDownloader
from .manager import JobManager
from .models import AnalyzeRequest, DownloadRequest, JobResponse
from .repository import JobRepository


BASE_DIR = Path(__file__).resolve().parent
TEMPLATES = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title=settings.app_name, version="0.1.0")
    app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
    app.state.settings = settings

    @app.on_event("startup")
    def on_startup() -> None:
        settings.ensure_directories()
        repository = JobRepository(settings.db_path)
        repository.initialize()
        downloader = YouTubeDownloader()
        manager = JobManager(settings, repository, downloader)

        app.state.settings = settings
        app.state.repository = repository
        app.state.downloader = downloader
        app.state.manager = manager

    @app.on_event("shutdown")
    def on_shutdown() -> None:
        manager: JobManager | None = getattr(app.state, "manager", None)
        if manager is not None:
            manager.close()

    @app.get("/", response_class=HTMLResponse)
    def homepage(request: Request) -> HTMLResponse:
        repository: JobRepository = request.app.state.repository
        downloader: YouTubeDownloader = request.app.state.downloader
        jobs = [job.to_response() for job in repository.list_jobs(limit=12)]
        return TEMPLATES.TemplateResponse(
            request,
            "index.html",
            {
                "app_name": settings.app_name,
                "jobs": jobs,
                "presets": downloader.presets(),
            },
        )

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/presets")
    def presets(request: Request) -> dict[str, object]:
        downloader: YouTubeDownloader = request.app.state.downloader
        return {"presets": [preset.model_dump() for preset in downloader.presets()]}

    @app.post("/api/analyze")
    def analyze(request: Request, payload: AnalyzeRequest) -> dict[str, object]:
        downloader: YouTubeDownloader = request.app.state.downloader
        try:
            metadata = downloader.inspect(str(payload.url))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return metadata.model_dump(mode="json")

    @app.post("/api/download", response_model=JobResponse, status_code=202)
    def start_download(request: Request, payload: DownloadRequest) -> JobResponse:
        manager: JobManager = request.app.state.manager
        try:
            job = manager.submit_download(str(payload.url), payload.preset)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return job.to_response()

    @app.get("/api/jobs")
    def list_jobs(request: Request) -> dict[str, object]:
        repository: JobRepository = request.app.state.repository
        jobs = [job.to_response().model_dump(mode="json") for job in repository.list_jobs(limit=30)]
        return {"jobs": jobs}

    @app.get("/api/jobs/{job_id}", response_model=JobResponse)
    def get_job(request: Request, job_id: str) -> JobResponse:
        repository: JobRepository = request.app.state.repository
        job = repository.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        return job.to_response()

    @app.get("/api/jobs/{job_id}/file")
    def download_file(request: Request, job_id: str) -> FileResponse:
        repository: JobRepository = request.app.state.repository
        job = repository.get_job(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found.")
        if job.output_path is None:
            raise HTTPException(status_code=409, detail="The job has not completed yet.")

        path = Path(job.output_path)
        if not path.exists():
            raise HTTPException(status_code=404, detail="The finished file is missing.")

        return FileResponse(path=path, filename=job.output_name or path.name)

    return app
