"""FastAPI application: portal UI + ICS calendar feeds + admin refresh."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from . import config
from .classify import GENRE_BUCKETS, VALID_ORIGIN_FILTERS
from .db import Database
from .dedupe import normalize_name
from .ics import build_ics, feed_name
from .models import Show
from .pipeline import refresh

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s"
)
log = logging.getLogger("showscalendar")

_db: Database | None = None
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _db
    _db = Database(config.settings.db_path)
    _app.state.last_refresh = None
    yield


app = FastAPI(
    title="Showscalendar",
    description="São Paulo shows aggregator with filterable calendar feeds",
    version="0.1.0",
    lifespan=lifespan,
)


def get_db() -> Database:
    assert _db is not None
    return _db


# ------------------------------------------------------------------ portal


def _feed_list(events: list[Show]) -> list[dict]:
    """Ready-to-subscribe feeds with live counts."""
    korea = sum(1 for e in events if e.origin_detail == "korea")
    japan = sum(1 for e in events if e.origin_detail == "japan")
    english = sum(1 for e in events if e.origin_detail == "english")
    international = sum(1 for e in events if e.origin == "international")
    brazil = sum(1 for e in events if e.origin == "brazil")
    feeds = [
        {"label": "All shows in São Paulo", "path": "/calendar.ics", "count": len(events)},
        {"label": "International", "path": "/calendar.ics?origin=international", "count": international},
        {"label": "🇰🇷 Korean (K-pop)", "path": "/calendar.ics?origin=korea", "count": korea},
        {"label": "🇯🇵 Japanese (J-pop/J-rock)", "path": "/calendar.ics?origin=japan", "count": japan},
        {"label": "🇬🇧 English-speaking", "path": "/calendar.ics?origin=english", "count": english},
        {"label": "🇧🇷 Brazilian", "path": "/calendar.ics?origin=brazil", "count": brazil},
    ]
    genre_counts: dict[str, int] = {}
    for e in events:
        for g in set(e.genres):
            genre_counts[g] = genre_counts.get(g, 0) + 1
    for bucket in GENRE_BUCKETS:
        feeds.append(
            {
                "label": f"Genre: {bucket}",
                "path": f"/calendar.ics?genre={bucket}",
                "count": genre_counts.get(bucket, 0),
            }
        )
    return feeds


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    db = get_db()
    events = db.get_upcoming()
    context = {
        "request": request,
        "stats": db.stats(),
        "events": [e.to_dict() for e in events],
        "feeds": _feed_list(events),
        "origin_filters": sorted(VALID_ORIGIN_FILTERS),
        "genre_buckets": list(GENRE_BUCKETS),
        "last_refresh": request.app.state.last_refresh,
        "overrides": db.list_overrides(),
    }
    return templates.TemplateResponse(request, "index.html", context)


@app.get("/healthz")
async def healthz():
    db = get_db()
    return {"status": "ok", "stats": db.stats()}


@app.get("/api/events")
async def api_events(limit: int = Query(default=0, ge=0, le=5000)):
    return [e.to_dict() for e in get_db().get_upcoming(limit=limit)]


# ----------------------------------------------------------- calendar feeds


@app.get("/calendar.ics", response_class=PlainTextResponse)
async def calendar_feed(
    origin: list[str] = Query(default=[]),
    genre: list[str] = Query(default=[]),
):
    """ICS feed. Filter with repeatable params:

    * ``origin`` — brazil | international | korea | japan | english | other | unknown
    * ``genre``  — k-pop | rock | metal | pop | mpb | samba | sertanejo | funk |
      rap | eletronica | jazz | forro | gospel | classical (OR semantics)

    Example: ``/calendar.ics?origin=korea&genre=k-pop``
    """
    origin_filters = [o.strip().lower() for o in origin if o.strip()]
    genre_filters = [g.strip().lower() for g in genre if g.strip()]
    events = get_db().get_upcoming()
    content = build_ics(
        events,
        calendar_name=feed_name(origin_filters, genre_filters),
        origin_filters=origin_filters,
        genre_filters=genre_filters,
    )
    return PlainTextResponse(
        content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="showscalendar.ics"'},
    )


# ------------------------------------------------------------------- admin


def _check_admin(x_admin_token: str | None) -> None:
    if x_admin_token != config.settings.admin_token:
        raise HTTPException(status_code=403, detail="invalid admin token")


@app.post("/admin/refresh")
async def admin_refresh(x_admin_token: str | None = Header(default=None)):
    """Run every scraper now. Called by Cloud Scheduler every few minutes.

    Send the configured ADMIN_TOKEN in the ``X-Admin-Token`` header.
    """
    _check_admin(x_admin_token)
    async with httpx.AsyncClient(follow_redirects=True) as client:
        summary = await refresh(get_db(), client)
    app.state.last_refresh = summary
    return summary


@app.get("/api/overrides")
async def api_overrides():
    """Manual origin/genre fixes currently applied."""
    return get_db().list_overrides()


@app.post("/admin/override")
async def admin_override(payload: dict, x_admin_token: str | None = Header(default=None)):
    """Create/update a manual classification for an artist.

    Body: ``{"artist": "Nome", "country": "KR", "genres": ["k-pop"]}``
    """
    _check_admin(x_admin_token)
    artist = normalize_name(str(payload.get("artist", "")))
    if not artist:
        raise HTTPException(status_code=422, detail="artist is required")
    country = str(payload.get("country") or "").upper() or None
    genres = [str(g).strip().lower() for g in (payload.get("genres") or []) if str(g).strip()]
    get_db().set_override(artist, country, genres)
    return {"ok": True, "artist": artist, "country": country, "genres": genres}


@app.delete("/admin/override/{artist}")
async def admin_delete_override(
    artist: str, x_admin_token: str | None = Header(default=None)
):
    _check_admin(x_admin_token)
    removed = get_db().delete_override(normalize_name(artist))
    return {"ok": removed}
