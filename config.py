from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    bot_token: str
    admin_id: int
    google_sheet_name: str
    google_credentials: Path
    db_path: Path
    reports_dir: Path
    timezone_name: str = "Europe/Kyiv"

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"Змінна {name} не задана у .env")
    return value


def _path_from_env(name: str, default: str) -> Path:
    raw_value = os.getenv(name, default).strip()
    path = Path(raw_value)
    if not path.is_absolute():
        path = BASE_DIR / path
    return path


def load_settings() -> Settings:
    admin_raw = _required("ADMIN_ID")
    try:
        admin_id = int(admin_raw)
    except ValueError as exc:
        raise RuntimeError("ADMIN_ID має бути числом Telegram ID") from exc

    settings = Settings(
        bot_token=_required("BOT_TOKEN"),
        admin_id=admin_id,
        google_sheet_name=os.getenv("GOOGLE_SHEET_NAME", "KPI").strip() or "KPI",
        google_credentials=_path_from_env("GOOGLE_CREDENTIALS", "google/credentials.json"),
        db_path=_path_from_env("DB_PATH", "data/database.db"),
        reports_dir=_path_from_env("REPORTS_DIR", "data/reports"),
        timezone_name=os.getenv("TIMEZONE", "Europe/Kyiv").strip() or "Europe/Kyiv",
    )

    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    return settings


settings = load_settings()
