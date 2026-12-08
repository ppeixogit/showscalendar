"""Venue agenda pages (HTML) — best-effort, config-driven extraction.

Each entry is a plain dict; when a venue redesigns its site only the selectors
here need updating (see README > "Adding a source").

Strategy: fetch the agenda page, collect candidate blocks (articles / list
items / divs), and treat any block whose text contains a Brazilian date
within the lookahead window as a show. Deliberately heuristic so it degrades
gracefully instead of breaking hard on markup changes.
"""
from __future__ import annotations

from urllib.parse import urljoin

import httpx

from .base import (
    BaseProvider,
    ShowDraft,
    clean_text,
    fetch_soup,
    is_within_lookahead,
    parse_br_datetime,
    split_artists,
)

_DEFAULT_BLOCKS = ["article", "li", "div[class*='item']", "div[class*='event']", "div[class*='card']"]
_DEFAULT_TITLES = ["h1", "h2", "h3", "h4", "[class*='title']", "[class*='nome']"]

VENUE_SOURCES = [
    {
        "id": "tokio-marine",
        "name": "Tokio Marine Hall",
        "url": "https://tokioarinehall.com.br/agenda/",
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
    {
        "id": "espaco-unimed",
        "name": "Espaço Unimed",
        "url": "https://www.espacounimed.com.br/agenda/",
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
    {
        "id": "cine-joia",
        "name": "Cine Joia",
        "url": "https://cinejoia.com.br/programacao/",
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
]


class VenueHTMLProvider(BaseProvider):
    """Generic agenda-page scraper driven by a per-site config dict."""

    def __init__(self, site: dict) -> None:
        self.site = site
        self.name = site["id"]

    async def fetch(self, client: httpx.AsyncClient) -> list[ShowDraft]:
        drafts: list[ShowDraft] = []
        soup = await fetch_soup(client, self.site["url"])
        if soup is None:
            return drafts
        seen: set[tuple[str, str]] = set()
        for block in self._candidate_blocks(soup):
            draft = self._draft_from_block(block)
            if draft is None or not is_within_lookahead(draft.start_at):
                continue
            key = (draft.title, draft.start_at)
            if key in seen:
                continue
            seen.add(key)
            drafts.append(draft)
        return drafts

    def _candidate_blocks(self, soup):
        blocks = []
        for selector in self.site.get("block_selectors", _DEFAULT_BLOCKS):
            blocks.extend(soup.select(selector))
        if not blocks:
            blocks = [soup]  # fall back to scanning the whole page
        return blocks

    def _draft_from_block(self, block) -> ShowDraft | None:
        text = clean_text(block.get_text(" ", strip=True))
        start = parse_br_datetime(text)
        if start is None:
            return None

        link = block.select_one(self.site.get("link_selector", "a[href]"))
        href = urljoin(self.site["url"], link["href"]) if link and link.has_attr("href") else None
        if href and href.rstrip("/") == self.site["url"].rstrip("/"):
            href = None

        title = ""
        if link is not None:
            title = clean_text(link.get_text(" ", strip=True))
        if not title:
            for selector in self.site.get("title_selectors", _DEFAULT_TITLES):
                node = block.select_one(selector)
                if node is not None:
                    title = clean_text(node.get_text(" ", strip=True))
                    break
        if not title:
            return None

        return ShowDraft(
            title=title,
            artists=split_artists(title),
            venue=self.site["name"],
            start_at=start,
            ticket_url=href,
            source=self.name,
            source_url=self.site["url"],
        )
