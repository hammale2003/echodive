"""From speech to orders: noise, politeness, names said a little wrong."""

import plistlib

import pytest

from echodive.core.spoken import closest, heard, like_an_order, unfinished, yes_or_no
from echodive.mac import apps


@pytest.mark.parametrize("noise", ["Thank you.", " [BLANK_AUDIO]", "(music)", "♪", "...", "", None, "Merci."])
def test_noise_is_not_an_order(noise):
    assert heard(noise) == ""


@pytest.mark.parametrize("said, meant", [
    ("Euh, est-ce que tu peux ouvrir Safari, s'il te plaît ?", "ouvrir Safari"),
    ("Just please open Notes", "open Notes"), ("Please, can you just open Notes", "open Notes"),
    ("Hey Echodive, could you please open Notes", "open Notes"), ("Hey Echidai, open Notes", "open Notes"),
    ("Stop.", "Stop."), ("ok", "ok"),
    ("Write to Anna at example dot com that I agree", "Write to Anna@example.com that I agree"),
    ("Write to sam, at, example, dot com that I agree", "Write to sam@example.com that I agree"),
    ("Meet Sam at the shop", "Meet Sam at the shop"),
    ("Écris merci", "Écris merci"), ("write thank you", "write thank you"), ("stop, please", "stop"),
    ("open the note", "open the note"), ("Hey Sam, open Notes", "open Notes"), ("open Notes, thanks", "open Notes"),
    ("Open Safari and add the shoes", "Open Safari and add the shoes"),
    ("Écris à Ben que oui", "Écris à Ben que oui"),
])  # fmt: skip
def test_only_the_request_is_kept(said, meant):
    assert heard(said) == meant


def test_yes_and_no():
    assert [yes_or_no(t) for t in ("Oui.", "Yes, send it", "vas-y", "do it")] == [True] * 4
    assert [yes_or_no(t) for t in ("Non, pas ça", "No.", "don't")] == [False] * 3
    assert [yes_or_no(t) for t in ("ouvre Safari", "notes", "Thank you.", "")] == [None] * 4


def test_names_of_apps():
    names = ("Mail", "Notes", "Photos", "Photo Booth", "Google Chrome", "Microsoft Teams", "WhatsApp", "Notion")
    said = {"note": "Notes", "the Mail app": "Mail", "maille": "Mail", "chrome": "Google Chrome",
            "whats app": "WhatsApp",
            "teams": "Microsoft Teams", "photo": "Photos", "gmail": None, "the next page": None, "": None}  # fmt: skip
    assert {s: closest(s, names) for s in said} == said
    assert closest("note", names, exact=True) is None and closest("notes", names, exact=True) == "Notes"


def test_apps_are_known_by_their_name_in_your_language(tmp_path):
    resources = tmp_path / "Calendar.app/Contents/Resources"
    resources.mkdir(parents=True)
    (tmp_path / "Broken.app/Contents/Resources").mkdir(parents=True)
    (tmp_path / "Broken.app/Contents/Resources/InfoPlist.loctable").write_text("not a list")
    table = {"fr": {"CFBundleDisplayName": "Calendrier"}, "de": {"CFBundleName": "Kalender"}}
    (resources / "InfoPlist.loctable").write_bytes(plistlib.dumps(table))
    names = apps.installed([tmp_path], ["fr", "en"])
    assert names == {"Finder": "Finder", "Calendrier": "Calendar", "Calendar": "Calendar", "Broken": "Broken"}


def test_a_sentence_that_goes_on():
    for words in ("Open Chrome and", "write", "search for", "Ouvre", "open Mail, ", "I would like..."):
        assert unfinished(words), words
    assert not any(map(unfinished, ("Open Chrome.", "scroll down", "", "écris bonjour")))


def test_without_a_model_an_order_starts_like_one():
    """Only then: a model reads any language, and does not need these words."""
    assert like_an_order("open Notes") and like_an_order("Écris à Léa.") and not like_an_order("I saw them yesterday")
