"""Sympla provider.

Two modes:

1. **Public API** (when ``SYMPLA_TOKEN`` is set) — lists the events of the
   producer account that owns the token:
   ``GET https://api.sympla.com.br/public/v3/events`` with header ``s_token``.
   NOTE: this is scoped to one producer, not a global São Paulo catalog.

2. **HTML scrape** of the São Paulo listing
   (``https://www.sympla.com.br/eventos/sao-paulo-sp``) — the listing is
   client-side rendered, so a plain HTML fetch yields nothing; this mode is
   disabled until a headless-browser provider is added (planned).

The provider therefore only runs when ``SYMPLA_TOKEN`` is configured.
"""
from __future__ import annotations

import httpx

from .. import config
from .base import (
    BaseProvider,
    ShowDraft,
    clean_text,
    fetch_soup,
    is_within_lookahead,
    iso_utc_to_sp,
    parse_br_datetime,
    split_artists,
)

API_URL = "https://api.sympla.com.br/public/v3/events"
LISTING_URL = "https://www.sympla.com.br/eventos/sao-paulo-sp"


class SymplaProvider(BaseProvider):
    name = "sympla"

    def __init__(self) -> None:
        # The listing page is JS-rendered, so without a producer token there
        # is nothing to scrape (yet). Self-disable to keep refreshes honest.
        self.enabled = bool(config.settings.sympla_token)

    async def fetch(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        if config.settings.sympla_token:
            return await self._fetch_api(client)
        return await self._fetch_html(client)

    # ------------------------------------------------------------- API mode

    async def _fetch_api(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        drafts: list[ShowDraft] = []
        params: dict = {"page_size": 100, "page": 1}
        headers = {"s_token": config.settings.sympla_token}
        for _ in range(10):  # safety cap on pages
            try:
                resp = await client.get(
                    API_URL,
                    params=params,
                    headers=headers,
                    timeout=config.settings.http_timeout_s,
                )
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, ValueError):
                break
            items = data.get("data") or []
            if not items:
                break
            for item in items:
                draft = self._draft_from_api_item(item)
                if draft and is_within_lookahead(draft.start_at):
                    drafts.append(draft)
            pagination = data.get("pagination") or {}
            if not pagination.get("has_next"):
                break
            params["page"] = int(pagination.get("page", params["page"])) + 1
        return drafts

    @staticmethod
    def _draft_from_api_item(item: dict) -> ShowDraft | None:
        name = clean_text(item.get("name", ""))
        start = item.get("start_date") or ""
        if not name or not start:
            return None
        start_sp = iso_utc_to_sp(start)
        if not start_sp:
            return None
        address = item.get("address") or {}
        venue = clean_text(address.get("name", ""))
        url = item.get("url") or ""
        ticket_url = url if url.startswith("http") else f"https://www.sympla.com.br{url}"
        return ShowDraft(
            title=name,
            artists=split_artists(name),
            venue=venue,
            start_at=start_sp,
            end_at=iso_utc_to_sp(item.get("end_date")) or None,
            ticket_url=ticket_url or None,
            source="sympla",
            source_url=LISTING_URL,
        )

    # ------------------------------------------------------------ HTML mode

    async def _fetch_html(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        drafts: list[ShowDraft] = []
        soup = await fetch_soup(client, LISTING_URL)
        if soup is None:
            return drafts
        seen: set[tuple[str, str]] = set()
        for link in soup.select("a[href*='/evento/']"):
            container = link.find_parent(["li", "article", "div"])
            haystack = clean_text(
                container.get_text(" ", strip=True) if container else link.get_text(" ", strip=True)
            )
            start = parse_br_datetime(haystack)
            if start is None or not is_within_lookahead(start):
                continue
            title = clean_text(link.get("aria-label") or link.get("title") or link.get_text(" ", strip=True))
            if not title:
                continue
            key = (title, start)
            if key in seen:
                continue
            seen.add(key)
            href = link.get("href", "")
            ticket_url = href if href.startswith("http") else f"https://www.sympla.com.br{href}"
            drafts.append(
                ShowDraft(
                    title=title,
                    artists=split_artists(title),
                    start_at=start,
                    ticket_url=ticket_url,
                    source=self.name,
                    source_url=LISTING_URL,
                )
            )
        return drafts
