from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import os


@dataclass(frozen=True, slots=True)
class Settings:
    app_name: str
    data_dir: Path
    host: str
    port: int
    max_queue_size: int

    @property
    def db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def downloads_dir(self) -> Path:
        return self.data_dir / "downloads"

    def ensure_directories(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.downloads_dir.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_env(cls) -> "Settings":
        base_dir = os.getenv("APP_DATA_DIR") or os.getenv("YT_DOWNLOADER_DATA_DIR") or "data"
        return cls(
            app_name=os.getenv("APP_NAME", "TubeDock"),
            data_dir=Path(base_dir).expanduser().resolve(),
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8000")),
            max_queue_size=int(os.getenv("MAX_QUEUE_SIZE", "25")),
        )

