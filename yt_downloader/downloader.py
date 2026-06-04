from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import yt_dlp
from yt_dlp.utils import DownloadError

from .models import DownloadPreset, PresetResponse, VideoMetadata


ProgressHook = Callable[[Mapping[str, Any]], None]


@dataclass(frozen=True, slots=True)
class PresetDefinition:
    key: DownloadPreset
    label: str
    description: str
    format_expression: str
    merge_output_format: str | None = None
    default: bool = False

    def as_response(self) -> PresetResponse:
        return PresetResponse(
            key=self.key,
            label=self.label,
            description=self.description,
            format_expression=self.format_expression,
            merge_output_format=self.merge_output_format,
            default=self.default,
        )


@dataclass(slots=True)
class DownloadOutcome:
    path: Path
    source_url: str
    title: str
    video_id: str


DEFAULT_PRESETS: tuple[PresetDefinition, ...] = (
    PresetDefinition(
        key=DownloadPreset.fast_mp4,
        label="Fast MP4",
        description="Single-file MP4 download with the lowest CPU overhead.",
        format_expression="best[ext=mp4]/best",
        merge_output_format=None,
        default=True,
    ),
    PresetDefinition(
        key=DownloadPreset.best_quality,
        label="Best quality",
        description="Highest quality streams with MP4 merge when needed.",
        format_expression="bv*+ba/b",
        merge_output_format="mp4",
        default=False,
    ),
)


class YouTubeDownloader:
    def __init__(self, presets: tuple[PresetDefinition, ...] = DEFAULT_PRESETS) -> None:
        self._presets = presets

    def presets(self) -> list[PresetResponse]:
        return [preset.as_response() for preset in self._presets]

    def preset_for(self, key: DownloadPreset) -> PresetDefinition:
        for preset in self._presets:
            if preset.key == key:
                return preset
        raise ValueError(f"Unknown preset: {key}")

    def inspect(self, url: str) -> VideoMetadata:
        options = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "noplaylist": True,
            "cachedir": False,
            "retries": 2,
            "socket_timeout": 20,
        }

        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=False)
        except DownloadError as exc:
            raise ValueError(self._friendly_error(str(exc))) from exc
        except Exception as exc:
            raise ValueError(self._friendly_error(str(exc))) from exc

        if not info:
            raise ValueError("yt-dlp could not extract metadata for that URL.")

        if info.get("webpage_url") is None:
            info = {**info, "webpage_url": url}

        return VideoMetadata.from_ydl_info(info)

    def download(self, url: str, preset_key: DownloadPreset, output_dir: Path, progress_hook: ProgressHook | None = None) -> DownloadOutcome:
        preset = self.preset_for(preset_key)
        output_dir.mkdir(parents=True, exist_ok=True)

        options = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "cachedir": False,
            "retries": 2,
            "socket_timeout": 20,
            "restrictfilenames": True,
            "paths": {"home": str(output_dir)},
            "outtmpl": str(output_dir / "%(title).80s-%(id)s.%(ext)s"),
            "format": preset.format_expression,
            "merge_output_format": preset.merge_output_format,
            "progress_hooks": [progress_hook] if progress_hook else [],
        }

        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    raise ValueError("Download returned no info payload.")

                candidate = Path(ydl.prepare_filename(info))
                if preset.merge_output_format:
                    merged = candidate.with_suffix(f".{preset.merge_output_format}")
                    if merged.exists():
                        candidate = merged

                if not candidate.exists():
                    fallback = candidate.with_suffix(candidate.suffix or ".mp4")
                    if fallback.exists():
                        candidate = fallback

                if not candidate.exists():
                    raise FileNotFoundError("yt-dlp finished, but the output file was not found.")

                return DownloadOutcome(
                    path=candidate,
                    source_url=str(info.get("webpage_url") or url),
                    title=str(info.get("title") or candidate.stem),
                    video_id=str(info.get("id") or candidate.stem),
                )
        except DownloadError as exc:
            raise ValueError(self._friendly_error(str(exc))) from exc
        except Exception as exc:
            raise ValueError(self._friendly_error(str(exc))) from exc

    @staticmethod
    def _friendly_error(message: str) -> str:
        lowered = message.lower()
        if "unsupported url" in lowered:
            return "That URL is not supported by yt-dlp."
        if "login required" in lowered:
            return "This video requires login or age verification."
        if "private" in lowered:
            return "This video appears to be private."
        return message.strip()
