"""Application configuration loaded from environment / .env file."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = REPO_ROOT / "data"


class Settings(BaseSettings):
    """Global application settings. Values come from env or .env file."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- DB --------------------------------------------------------------
    database_url: str = Field(
        default=f"sqlite:///{DEFAULT_DATA_DIR / 'afp.db'}",
        alias="AFP_DATABASE_URL",
    )

    # --- Backend HTTP ----------------------------------------------------
    backend_host: str = Field(default="127.0.0.1", alias="AFP_BACKEND_HOST")
    backend_port: int = Field(default=8765, alias="AFP_BACKEND_PORT")

    # --- AI --------------------------------------------------------------
    ai_provider: Literal["gemini", "openai", "deepseek", "stub"] = Field(
        default="stub", alias="AFP_AI_PROVIDER"
    )
    gemini_api_key: str | None = Field(default=None, alias="GEMINI_API_KEY")
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    deepseek_api_key: str | None = Field(default=None, alias="DEEPSEEK_API_KEY")

    # --- Telegram --------------------------------------------------------
    telegram_bot_token: str | None = Field(default=None, alias="TELEGRAM_BOT_TOKEN")

    # --- Scrapers --------------------------------------------------------
    sofascore_base: str = Field(
        default="https://api.sofascore.com/api/v1", alias="AFP_SOFASCORE_BASE"
    )
    scraper_user_agent: str = Field(
        default=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0 Safari/537.36 AFP/0.1"
        ),
        alias="AFP_SCRAPER_USER_AGENT",
    )
    live_poll_interval_sec: int = Field(default=20, alias="AFP_LIVE_POLL_INTERVAL_SEC")
    live_poll_jitter_sec: int = Field(default=5, alias="AFP_LIVE_POLL_JITTER_SEC")

    # Live provider chain (priority order). Comma-separated.
    # Supported keys: fotmob, sofascore, flashscore, api_football
    live_providers: str = Field(
        default="fotmob,sofascore,flashscore,api_football",
        alias="AFP_LIVE_PROVIDERS",
    )
    # HTTP backend used by every provider. One of:
    #   httpx | cloudscraper | playwright | selenium
    live_fetcher: str = Field(default="httpx", alias="AFP_LIVE_FETCHER")
    # Optional HTTP proxy (e.g. http://user:pass@host:port) shared by all
    # provider fetchers.
    live_proxy_url: str | None = Field(default=None, alias="AFP_LIVE_PROXY_URL")

    # TTL caches (seconds). Keep small so the UI feels live but big enough
    # to coalesce concurrent requests from polls + UI refresh.
    live_list_cache_ttl: float = Field(default=20.0, alias="AFP_LIVE_LIST_CACHE_TTL")
    live_snapshot_cache_ttl: float = Field(default=10.0, alias="AFP_LIVE_SNAPSHOT_CACHE_TTL")

    # API-Football paid API
    api_football_key: str | None = Field(default=None, alias="API_FOOTBALL_KEY")

    soccerdata_dir: str = Field(
        default=str(REPO_ROOT / "soccerdata_cache"), alias="SOCCERDATA_DIR"
    )

    @property
    def live_provider_priority(self) -> list[str]:
        return [p.strip().lower() for p in self.live_providers.split(",") if p.strip()]

    # --- Signals --------------------------------------------------------
    min_signal_confidence: int = Field(default=60, alias="AFP_MIN_SIGNAL_CONFIDENCE")

    # --- Logging --------------------------------------------------------
    log_level: str = Field(default="INFO", alias="AFP_LOG_LEVEL")

    @property
    def data_dir(self) -> Path:
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        return DEFAULT_DATA_DIR


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return cached settings instance."""

    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reload_settings() -> Settings:
    """Reload settings from environment (useful after Settings UI updates env)."""

    global _settings
    _settings = Settings()
    return _settings
