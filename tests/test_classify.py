"""Tests for origin classification and genre bucketing."""
from app.classify import (
    bucketize_genres,
    classify_origin,
    match_genres,
    match_origin,
)


def test_classify_brazil():
    assert classify_origin("BR") == ("brazil", "brazil")
    assert classify_origin("br") == ("brazil", "brazil")


def test_classify_subfilters():
    assert classify_origin("KR") == ("international", "korea")
    assert classify_origin("JP") == ("international", "japan")
    assert classify_origin("US") == ("international", "english")
    assert classify_origin("GB") == ("international", "english")
    assert classify_origin("FR") == ("international", "other")


def test_classify_unknown():
    assert classify_origin(None) == ("unknown", "")
    assert classify_origin("") == ("unknown", "")


def test_match_origin():
    assert match_origin("international", "korea", ["korea"])
    assert match_origin("international", "korea", ["international"])
    assert not match_origin("international", "korea", ["japan"])
    assert not match_origin("brazil", "brazil", ["international"])
    assert match_origin("international", "korea", [])  # no filter -> all
    assert not match_origin("international", "korea", ["nonsense"])


def test_bucketize_genres():
    assert "rock" in bucketize_genres(["hard rock", "punk rock"])
    assert "k-pop" in bucketize_genres(["korean pop"])
    assert "metal" in bucketize_genres(["thrash metal"])
    assert bucketize_genres(["something obscure"]) == []


def test_bucketize_is_case_insensitive():
    assert "pop" in bucketize_genres(["Synth-Pop"])


def test_match_genres_or_semantics():
    assert match_genres(["rock", "pop"], ["rock"])
    assert match_genres(["pop"], ["rock", "pop"])
    assert not match_genres(["jazz"], ["rock"])
    assert match_genres([], [])  # no filters -> everything matches
