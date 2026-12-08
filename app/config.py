"""Central configuration, loaded from environment variables (see .env.example).

A local ``.env`` file (copied from ``.env.example``) is loaded automatically;
environment variables that are already set take precedence.
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # no-op when there is no .env; never overrides real env vars


class Settings:
    """Runtime settings. Everything can be overridden via environment variables."""

    def __init__(self) -> None:
        self.db_path: Path = Path(os.getenv("DB_PATH", "data/shows.db"))
        self.admin_token: str = os.getenv("ADMIN_TOKEN", "change-me")
        self.port: int = int(os.getenv("PORT", "8080"))

        # Source credentials
        self.sympla_token: str | None = os.getenv("SYMPLA_TOKEN") or None

        # Enrichment (MusicBrainz)
        self.musicbrainz_user_agent: str = os.getenv(
            "MUSICBRAINZ_USER_AGENT", "showscalendar/0.1 (personal calendar project)"
        )
        self.musicbrainz_rate_limit_s: float = float(
            os.getenv("MUSICBRAINZ_RATE_LIMIT_S", "1.2")
        )

        # Scraping behaviour
        self.lookahead_days: int = int(os.getenv("LOOKAHEAD_DAYS", "545"))
        self.http_timeout_s: float = float(os.getenv("HTTP_TIMEOUT_S", "20"))
        self.enabled_providers: str = os.getenv(
            "ENABLED_PROVIDERS",
            "sympla,eventim,tokio-marine,espaco-unimed,cine-joia,trinta-e",
        )

    @property
    def enabled_provider_names(self) -> list[str]:
        return [p.strip() for p in self.enabled_providers.split(",") if p.strip()]


settings = Settings()
