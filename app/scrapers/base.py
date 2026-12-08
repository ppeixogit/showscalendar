"""Base classes and shared helpers for show providers."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import httpx
from bs4 import BeautifulSoup

from .. import config

SP_OFFSET = timedelta(hours=-3)  # America/Sao_Paulo (no DST since 2019)

# Brazilian dates, numeric: 7/12/2026, 07/12/2026, 07-12-2026
_DATE_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")

# Full month names for textual dates like "7 de dezembro de 2026", or without
# the year: "20 de dezembro, às 17h" (year is then inferred).
_MONTHS_PT = {
    "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4,
    "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9,
    "outubro": 10, "novembro": 11, "dezembro": 12,
}
_TEXT_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+de\s+(" + "|".join(_MONTHS_PT) + r")(?:\s+(?:de\s+)?(\d{4}))?\b",
    re.IGNORECASE,
)

# Abbreviated months: "13 dez", "dom 13 dez", optionally "13 dez 2026"
_MONTHS_ABBR_PT = {
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "maio": 5,
    "jun": 6, "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
}
_ABBR_DATE_RE = re.compile(
    r"\b(\d{1,2})\s+(" + "|".join(_MONTHS_ABBR_PT) + r")(?:\s+(\d{4}))?\b",
    re.IGNORECASE,
)

# Times: "20:00", "20h", "20h30", "às 17h"
_TIME_RE = re.compile(r"\b(\d{1,2})h(?:(\d{2}))?\b|\b(\d{1,2}):(\d{2})\b")


@dataclass
class ShowDraft:
    """A normalized candidate from one provider, before dedupe/enrichment."""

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


class BaseProvider(ABC):
    """One source of show information (ticket platform, venue, promoter)."""

    name: str = "base"
    enabled: bool = True

    @abstractmethod
    async def fetch(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        """Return candidate shows. Exceptions are caught by the registry."""


def parse_br_date(value: str) -> date | None:
    """Extract a date from text.

    Handles ``dd/mm/yyyy``, ``7 de dezembro de 2026`` and ``13 dez``.
    When the year is missing, the next occurrence of that day/month
    (today or later) is inferred.
    """
    text = value or ""
    day = month = year = None

    m = _DATE_RE.search(text)
    if m:
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = _TEXT_DATE_RE.search(text)
        if m:
            day = int(m.group(1))
            month = _MONTHS_PT[m.group(2).lower()]
            year = int(m.group(3)) if m.group(3) else None
        else:
            m = _ABBR_DATE_RE.search(text)
            if m:
                day = int(m.group(1))
                month = _MONTHS_ABBR_PT[m.group(2).lower()]
                year = int(m.group(3)) if m.group(3) else None

    if day is None or month is None:
        return None

    if year is None:
        today = date.today()
        candidate = date(today.year, month, day)
        if candidate < today:
            candidate = date(today.year + 1, month, day)
        return candidate

    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_br_datetime(value: str, *, time_str: str | None = None) -> str | None:
    """'28/02/2027' / '13 dez' / '20 de dezembro, às 17h'
    -> '2027-02-28T20:00:00-03:00' (defaults to 20:00 when only a date
    is published)."""
    d = parse_br_date(value)
    if d is None:
        return None
    hour, minute = 20, 0  # default when a venue publishes only the date
    m = _TIME_RE.search(time_str or value)
    if m:
        if m.group(3) is not None:  # HH:MM
            hour, minute = int(m.group(3)), int(m.group(4))
        elif m.group(2):  # HHhMM
            hour, minute = int(m.group(1)), int(m.group(2))
        else:  # HHh
            hour = int(m.group(1))
    offset = datetime.now(timezone(SP_OFFSET)).isoformat()[-6:]  # "-03:00"
    return f"{d.isoformat()}T{hour:02d}:{minute:02d}:00{offset}"


def iso_utc_to_sp(iso: str) -> str:
    """Convert a UTC ISO-8601 string to America/Sao_Paulo local ISO-8601."""
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone(SP_OFFSET)).isoformat()


def is_within_lookahead(iso: str) -> bool:
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return False
    limit = datetime.now().astimezone() + timedelta(days=config.settings.lookahead_days)
    return dt <= limit


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "")).strip()


def split_artists(title: str) -> list[str]:
    """Split 'A e B', 'A & B', 'A feat. B' lineups into artists (naive)."""
    parts = re.split(
        r"\s+(?:e|&|feat\.?|ft\.?|com|with|vs)\s+", title.strip(), flags=re.IGNORECASE
    )
    parts = [p.strip() for p in parts if p.strip()]
    return parts or [title.strip()]


async def fetch_soup(client: httpx.AsyncClient, url: str) -> BeautifulSoup | None:
    """Fetch a page as parsed HTML, or None on any failure."""
    try:
        resp = await client.get(
            url,
            timeout=config.settings.http_timeout_s,
            follow_redirects=True,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 showscalendar/0.1"
                ),
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
            },
        )
        resp.raise_for_status()
        return BeautifulSoup(resp.text, "lxml")
    except httpx.HTTPError:
        return None
