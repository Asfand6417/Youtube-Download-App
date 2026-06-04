# TubeDock

A lightweight YouTube downloader built with FastAPI, yt-dlp, SQLite, and a single in-process worker.

## What it does

- Paste a YouTube URL and inspect its metadata.
- Queue a download without blocking the web UI.
- Keep the footprint small by using one container, one worker, and SQLite instead of Redis or a separate queue service.
- Serve completed files back through the app.

## Live showcase

This repository is also prepared for GitHub Pages with a polished static landing page under `docs/`.
That Pages site is meant for a professional product showcase and UI preview, while the actual downloader
runtime still runs in Docker or on a server.

## Why this architecture

The project is intentionally small:

- **Web layer**: FastAPI + Jinja2 + a little vanilla JavaScript.
- **Application layer**: a download manager that owns the queue and job lifecycle.
- **Infrastructure layer**: yt-dlp for extraction and download, SQLite for job state, local disk for files.
- **Runtime**: a single container with one Uvicorn process and one worker thread.

That keeps RAM, CPU, and operational complexity low while still leaving room to grow later.

## Run locally

1. Install the Python dependencies.
2. Start the app.

```bash
python3 -m pip install -r requirements.txt
uvicorn main:app --reload
```

Then open `http://127.0.0.1:8000`.

## Run with Docker

```bash
docker compose up --build
```

## Environment variables

- `APP_NAME`: UI title shown in the browser.
- `APP_DATA_DIR`: Directory for SQLite and downloads. Defaults to `./data` locally and `/data` in Docker.
- `MAX_QUEUE_SIZE`: Maximum queued jobs before the app returns `503`.
- `HOST`: Uvicorn bind host.
- `PORT`: Uvicorn bind port.

## Resource-saving choices

- Single Uvicorn process.
- One background worker thread.
- SQLite instead of a database server.
- Fast MP4 preset as the default download mode.
- No frontend build step.

## Architecture

See [docs/architecture.md](docs/architecture.md) for the system diagram and request flow.

## GitHub Pages

The repository root now includes an `index.html` that forwards visitors to the polished showcase, so GitHub
Pages will no longer fall back to the README. If you point Pages at the `docs/` directory, the same
showcase is available directly there too.
