from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Mapping

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class JobStatus(str, Enum):
    queued = "queued"
    downloading = "downloading"
    completed = "completed"
    failed = "failed"


class DownloadPreset(str, Enum):
    fast_mp4 = "fast_mp4"
    best_quality = "best_quality"


class VideoFormat(BaseModel):
    format_id: str
    ext: str | None = None
    resolution: str | None = None
    width: int | None = None
    height: int | None = None
    fps: int | None = None
    filesize: int | None = None
    tbr: float | None = None
    note: str | None = None

    model_config = ConfigDict(extra="ignore")


class VideoMetadata(BaseModel):
    title: str
    uploader: str | None = None
    uploader_url: str | None = None
    duration: int | None = None
    thumbnail: str | None = None
    webpage_url: str
    view_count: int | None = None
    is_live: bool = False
    formats: list[VideoFormat] = Field(default_factory=list)

    model_config = ConfigDict(extra="ignore")

    @classmethod
    def from_ydl_info(cls, info: Mapping[str, Any]) -> "VideoMetadata":
        raw_formats = list(info.get("formats") or [])
        formats: list[VideoFormat] = []

        for fmt in raw_formats:
            format_id = fmt.get("format_id")
            if not format_id:
                continue
            if fmt.get("vcodec") == "none":
                continue

            height = fmt.get("height")
            width = fmt.get("width")
            resolution = fmt.get("resolution")
            if not resolution and height:
                resolution = f"{height}p"

            filesize = fmt.get("filesize") or fmt.get("filesize_approx")

            formats.append(
                VideoFormat(
                    format_id=str(format_id),
                    ext=fmt.get("ext"),
                    resolution=resolution,
                    width=int(width) if width else None,
                    height=int(height) if height else None,
                    fps=int(fmt["fps"]) if fmt.get("fps") else None,
                    filesize=int(filesize) if filesize else None,
                    tbr=float(fmt["tbr"]) if fmt.get("tbr") else None,
                    note=fmt.get("format_note"),
                )
            )

        formats.sort(key=lambda item: ((item.height or 0), (item.tbr or 0.0)), reverse=True)

        duration = info.get("duration")
        return cls(
            title=str(info.get("title") or "Untitled video"),
            uploader=info.get("uploader"),
            uploader_url=info.get("uploader_url"),
            duration=int(duration) if duration is not None else None,
            thumbnail=info.get("thumbnail"),
            webpage_url=str(info.get("webpage_url") or info.get("original_url") or ""),
            view_count=int(info["view_count"]) if info.get("view_count") else None,
            is_live=bool(info.get("is_live", False)),
            formats=formats,
        )


class AnalyzeRequest(BaseModel):
    url: HttpUrl


class DownloadRequest(BaseModel):
    url: HttpUrl
    preset: DownloadPreset = DownloadPreset.fast_mp4


class PresetResponse(BaseModel):
    key: DownloadPreset
    label: str
    description: str
    format_expression: str
    merge_output_format: str | None = None
    default: bool = False


class JobResponse(BaseModel):
    id: str
    url: str
    preset: DownloadPreset
    status: JobStatus
    progress: float | None = None
    message: str | None = None
    title: str | None = None
    uploader: str | None = None
    thumbnail: str | None = None
    duration: int | None = None
    output_name: str | None = None
    error: str | None = None
    metadata: VideoMetadata | None = None
    created_at: datetime
    updated_at: datetime
    download_url: str | None = None


@dataclass(slots=True)
class JobRecord:
    id: str
    url: str
    preset: DownloadPreset
    status: JobStatus
    progress: float | None
    message: str | None
    title: str | None
    uploader: str | None
    thumbnail: str | None
    duration: int | None
    output_path: str | None
    output_name: str | None
    error: str | None
    metadata_json: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "JobRecord":
        return cls(
            id=str(row["id"]),
            url=str(row["url"]),
            preset=DownloadPreset(row["preset"]),
            status=JobStatus(row["status"]),
            progress=float(row["progress"]) if row["progress"] is not None else None,
            message=row["message"],
            title=row["title"],
            uploader=row["uploader"],
            thumbnail=row["thumbnail"],
            duration=int(row["duration"]) if row["duration"] is not None else None,
            output_path=row["output_path"],
            output_name=row["output_name"],
            error=row["error"],
            metadata_json=row["metadata_json"],
            created_at=datetime.fromisoformat(str(row["created_at"])),
            updated_at=datetime.fromisoformat(str(row["updated_at"])),
        )

    @property
    def metadata(self) -> VideoMetadata | None:
        if not self.metadata_json:
            return None
        try:
            return VideoMetadata.model_validate_json(self.metadata_json)
        except Exception:
            return None

    def to_response(self) -> JobResponse:
        metadata = self.metadata
        output_name = self.output_name or (Path(self.output_path).name if self.output_path else None)
        return JobResponse(
            id=self.id,
            url=self.url,
            preset=self.preset,
            status=self.status,
            progress=self.progress,
            message=self.message,
            title=self.title or (metadata.title if metadata else None),
            uploader=self.uploader or (metadata.uploader if metadata else None),
            thumbnail=self.thumbnail or (metadata.thumbnail if metadata else None),
            duration=self.duration or (metadata.duration if metadata else None),
            output_name=output_name,
            error=self.error,
            metadata=metadata,
            created_at=self.created_at,
            updated_at=self.updated_at,
            download_url=f"/api/jobs/{self.id}/file" if self.status == JobStatus.completed and self.output_path else None,
        )
