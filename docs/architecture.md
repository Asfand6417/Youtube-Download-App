# System Architecture

## Overview

TubeDock is designed as a compact monolith rather than a distributed system. That keeps the deployment simple and reduces memory pressure.

```mermaid
flowchart LR
  Browser["Browser UI"] -->|"HTML + JSON"| Web["FastAPI app"]
  Web -->|"job state"| DB[(SQLite)]
  Web -->|"queue download job"| Worker["Single worker thread"]
  Worker -->|"extract + download"| YTDLP["yt-dlp"]
  Worker -->|"write files"| Files[(Mounted volume)]
  Worker -->|"optional merge"| FFMPEG["ffmpeg"]
```

## Layers

### Presentation

- Jinja2 template renders the initial dashboard.
- Vanilla JavaScript handles metadata analysis, job submission, and polling.

### Application

- The download manager owns job creation, queueing, and status transitions.
- A single worker processes downloads sequentially to avoid resource spikes.

### Infrastructure

- yt-dlp extracts metadata and downloads media.
- SQLite stores job records and progress snapshots.
- The filesystem stores completed media files on a mounted volume.

## Request flow

1. User submits a YouTube URL in the browser.
2. FastAPI validates the input and asks yt-dlp to inspect the video.
3. The app shows metadata and available download presets.
4. When the user starts a download, the app writes a job row into SQLite and queues it.
5. The worker downloads the file, updates progress in SQLite, and stores the finished file on disk.
6. The browser polls for updates and exposes the download link when the job completes.

## Why this uses fewer resources

- No Redis, no database server, and no message broker.
- No Node.js frontend build step.
- No multi-worker Uvicorn setup.
- Sequential job processing prevents multiple heavy downloads from running at once.
- Default preset favors single-file MP4 downloads, which typically need less CPU than merge-heavy workflows.

