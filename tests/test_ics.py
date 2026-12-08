"""Tests for the ICS calendar generator."""
from app.ics import build_ics, feed_name, filter_shows
from app.models import Show


def make_show(**overrides) -> Show:
    base = dict(
        id="abc123",
        title="Twice",
        artists=["TWICE"],
        venue="Allianz Parque",
        city="São Paulo",
        start_at="2027-05-01T20:00:00-03:00",
        end_at=None,
        timezone="America/Sao_Paulo",
        ticket_url="https://example.com/tickets",
        price=None,
        source="test",
        source_url=None,
        origin="international",
        origin_detail="korea",
        genres=["k-pop"],
        first_seen_at="2026-12-07T00:00:00+00:00",
        last_seen_at="2026-12-07T00:00:00+00:00",
    )
    base.update(overrides)
    return Show(**base)


def test_feed_structure():
    ics = build_ics([make_show()])
    assert ics.startswith("BEGIN:VCALENDAR")
    assert ics.rstrip().endswith("END:VCALENDAR")
    assert "BEGIN:VEVENT" in ics
    assert "END:VEVENT" in ics
    assert "UID:showscalendar-abc123" in ics
    # 20:00 -03:00 == 23:00 UTC
    assert "DTSTART:20270501T230000Z" in ics
    assert "SUMMARY:TWICE @ Allianz Parque" in ics
    assert "CATEGORIES:k-pop" in ics
    assert "X-SHOWSCALENDAR-ORIGIN:korea" in ics
    assert "URL:https://example.com/tickets" in ics


def test_default_end_time():
    ics = build_ics([make_show()])
    # start + 3h fallback: 2027-05-01T23:00:00-03:00 -> 02:00 UTC next day
    assert "DTEND:20270502T020000Z" in ics


def test_origin_filter():
    events = [
        make_show(),
        make_show(
            id="x2",
            title="Skank",
            artists=["Skank"],
            origin="brazil",
            origin_detail="brazil",
            genres=["rock"],
        ),
    ]
    korean = build_ics(events, origin_filters=["korea"])
    assert "UID:showscalendar-abc123" in korean
    assert "UID:showscalendar-x2" not in korean

    international = build_ics(events, origin_filters=["international"])
    assert "UID:showscalendar-abc123" in international
    assert "UID:showscalendar-x2" not in international


def test_genre_filter():
    events = [
        make_show(),
        make_show(
            id="x2",
            title="Skank",
            artists=["Skank"],
            origin="brazil",
            origin_detail="brazil",
            genres=["rock"],
        ),
    ]
    rock = build_ics(events, genre_filters=["rock"])
    assert "UID:showscalendar-x2" in rock
    assert "UID:showscalendar-abc123" not in rock


def test_combined_filter():
    events = [
        make_show(genres=["k-pop", "pop"]),
        make_show(
            id="x2", origin="brazil", origin_detail="brazil", genres=["k-pop"]
        ),
    ]
    result = filter_shows(events, ["korea"], ["k-pop"])
    assert [e.id for e in result] == ["abc123"]


def test_feed_name_reflects_filters():
    assert "Korean" in feed_name(["korea"], [])
    assert "k-pop" in feed_name([], ["k-pop"])


def test_escaping():
    show = make_show(
        title="Show; especial", artists=["Show; especial"], venue="Audio, Club"
    )
    ics = build_ics([show])
    assert "SUMMARY:Show\\; especial" in ics
    assert "Audio\\, Club" in ics
