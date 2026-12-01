from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    PORT: int = 8000
    HOST: str = "127.0.0.1"
    ENV: str = "development"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_TEMPERATURE: float = 0.1

    MAX_CSV_SIZE_BYTES: int = 5 * 1024 * 1024  # 5 MB strict limit
    ALLOWED_UPLOAD_DIRS: str = ""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_allowed_upload_dirs(self) -> List[Path]:
        """Return resolved list of authorized directories for CSV file reads."""
        dirs: List[Path] = [
            (REPO_ROOT / "backend" / "uploads" / "temp").resolve(),
            (REPO_ROOT / "sample-data").resolve(),
            (BASE_DIR / "temp").resolve(),
        ]

        # Support sibling worktree layout during parallel branch execution
        parent_dir = REPO_ROOT.parent
        for sibling_name in ("AUTOFLOW_AI", "AUTOFLOW_AI-backend"):
            sibling = parent_dir / sibling_name
            if sibling.exists():
                dirs.append((sibling / "backend" / "uploads" / "temp").resolve())
                dirs.append((sibling / "sample-data").resolve())

        if self.ALLOWED_UPLOAD_DIRS.strip():
            for raw in self.ALLOWED_UPLOAD_DIRS.split(","):
                cleaned = raw.strip()
                if cleaned:
                    dirs.append(Path(cleaned).resolve())

        # Deduplicate preserving order
        seen = set()
        unique_dirs: List[Path] = []
        for d in dirs:
            if d not in seen:
                seen.add(d)
                unique_dirs.append(d)
        return unique_dirs

    @property
    def is_gemini_configured(self) -> bool:
        key = (self.GEMINI_API_KEY or "").strip()
        return bool(key) and key != "your_gemini_api_key_here"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
