"""Venue agenda pages (HTML) — best-effort, config-driven extraction.

Each entry is a plain dict; when a venue redesigns its site only the config
here needs updating (see README > "Adding a source").

Strategy: fetch the agenda page(s), collect candidate blocks (articles / list
items / divs), and treat any block whose text contains a Brazilian date
(``dd/mm/yyyy``, ``13 dez`` or ``20 de dezembro, às 17h``) within the
lookahead window as a show. Ticket links ("Comprar ingressos", "Comprar",
"Buy tickets"…) become the calendar's ticket URL; the show's own page link
becomes the source URL.
"""
from __future__ import annotations

import re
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

_DEFAULT_BLOCKS = [
    "article", "li", "div[class*='item']", "div[class*='event']",
    "div[class*='card']", "div[class*='show']",
]
_DEFAULT_TITLES = ["h1", "h2", "h3", "h4", "[class*='title']", "[class*='nome']"]

_TICKET_LINK_RE = re.compile(r"ingresso|comprar|tickets|buy|garantir|adquirir", re.IGNORECASE)

VENUE_SOURCES = [
    {
        # The agenda lives on the homepage ("PROGRAMAÇÃO" section).
        "id": "tokio-marine",
        "name": "Tokio Marine Hall",
        "url": "https://www.tokiomarinehall.com.br/",
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
    {
        "id": "espaco-unimed",
        "name": "Espaço Unimed",
        "url": "https://www.espacounimed.com.br/agenda-de-shows/",
        "page_pattern": "/page/{page}/",
        "max_pages": 2,
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
    {
        # NOTE: this site runs an anti-bot check; the provider will usually
        # find nothing until we add a headless-browser fallback.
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
        seen: set[tuple[str, str]] = set()
        for url in self._page_urls():
            soup = await fetch_soup(client, url)
            if soup is None:
                continue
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

    def _page_urls(self) -> list[str]:
        base = self.site["url"]
        pattern = self.site.get("page_pattern")
        max_pages = int(self.site.get("max_pages", 1))
        if not pattern:
            return [base]
        return [base] + [
            base.rstrip("/") + pattern.format(page=n) for n in range(2, max_pages + 1)
        ]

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

        links = [
            a for a in block.select(self.site.get("link_selector", "a[href]"))
            if a.has_attr("href") and clean_text(a.get_text(" ", strip=True))
        ]

        ticket_link = None
        for a in links:
            if _TICKET_LINK_RE.search(a.get_text(" ", strip=True)):
                ticket_link = a
                break
        show_link = next((a for a in links if a is not ticket_link), None)
        if show_link is None:
            show_link = links[0] if links else None

        title = ""
        if show_link is not None:
            title = clean_text(show_link.get_text(" ", strip=True))
        if not title:
            for selector in self.site.get("title_selectors", _DEFAULT_TITLES):
                node = block.select_one(selector)
                if node is not None:
                    title = clean_text(node.get_text(" ", strip=True))
                    break
        if not title:
            return None

        base = self.site["url"]
        ticket_url = urljoin(base, ticket_link["href"]) if ticket_link is not None else None
        source_url = urljoin(base, show_link["href"]) if show_link is not None else None
        if source_url and source_url.rstrip("/") == base.rstrip("/"):
            source_url = None

        return ShowDraft(
            title=title,
            artists=split_artists(title),
            venue=self.site["name"],
            start_at=start,
            ticket_url=ticket_url,
            source=self.name,
            source_url=source_url,
        )
