"""Refresh pipeline: scrape -> dedupe -> enrich -> persist."""
from __future__ import annotations

import logging

import httpx

from .db import Database
from .dedupe import fingerprint
from .enrich import Enricher
from .models import Show, utcnow_iso
from .scrapers import run_all

log = logging.getLogger(__name__)


async def refresh(db: Database, client: httpx.AsyncClient | None = None) -> dict:
    """Run all providers and persist the results. Returns a summary dict."""
    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(follow_redirects=True)
    try:
        drafts, report = await run_all(client)
        enricher = Enricher(db, client)

        new = updated = skipped = 0
        for draft in drafts:
            if not draft.start_at:
                skipped += 1
                continue
            fp = fingerprint(
                draft.artists[0] if draft.artists else draft.title,
                draft.venue or draft.title,
                draft.start_at,
            )
            show = Show(
                id=fp,
                title=draft.title,
                artists=draft.artists,
                venue=draft.venue,
                city=draft.city,
                start_at=draft.start_at,
                end_at=draft.end_at,
                timezone=draft.timezone,
                ticket_url=draft.ticket_url,
                price=draft.price,
                source=draft.source,
                source_url=draft.source_url,
                first_seen_at=utcnow_iso(),
                last_seen_at=utcnow_iso(),
            )
            if db.upsert_show(show):
                # New show: resolve origin/genre before it lands in feeds.
                await enricher.enrich_show(show)
                db.upsert_show(show)
                new += 1
            else:
                updated += 1

        stats = db.stats()
        return {
            "sources": report,
            "new": new,
            "updated": updated,
            "skipped": skipped,
            "stats": stats,
        }
    finally:
        if owns_client:
            await client.aclose()
