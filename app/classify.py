"""Classify shows by origin (artist country) and by curated genre buckets.

Origin filters
--------------
* ``brazil``        -> shows by Brazilian artists
* ``international`` -> shows by non-Brazilian artists
* ``korea``         -> subfilter: artists from South Korea
* ``japan``         -> subfilter: artists from Japan
* ``english``       -> subfilter: artists from English-speaking countries
* ``other``         -> subfilter: international artists outside the groups above
* ``unknown``       -> shows whose origin could not be determined yet
"""
from __future__ import annotations

from typing import Iterable

_ENGLISH_SPEAKING = {
    "US", "GB", "UK", "CA", "AU", "NZ", "IE", "ZA", "JM", "TT", "BS",
}

VALID_ORIGIN_FILTERS = {
    "brazil", "international", "unknown", "korea", "japan", "english", "other",
}


def classify_origin(country_code: str | None) -> tuple[str, str]:
    """Return ``(origin, origin_detail)`` for an ISO-3166 alpha-2 code."""
    if not country_code:
        return "unknown", ""
    code = country_code.strip().upper()
    if code == "BR":
        return "brazil", "brazil"
    if code == "KR":
        return "international", "korea"
    if code == "JP":
        return "international", "japan"
    if code in _ENGLISH_SPEAKING:
        return "international", "english"
    return "international", "other"


def match_origin(origin: str, detail: str, filters: Iterable[str]) -> bool:
    """True when the show matches *all* requested origin filters (usually one).

    ``korea``/``japan``/``english``/``other`` match on the subfilter detail,
    ``brazil``/``international``/``unknown`` match on the top-level origin.
    """
    requested = [f.strip().lower() for f in filters if f and f.strip()]
    if not requested:
        return True
    for value in requested:
        if value in ("brazil", "international", "unknown"):
            if origin != value:
                return False
        elif value in ("korea", "japan", "english", "other"):
            if detail != value:
                return False
        else:
            return False  # unknown filter value -> nothing matches
    return True


# ---------------------------------------------------------------------------
# Genre buckets: curated keywords that map raw tags (MusicBrainz/Last.fm)
# onto stable calendar-friendly categories.
# ---------------------------------------------------------------------------

GENRE_BUCKETS: dict[str, set[str]] = {
    "k-pop": {"k-pop", "kpop", "k pop", "korean pop"},
    "j-pop": {"j-pop", "jpop", "j pop", "japanese pop", "j-rock", "jrock"},
    "rock": {
        "rock", "hard rock", "classic rock", "alternative rock", "indie rock",
        "punk", "punk rock", "post-punk", "grunge", "garage rock",
        "psychedelic rock", "progressive rock", "pop rock", "rock and roll",
        "rockabilly", "emo", "post-hardcore",
    },
    "metal": {
        "metal", "heavy metal", "thrash metal", "death metal", "black metal",
        "progressive metal", "power metal", "metalcore", "nu metal",
        "doom metal", "deathcore",
    },
    "pop": {
        "pop", "dance-pop", "synth-pop", "synthpop", "electropop",
        "indie pop", "art pop", "bubblegum pop", "latin pop",
    },
    "mpb": {"mpb", "música popular brasileira", "musica popular brasileira"},
    "samba": {"samba", "pagode", "samba-rock", "samba rock", "partido alto"},
    "sertanejo": {
        "sertanejo", "sertanejo universitário", "sertanejo universitario",
        "sertanejo raiz",
    },
    "funk": {
        "funk carioca", "baile funk", "funk brasileiro", "funk br",
        "funk 150 bpm",
    },
    "rap": {
        "rap", "hip hop", "hip-hop", "trap", "trap brasileiro", "grime",
        "drill", "boombap",
    },
    "eletronica": {
        "electronic", "electronic music", "edm", "house", "deep house",
        "techno", "drum and bass", "drum & bass", "trance", "electro",
        "bass music", "dubstep", "psytrance",
    },
    "jazz": {
        "jazz", "bossa nova", "bebop", "jazz fusion", "fusion",
        "smooth jazz", "big band", "swing",
    },
    "forro": {"forró", "forro", "xote", "baião", "baiao", "pé de serra"},
    "gospel": {"gospel", "worship", "christian", "cristã", "crista", "adoracao"},
    "classical": {
        "classical", "erudito", "erudita", "orchestral", "opera", "ópera",
        "chamber music", "symphonic",
    },
}


def bucketize_genres(tags: Iterable[str]) -> list[str]:
    """Map raw genre tags onto bucket names (deduplicated, original order)."""
    buckets: list[str] = []
    for raw in tags:
        tag = (raw or "").strip().lower()
        if not tag:
            continue
        for bucket, keywords in GENRE_BUCKETS.items():
            if bucket in buckets:
                continue
            if tag in keywords or any(kw in tag for kw in keywords if len(kw) > 4):
                buckets.append(bucket)
                break
    return buckets


def match_genres(genres: Iterable[str], filters: Iterable[str]) -> bool:
    """True when the show has *any* of the requested genre buckets (OR)."""
    requested = [f.strip().lower() for f in filters if f and f.strip()]
    if not requested:
        return True
    show_genres = {g.strip().lower() for g in genres}
    return bool(show_genres.intersection(requested))
