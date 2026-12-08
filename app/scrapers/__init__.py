"""Provider registry — everything that feeds the calendar."""
from __future__ import annotations

import asyncio
import logging

import httpx

from .. import config
from .base import BaseProvider, ShowDraft
from .eventim import EventimProvider
from .promoters import PROMOTER_SOURCES, PromoterHTMLProvider
from .sympla import SymplaProvider
from .venues import VENUE_SOURCES, VenueHTMLProvider

log = logging.getLogger(__name__)

_ALL: dict[str, BaseProvider] = {
    "sympla": SymplaProvider(),
    "eventim": EventimProvider(),
}
for _site in VENUE_SOURCES:
    _ALL[_site["id"]] = VenueHTMLProvider(_site)
for _site in PROMOTER_SOURCES:
    _ALL[_site["id"]] = PromoterHTMLProvider(_site)


def available_providers() -> dict[str, BaseProvider]:
    return _ALL


def enabled_providers() -> list[BaseProvider]:
    names = config.settings.enabled_provider_names
    return [p for name, p in _ALL.items() if name in names and p.enabled]


async def run_all(client: httpx.AsyncClient) -> tuple[list[ShowDraft], dict[str, dict]]:
    """Run every enabled provider. Returns (drafts, per-source report).

    A failing provider never kills the refresh — its error is captured in the
    report so the portal can surface source health.
    """
    providers = enabled_providers()
    semaphore = asyncio.Semaphore(3)

    async def run_one(provider: BaseProvider):
        async with semaphore:
            try:
                drafts = await provider.fetch(client)
                return provider.name, {"ok": True, "found": len(drafts), "error": None}, drafts
            except Exception as exc:  # noqa: BLE001 — never let one source break the refresh
                log.exception("provider %s failed", provider.name)
                return provider.name, {"ok": False, "found": 0, "error": str(exc)}, []

    results = await asyncio.gather(*(run_one(p) for p in providers))
    drafts: list[ShowDraft] = []
    report: dict[str, dict] = {}
    for name, info, found in results:
        report[name] = info
        drafts.extend(found)
    return drafts, report
