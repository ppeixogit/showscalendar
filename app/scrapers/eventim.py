"""Eventim Brasil provider.

Eventim exposes no official public API; this provider talks to the JSON
search endpoint that powers their website. It is deliberately defensive:
if the response shape changes it yields nothing instead of crashing, and the
refresh summary flags the source as failing.

See also `pyventim <https://codeberg.org/openevent/pyventim>`_ — a maintained
community library for Eventim's hidden endpoints — as an upgrade path if this
integration needs more features.
"""
from __future__ import annotations

import httpx

from .. import config
from .base import (
    BaseProvider,
    ShowDraft,
    clean_text,
    is_within_lookahead,
    iso_utc_to_sp,
    split_artists,
)

SEARCH_URL = "https://public-api.eventim.com/websearch/search/api/exploration/v1/products"

# Eventim Brasil sells for the whole country; drop blocks that explicitly name
# another big city so the calendar stays São Paulo-focused.
_NON_SP_MARKERS = (
    "rio de janeiro", "belo horizonte", "curitiba", "porto alegre", "recife",
    "salvador", "fortaleza", "brasília", "brasilia", "florianópolis",
    "florianopolis", "goiânia", "goiania", "manaus", "belém", "belem",
    "campinas", "natal", "maceió", "maceio",
)


class EventimProvider(BaseProvider):
    name = "eventim"

    async def fetch(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        payload = {
            "params": {
                "type": "search",
                "search_term": "",
                "language": "pt-br",
                "page_size": 100,
                "page": 1,
            }
        }
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "Origin": "https://www.eventim.com.br",
            "Referer": "https://www.eventim.com.br/",
            "User-Agent": "Mozilla/5.0 showscalendar/0.1",
        }
        try:
            resp = await client.post(
                SEARCH_URL,
                json=payload,
                headers=headers,
                timeout=config.settings.http_timeout_s,
            )
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        drafts: list[ShowDraft] = []
        for item in self._walk_products(data):
            draft = self._draft_from_item(item)
            if draft and is_within_lookahead(draft.start_at):
                drafts.append(draft)
        return drafts

    @staticmethod
    def _walk_products(data) -> list[dict]:
        """Defensively collect dicts that look like events from any JSON shape."""
        found: list[dict] = []
        stack: list[object] = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                has_name = any(k in node for k in ("name", "title", "eventName"))
                has_date = any(
                    k in node
                    for k in ("startDate", "start_date", "dateFrom", "date", "eventDate")
                )
                if has_name and has_date:
                    found.append(node)
                stack.extend(node.values())
            elif isinstance(node, list):
                stack.extend(node)
        return found

    def _draft_from_item(self, item: dict) -> ShowDraft | None:
        title = clean_text(item.get("name") or item.get("title") or item.get("eventName") or "")
        start = (
            item.get("startDate")
            or item.get("start_date")
            or item.get("dateFrom")
            or item.get("date")
            or item.get("eventDate")
            or ""
        )
        if not title or not start:
            return None
        start_sp = iso_utc_to_sp(str(start))
        if not start_sp:
            return None

        venue = ""
        if isinstance(item.get("venue"), dict):
            venue = clean_text(item["venue"].get("name") or item["venue"].get("venueName") or "")
        venue = venue or clean_text(
            item.get("venueName") or item.get("venue_name") or item.get("location") or ""
        )

        # Drop events explicitly located in other cities.
        if venue:
            lowered = venue.lower()
            if "são paulo" not in lowered and "sao paulo" not in lowered:
                if any(marker in lowered for marker in _NON_SP_MARKERS):
                    return None

        url = item.get("url") or item.get("eventUrl") or item.get("productUrl") or ""
        if url and not url.startswith("http"):
            url = f"https://www.eventim.com.br{url}" if url.startswith("/") else ""
        return ShowDraft(
            title=title,
            artists=split_artists(title),
            venue=venue,
            start_at=start_sp,
            ticket_url=url or None,
            source=self.name,
            source_url="https://www.eventim.com.br/",
        )
