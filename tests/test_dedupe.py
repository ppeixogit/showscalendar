"""Tests for name normalization and event fingerprints."""
from app.dedupe import fingerprint, normalize_name


def test_normalize_lowercase_and_whitespace():
    assert normalize_name("  AVRIL   LAVIGNE ") == "avril lavigne"


def test_normalize_strips_accents():
    assert normalize_name("Céu") == "ceu"
    assert normalize_name("Biquíni Cavadão") == "biquini cavadao"


def test_normalize_strips_leading_articles():
    assert normalize_name("The Beatles") == "beatles"
    assert normalize_name("Os Paralamas do Sucesso") == "paralamas do sucesso"


def test_normalize_empty():
    assert normalize_name("") == ""


def test_fingerprint_stable_across_formatting():
    a = fingerprint("the beatles", "Allianz Parque", "2027-03-10T20:00:00-03:00")
    b = fingerprint("Beatles", "allianz parque", "2027-03-10T21:30:00-03:00")
    assert a == b


def test_fingerprint_differs_by_date():
    a = fingerprint("Coldplay", "Morumbis", "2027-04-01T20:00:00-03:00")
    b = fingerprint("Coldplay", "Morumbis", "2027-04-02T20:00:00-03:00")
    assert a != b
