"""Minimal RFC 5545 iCalendar generator (no external dependencies).

Feeds are consumed via "Add calendar by URL" in Google Calendar and
"Subscribe to calendar" in Apple Calendar — the same feed URL can be added
to as many calendars/apps as you like.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .classify import match_genres, match_origin
from .models import Show, default_end

CRLF = "\r\n"

_ORIGIN_LABELS = {
    "brazil": "Brazilian",
    "international": "International",
    "unknown": "Unknown origin",
    "korea": "Korean",
    "japan": "Japanese",
    "english": "English-speaking",
    "other": "Other international",
}


def _escape(text: str) -> str:
    text = re.sub(r"([\\;,])", r"\\\1", text)
    return re.sub(r"\r?\n", "\\n", text)


def _fold(line: str) -> str:
    """Fold content lines to at most 75 octets (RFC 5545 section 3.1)."""
    encoded = line.encode("utf-8")
    if len(encoded) <= 75:
        return line
    parts: list[str] = []
    while len(encoded) > 75:
        cut = 74
        while cut > 0 and encoded[cut:cut + 1] != b" ":
            cut -= 1
        if cut == 0:
            cut = 74
        parts.append(encoded[:cut + 1].decode("utf-8"))
        encoded = b" " + encoded[cut + 1:]
    parts.append(encoded.decode("utf-8"))
    return CRLF.join(parts)


def _to_utc(iso: str) -> str:
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=-3)))
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _dtstamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _vevent(show: Show) -> list[str]:
    end = show.end_at or default_end(show.start_at)
    summary = f"{show.artist_lineup} @ {show.venue}" if show.venue else show.artist_lineup
    location = f"{show.venue}, {show.city}, SP, Brasil" if show.venue else show.city

    description_parts: list[str] = []
    if show.ticket_url:
        description_parts.append(f"Tickets: {show.ticket_url}")
    if show.price:
        description_parts.append(f"Price: {show.price}")
    description_parts.append(
        f"Source: {show.source} ({show.source_url})"
        if show.source_url
        else f"Source: {show.source}"
    )

    lines = [
        "BEGIN:VEVENT",
        f"UID:showscalendar-{show.id}",
        f"DTSTAMP:{_dtstamp()}",
        f"DTSTART:{_to_utc(show.start_at)}",
        f"DTEND:{_to_utc(end)}",
        f"SUMMARY:{_escape(summary)}",
        f"LOCATION:{_escape(location)}",
        f"DESCRIPTION:{_escape('\\n'.join(description_parts))}",
    ]
    if show.ticket_url:
        lines.append(f"URL:{_escape(show.ticket_url)}")
    if show.genres:
        lines.append(f"CATEGORIES:{_escape(', '.join(show.genres))}")
    lines.append(f"X-SHOWSCALENDAR-ORIGIN:{_escape(show.origin_detail or show.origin)}")
    lines.append("END:VEVENT")
    return lines


def feed_name(origin_filters: list[str], genre_filters: list[str]) -> str:
    """Human-readable calendar name that reflects the active filters."""
    parts = ["Showscalendar — São Paulo"]
    if origin_filters:
        parts.append(" · ".join(_ORIGIN_LABELS.get(f, f) for f in origin_filters))
    if genre_filters:
        parts.append(" · ".join(genre_filters))
    return " / ".join(parts)


def filter_shows(
    events: list[Show],
    origin_filters: list[str],
    genre_filters: list[str],
) -> list[Show]:
    """Apply origin (AND) and genre (OR) filters to a list of shows."""
    return [
        show
        for show in events
        if match_origin(show.origin, show.origin_detail, origin_filters)
        and match_genres(show.genres, genre_filters)
    ]


def build_ics(
    events: list[Show],
    *,
    calendar_name: str = "Showscalendar",
    origin_filters: list[str] | None = None,
    genre_filters: list[str] | None = None,
) -> str:
    """Render an .ics calendar document for the given events."""
    origin_filters = origin_filters or []
    genre_filters = genre_filters or []

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Showscalendar//Sao Paulo shows//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_escape(calendar_name)}",
        "X-WR-TIMEZONE:America/Sao_Paulo",
        "REFRESH-INTERVAL;VALUE=DURATION:PT15M",
    ]
    for show in filter_shows(events, origin_filters, genre_filters):
        lines.extend(_vevent(show))
    lines.append("END:VCALENDAR")
    return CRLF.join(_fold(line) for line in lines) + CRLF
