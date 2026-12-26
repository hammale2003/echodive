"""Sentences that need no model, and those that Echodive learns from its owner."""

import os
import types

import pytest

from echodive.core import phrases as p
from echodive.core.logbook import Logbook
from echodive.core.screen import Element, Screen
from echodive.core.spoken import closest

APPS = ("Safari", "Notes", "Mail", "Google Chrome", "System Settings", "Microsoft Outlook")
YOUTUBE = "https://www.youtube.com/watch?v=1"


def know(home, apps=APPS):
    hands = types.SimpleNamespace(app_name=lambda text, exact=False: closest(text, apps, exact), app_names=lambda: apps)
    return p.Phrases(Logbook(home), hands)


@pytest.fixture
def phrases(tmp_path):
    return know(tmp_path)


def notes():
    return Screen("Notes", 1, "Notes", [
        Element(1, "button", "New Note"), Element(2, "row", "Courses"), Element(3, "textarea", "Text"),
        Element(4, "button", "Share"), Element(5, "link", "Share"),
    ])  # fmt: skip


@pytest.mark.parametrize("said, move", [
    ("Open Safari.", "open Safari"), ("ouvre le mail", "open Mail"), ("Va dans Safari", "open Safari"),
    ("abre Safari", "open Safari"), ("open the Mail app", "open Mail"), ("lance Chrome", "open Google Chrome"),
    ("open YouTube", "open https://www.youtube.com"), ("Go to wikipedia.org.", "open https://wikipedia.org"),
    ("go to lemonde.fr/Culture", "open https://lemonde.fr/Culture"), ("scroll down", "scroll down"),
    ("press cmd+t", "press cmd+t"), ("Quit Chrome.", "quit Google Chrome"), ("exit Safari", "quit Safari"),
    ("quitte l'application Notes", "quit Notes"), ("close the Mail app", "quit Mail"),
    ("Search for lofi music on YouTube", "open https://www.youtube.com/results?search_query=lofi+music"),
    ("search Google for rock and roll", "open https://www.google.com/search?q=rock+and+roll"),
    ("cherche la mosquée bleue sur Wikipédia",
     "open https://fr.wikipedia.org/w/index.php?search=la+mosqu%C3%A9e+bleue"),
    # not one move, not sure, or not known
    ("open Mail and write to Sam", None), ("open the last mail", None), ("open Pinterest", None),
    ("open invoice.pdf", None), ("search for Sam in Mail", None), ("delete Safari", None), ("YouTube", None),
    # a site is a page, the Finder is always open, and "close Safari" may be its window
    ("quit YouTube", None), ("quit the Finder", None), ("close Safari", None), ("exit full screen", None),
])  # fmt: skip
def test_one_move_without_a_model(phrases, said, move):
    found = phrases.move(said)
    assert (found and str(found)) == move


def test_something_named_in_the_window(phrases):
    said = {"ouvre la note course": "click 2", "Open the Courses note.": "click 2", "clique sur New Note": "click 1",
            "press the New Note button": "click 1", "right click on Courses": "right 2",
            "drag Courses to New Note": "drag 2 1",
            "click on Share": None, "open the text": None, "delete Courses": None}  # fmt: skip
    assert {s: (m := phrases.move(s, notes())) and str(m) for s in said} == said
    assert phrases.move("click on New Note") is None  # nobody looked at the window


def test_a_search_stays_on_the_site_in_front(phrases):
    found = phrases.move("search for cats", notes(), YOUTUBE)
    assert found.text == "https://www.youtube.com/results?search_query=cats"
    assert phrases.move("cherche des chats", notes(), "https://fr.wikipedia.org/wiki/Chat").text.startswith(
        "https://fr.wikipedia.org/w/index.php?search=des+chats"
    )
    maps = "https://www.google.com/maps/@48.8,2.3,15z"
    assert phrases.search("a bakery", maps) == "https://www.google.com/maps/search/a+bakery"
    assert phrases.move("search for YouTube", notes(), "https://www.google.com/").text == "https://www.youtube.com"
    assert phrases.move("search for cats", notes()) is None  # nothing on this Mac says where
    assert phrases.move("search for Sam in my notes", notes(), YOUTUBE) is None
    assert phrases.search("cats", "https://shop.example/") is None


@pytest.mark.parametrize("said, steps", [
    ("open Chrome, YouTube and Etsy", ["open Chrome", "open YouTube", "Etsy"]),
    ("ouvre Chrome, puis YouTube", ["ouvre Chrome", "open YouTube"]),
    ("open Chrome and", ["open Chrome", ""]), ("and then YouTube", ["open YouTube"]),
    ("open Google Chrome and search for cats", ["open Google Chrome", "search for cats"]),
    ("Ouvre Safari. Ajoute les chaussures au panier, puis ouvre Notes",
     ["Ouvre Safari", "Ajoute les chaussures au panier, puis ouvre Notes"]),
    ("abre Safari y busca gatos", ["abre Safari", "busca gatos"]),
    ("open YouTube in Chrome", ["open Google Chrome", "open YouTube"]),
    ("Quit Chrome and Safari, then open Notes", ["Quit Chrome", "quit Safari", "open Notes"]),
    ("open Notes and quit Mail", ["open Notes", "quit Mail"]), ("quit Mail and YouTube", ["quit Mail", "YouTube"]),
    # nothing that code can be sure of
    ("YouTube", ["YouTube"]), ("Home, sweet home", ["Home, sweet home"]),
    ("write open Mail, then send it", ["write open Mail, then send it"]),
    ("open Safaris in Africa", ["open Safaris in Africa"]), ("open Mail boxes", ["open Mail boxes"]),
])  # fmt: skip
def test_what_a_sentence_opens_first(phrases, said, steps):
    assert phrases.leading(said) == steps


def test_your_own_way_of_saying_it_is_learned_after_two_times(phrases, tmp_path):
    phrases.learn("Balance-moi Safari.", ["open Safari"])
    assert phrases.move("balance-moi Notes") is None
    phrases.learn("balance-moi Safari", ["open Safari"])
    assert str(phrases.move("balance-moi Notes")) == "open Notes"
    assert know(tmp_path).leading("balance-moi Mail et écris à Léa") == ["balance-moi Mail", "écris à Léa"]


def test_your_own_way_to_quit_is_learned_too(phrases):
    for _ in range(2):
        phrases.learn("dégage Safari", ["quit Safari"])
    assert str(phrases.move("dégage Notes")) == "quit Notes" and phrases.move("dégage YouTube") is None


def test_what_meant_two_things_is_left_to_the_model(phrases):
    phrases.learn("un peu plus loin", ["scroll down"])
    phrases.learn("un peu plus loin", ["scroll up"])
    phrases.learn("un peu plus loin", ["scroll down"])
    assert phrases.move("un peu plus loin") is None


def test_only_what_opens_or_scrolls_is_learned(phrases):
    for _ in range(3):
        phrases.learn("vire ça", ['click "Delete"'])
        phrases.learn("Safari et la suite", ["open Safari", "scroll down"])
        phrases.learn("something without its name", ["open Safari"])
    assert phrases.log.habits() == []


def test_a_site_that_a_big_model_found_is_known_from_then_on(phrases):
    phrases.learn("ouvre Le Monde", ["open https://www.lemonde.fr/"])
    assert str(phrases.move("open le monde")) == "open https://www.lemonde.fr" and "Le Monde" in phrases.names()
    phrases.learn("open the page about bees", ["open https://example.com/bees"])  # a page is no site
    assert len(phrases.sites()) == len(p.BOOK["sites"]) + 1


def test_so_is_the_address_where_it_searches(phrases):
    page = "https://www.marmiton.org/recettes/recherche.aspx?type=all&aqt=couscous"
    phrases.learn("cherche couscous sur Marmiton", [f"open {page}"])
    found = phrases.search("tajine de poulet", "https://www.marmiton.org/")
    assert found == page.replace("couscous", "tajine+de+poulet")
    before = phrases.log.habits()
    phrases.learn("cherche tajine sur Marmiton", [f"open {page.replace('couscous', 'tajine')}"])
    assert phrases.log.habits() == before  # that is known now


def test_a_file_of_habits_that_somebody_broke(phrases, tmp_path):
    (tmp_path / "habits.jsonl").write_text('{"say": "balance {app}", "do": "open {app}", "times": 2}\nnot json\n{}\n')
    assert str(phrases.move("balance Notes")) == "open Notes"


def test_what_is_in_front(phrases):
    assert phrases.front(notes()) == "Notes"
    assert phrases.front(Screen("Safari", page=YOUTUBE)) == "YouTube, in Safari"
    assert phrases.front(Screen("Safari", page="https://shop.example/a")) == "shop.example, in Safari"


def test_the_voice_goes_off(phrases):
    assert all(map(phrases.is_quiet, ("Stop listening.", "Arrête d'écouter", "coupe le micro")))
    assert not any(map(phrases.is_quiet, ("Stop.", "Stop listening to jazz")))


def test_without_the_file_nothing_is_opened_by_mistake(phrases, monkeypatch):
    """The file only saves time: everything goes to the model then."""
    monkeypatch.setattr(p, "_SAY", [])
    monkeypatch.setitem(p.BOOK, "sites", {})
    assert phrases.move("open Safari") is None and phrases.leading("open Safari and write") == ["open Safari and write"]
    assert str(phrases.on_the_web("cats")) == "open https://www.google.com/search?q=cats"


def test_two_changes_in_one_moment_are_both_kept(tmp_path):
    """On a PC, two files that are written within some milliseconds have the same time."""
    log, file = Logbook(tmp_path), tmp_path / "habits.jsonl"
    log.keep_habits([{"say": "one"}])
    assert log.habits() == [{"say": "one"}]
    when = file.stat().st_mtime_ns
    log.keep_habits([{"say": "two"}])
    os.utime(file, ns=(when, when))
    assert log.habits() == [{"say": "two"}]
