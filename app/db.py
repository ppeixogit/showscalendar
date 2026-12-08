"""SQLite persistence layer (single-file database, zero external services)."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .models import Show, utcnow_iso

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    artists TEXT NOT NULL DEFAULT '[]',
    venue TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT 'São Paulo',
    start_at TEXT NOT NULL,
    end_at TEXT,
    timezone TEXT NOT NULL DEFAULT 'America/Sao_Paulo',
    ticket_url TEXT,
    price TEXT,
    source TEXT NOT NULL DEFAULT '',
    source_url TEXT,
    origin TEXT NOT NULL DEFAULT 'unknown',
    origin_detail TEXT NOT NULL DEFAULT '',
    genres TEXT NOT NULL DEFAULT '[]',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_at);

CREATE TABLE IF NOT EXISTS artist_meta (
    name TEXT PRIMARY KEY,
    country TEXT,
    genres TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS overrides (
    name TEXT PRIMARY KEY,
    country TEXT,
    genres TEXT NOT NULL DEFAULT '[]'
);
"""


def _row_to_show(row: sqlite3.Row) -> Show:
    return Show(
        id=row["id"],
        title=row["title"],
        artists=json.loads(row["artists"] or "[]"),
        venue=row["venue"],
        city=row["city"],
        start_at=row["start_at"],
        end_at=row["end_at"],
        timezone=row["timezone"],
        ticket_url=row["ticket_url"],
        price=row["price"],
        source=row["source"],
        source_url=row["source_url"],
        origin=row["origin"],
        origin_detail=row["origin_detail"],
        genres=json.loads(row["genres"] or "[]"),
        first_seen_at=row["first_seen_at"],
        last_seen_at=row["last_seen_at"],
    )


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(_SCHEMA)
            self._conn.commit()

    # ------------------------------------------------------------------ shows

    def upsert_show(self, show: Show) -> bool:
        """Insert a new show or refresh an existing one. Returns True if new."""
        with self._lock:
            row = self._conn.execute(
                "SELECT id FROM events WHERE id = ?", (show.id,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO events (
                        id, title, artists, venue, city, start_at, end_at, timezone,
                        ticket_url, price, source, source_url, origin, origin_detail,
                        genres, first_seen_at, last_seen_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        show.id, show.title, json.dumps(show.artists), show.venue,
                        show.city, show.start_at, show.end_at, show.timezone,
                        show.ticket_url, show.price, show.source, show.source_url,
                        show.origin, show.origin_detail, json.dumps(show.genres),
                        show.first_seen_at, show.last_seen_at,
                    ),
                )
                self._conn.commit()
                return True
            # Refresh mutable fields; never overwrite a known ticket URL/price
            # with an empty value from a different source.
            self._conn.execute(
                """
                UPDATE events SET
                    title = ?, artists = ?, venue = ?, city = ?, start_at = ?,
                    end_at = ?, timezone = ?,
                    ticket_url = COALESCE(?, ticket_url),
                    price = COALESCE(?, price),
                    source_url = COALESCE(?, source_url),
                    last_seen_at = ?
                WHERE id = ?
                """,
                (
                    show.title, json.dumps(show.artists), show.venue, show.city,
                    show.start_at, show.end_at, show.timezone,
                    show.ticket_url, show.price, show.source_url,
                    show.last_seen_at, show.id,
                ),
            )
            self._conn.commit()
            return False

    def get_upcoming(self, *, limit: int = 0, after_iso: str | None = None) -> list[Show]:
        """Shows ordered by start time. ``after_iso`` filters (inclusive)."""
        with self._lock:
            query = "SELECT * FROM events"
            params: list[object] = []
            if after_iso:
                query += " WHERE start_at >= ?"
                params.append(after_iso)
            query += " ORDER BY start_at ASC"
            if limit > 0:
                query += " LIMIT ?"
                params.append(limit)
            rows = self._conn.execute(query, params).fetchall()
            return [_row_to_show(r) for r in rows]

    def get_all(self, *, limit: int = 0) -> list[Show]:
        with self._lock:
            query = "SELECT * FROM events ORDER BY start_at DESC"
            params: list[object] = []
            if limit > 0:
                query += " LIMIT ?"
                params.append(limit)
            rows = self._conn.execute(query, params).fetchall()
            return [_row_to_show(r) for r in rows]

    def stats(self) -> dict:
        now = datetime.now(timezone(timedelta(hours=-3))).isoformat()
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            upcoming = self._conn.execute(
                "SELECT COUNT(*) FROM events WHERE start_at >= ?", (now,)
            ).fetchone()[0]
            origins = {
                r["origin"]: r["n"]
                for r in self._conn.execute(
                    "SELECT origin, COUNT(*) AS n FROM events GROUP BY origin"
                )
            }
            return {"total": total, "upcoming": upcoming, "by_origin": origins}

    # ----------------------------------------------------- artist metadata

    def get_artist_meta(self, normalized_name: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT country, genres FROM artist_meta WHERE name = ?",
                (normalized_name,),
            ).fetchone()
        if row is None:
            return None
        return {"country": row["country"], "genres": json.loads(row["genres"] or "[]")}

    def set_artist_meta(
        self, normalized_name: str, country: str | None, genres: list[str]
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO artist_meta (name, country, genres, updated_at)
                VALUES (?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET
                    country = excluded.country,
                    genres = excluded.genres,
                    updated_at = excluded.updated_at
                """,
                (normalized_name, country, json.dumps(genres), utcnow_iso()),
            )
            self._conn.commit()

    # ----------------------------------------------------- manual overrides

    def get_override(self, normalized_name: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT country, genres FROM overrides WHERE name = ?",
                (normalized_name,),
            ).fetchone()
        if row is None:
            return None
        return {"country": row["country"], "genres": json.loads(row["genres"] or "[]")}

    def set_override(
        self, normalized_name: str, country: str | None, genres: list[str]
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO overrides (name, country, genres) VALUES (?,?,?)
                ON CONFLICT(name) DO UPDATE SET
                    country = excluded.country, genres = excluded.genres
                """,
                (normalized_name, country, json.dumps(genres)),
            )
            self._conn.commit()

    def delete_override(self, normalized_name: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM overrides WHERE name = ?", (normalized_name,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    def list_overrides(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM overrides ORDER BY name").fetchall()
            return [
                {"name": r["name"], "country": r["country"],
                 "genres": json.loads(r["genres"] or "[]")}
                for r in rows
            ]
