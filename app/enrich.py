"""Enrichment: MusicBrainz lookup for artist country + genres.

Resolution order per artist:
1. manual override table (fixed by a human through the admin API);
2. local cache (artist_meta table);
3. MusicBrainz artist search + ``inc=genres+tags`` lookup.

Only the *primary* artist of a show is resolved in v1 (keeps API usage low).
"""
from __future__ import annotations

import asyncio
import time

import httpx

from . import config
from .classify import bucketize_genres, classify_origin
from .db import Database
from .dedupe import normalize_name

MB_SEARCH = "https://musicbrainz.org/ws/2/artist/"
MB_LOOKUP = "https://musicbrainz.org/ws/2/artist/{mbid}"


class Enricher:
    def __init__(self, db: Database, client: httpx.AsyncClient) -> None:
        self.db = db
        self.client = client
        self._last_request = 0.0
        self._lock = asyncio.Lock()

    async def _throttle(self) -> None:
        """MusicBrainz asks for ~1 request/second; be a good citizen."""
        async with self._lock:
            wait = config.settings.musicbrainz_rate_limit_s - (
                time.monotonic() - self._last_request
            )
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def lookup_artist(self, artist: str) -> tuple[str | None, list[str]]:
        """Return (country_code, genre_buckets) for an artist."""
        normalized = normalize_name(artist)
        if not normalized:
            return None, []

        override = self.db.get_override(normalized)
        if override is not None:
            return override["country"], override["genres"]

        cached = self.db.get_artist_meta(normalized)
        if cached is not None:
            return cached["country"], cached["genres"]

        headers = {"User-Agent": config.settings.musicbrainz_user_agent}
        await self._throttle()
        try:
            resp = await self.client.get(
                MB_SEARCH,
                params={"query": f'artist:"{artist}"', "fmt": "json", "limit": 3},
                headers=headers,
                timeout=config.settings.http_timeout_s,
            )
            resp.raise_for_status()
        except httpx.HTTPError:
            return None, []

        artists = resp.json().get("artists", [])
        if not artists:
            self.db.set_artist_meta(normalized, None, [])
            return None, []

        best = artists[0]
        country = (best.get("country") or "").upper() or None
        mbid = best.get("id")
        genres: list[str] = []

        if mbid:
            await self._throttle()
            try:
                resp2 = await self.client.get(
                    MB_LOOKUP.format(mbid=mbid),
                    params={"inc": "genres+tags", "fmt": "json"},
                    headers=headers,
                    timeout=config.settings.http_timeout_s,
                )
                resp2.raise_for_status()
            except httpx.HTTPError:
                resp2 = None
            if resp2 is not None:
                data = resp2.json()
                raw = [g.get("name", "") for g in data.get("genres", [])]
                raw += [t.get("name", "") for t in data.get("tags", [])[:10]]
                genres = bucketize_genres(raw)

        self.db.set_artist_meta(normalized, country, genres)
        return country, genres

    async def enrich_show(self, show) -> None:
        """Fill show.origin / show.origin_detail / show.genres in place."""
        country, genres = await self.lookup_artist(show.primary_artist)
        show.origin, show.origin_detail = classify_origin(country)
        if genres:
            show.genres = genres
