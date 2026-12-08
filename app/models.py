"""Data model for shows."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

SP_TZ = timezone(timedelta(hours=-3))  # America/Sao_Paulo has no DST since 2019


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def default_end(start_at: str) -> str:
    """Fallback end time (start + 3h) when a provider has no end time."""
    dt = datetime.fromisoformat(start_at)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SP_TZ)
    return (dt + timedelta(hours=3)).isoformat()


@dataclass
class Show:
    """A single show occurrence as stored in the database."""

    id: str
    title: str
    artists: list[str] = field(default_factory=list)
    venue: str = ""
    city: str = "São Paulo"
    start_at: str = ""
    end_at: str | None = None
    timezone: str = "America/Sao_Paulo"
    ticket_url: str | None = None
    price: str | None = None
    source: str = ""
    source_url: str | None = None
    origin: str = "unknown"          # brazil | international | unknown
    origin_detail: str = ""          # brazil | korea | japan | english | other | ""
    genres: list[str] = field(default_factory=list)
    first_seen_at: str = ""
    last_seen_at: str = ""

    @property
    def primary_artist(self) -> str:
        return self.artists[0] if self.artists else self.title

    @property
    def artist_lineup(self) -> str:
        return ", ".join(self.artists) if self.artists else self.title

    def to_dict(self) -> dict:
        """JSON-friendly representation (used by /api/events and the portal)."""
        return {
            "id": self.id,
            "title": self.title,
            "artists": self.artists,
            "venue": self.venue,
            "city": self.city,
            "start_at": self.start_at,
            "end_at": self.end_at,
            "timezone": self.timezone,
            "ticket_url": self.ticket_url,
            "price": self.price,
            "source": self.source,
            "source_url": self.source_url,
            "origin": self.origin,
            "origin_detail": self.origin_detail,
            "genres": self.genres,
            "first_seen_at": self.first_seen_at,
            "last_seen_at": self.last_seen_at,
        }
