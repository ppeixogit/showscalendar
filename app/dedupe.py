"""Deduplication helpers: name normalization and stable event fingerprints."""
from __future__ import annotations

import hashlib
import re
import unicodedata

_STOP_PREFIXES = ("the ", "los ", "las ", "les ", "os ", "as ", "a ")


def normalize_name(value: str) -> str:
    """Lowercase, strip accents and punctuation, collapse whitespace, drop
    leading articles ("The", "Os", ...) so the same artist matches across
    sources that format names differently."""
    if not value:
        return ""
    text = unicodedata.normalize("NFKD", value)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    for prefix in _STOP_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
            break
    return text


def fingerprint(primary_artist: str, venue: str, start_at_iso: str) -> str:
    """Stable id for the same show seen by different sources.

    Uses only the *date* part of ``start_at``, so two sources agreeing on
    artist + venue + day are treated as the same show even when one of them
    is missing the exact time. The venue falls back to the event title when
    unknown, which still separates different shows on the same day.
    """
    date_part = start_at_iso[:10]
    key = f"{normalize_name(primary_artist)}|{normalize_name(venue)}|{date_part}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
