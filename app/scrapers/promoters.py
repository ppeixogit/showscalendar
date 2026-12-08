"""Promoter agenda pages (HTML) — same generic extraction as venues.

Promoters usually announce a show before the ticket platform has a full page
for it, which is exactly the edge this project wants over Songkick. The venue
is left empty when the page does not state it.

NOTE: T4F's website is currently a "coming soon" placeholder and its tickets
moved to Tickets For Fun (JS-rendered, needs a headless browser — planned).
"""
from __future__ import annotations

from .base import ShowDraft
from .venues import _DEFAULT_BLOCKS, _DEFAULT_TITLES, VenueHTMLProvider

PROMOTER_SOURCES = [
    {
        "id": "trinta-e",
        "name": "30e",
        "url": "https://30e.com.br/agenda/",
        "venue": "",
        "block_selectors": _DEFAULT_BLOCKS,
        "title_selectors": _DEFAULT_TITLES,
        "link_selector": "a[href]",
    },
]


class PromoterHTMLProvider(VenueHTMLProvider):
    """Agenda scraper for promoters; venue comes from the site config."""

    def _draft_from_block(self, block) -> ShowDraft | None:
        draft = super()._draft_from_block(block)
        if draft is not None:
            draft.venue = self.site.get("venue", "")
        return draft
