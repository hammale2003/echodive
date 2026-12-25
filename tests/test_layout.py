"""Lists and places in a window, from nothing but boxes."""

from types import SimpleNamespace

import pytest

from echodive.core.layout import Layout, holds, reading_order, same_kind
from echodive.core.screen import Element, Screen

SEEN = SimpleNamespace()  # something that macOS showed


def el(n, role, label, *rect, **more):
    return Element(n, role, label, rect=rect, ref=SEEN, **more)


def names(elements):
    return [e.label for e in elements]


def test_a_grid_is_read_line_by_line():
    grid = [
        el(3 * y + x, "link", f"Video {3 * y + x + 1}", 320 * x, 300 * y, 300, 40) for x in range(3) for y in range(3)
    ]
    assert names(reading_order(grid)) == [f"Video {n}" for n in range(1, 10)]
    layout = Layout(grid, (0, 0, 960, 900))
    assert len(layout.lists) == 1 and layout.codes["A5"].label == "Video 5"


def test_a_column_of_links_with_titles_of_any_length_is_one_list():
    links = [el(n, "link", f"Title {n}", 100, 60 * n, width, 20) for n, width in enumerate((210, 480, 95, 300))]
    assert len(Layout(links).lists[0]) == 4


def test_tabs_and_rows_are_two_lists():
    tabs = [el(n, "tab", f"Tab {n}", 200 * n, 0, 200, 30) for n in range(3)]
    rows = [el(10 + n, "row", f"Mail {n}", 0, 100 + 70 * n, 400, 70) for n in range(4)]
    layout = Layout(tabs + rows)
    assert [len(g) for g in layout.lists] == [4, 3]  # the biggest things come first


def test_an_advert_without_a_name_is_not_counted():
    rows = [el(n, "link", "" if n == 0 else f"Video {n}", 0, 90 * n, 300, 80) for n in range(5)]
    assert names(Layout(rows).lists[0]) == ["Video 1", "Video 2", "Video 3", "Video 4"]


def link(id, label, url, x, y, w=300, h=26):
    e = el(id, "link", label, x, y, w, h)
    e.url = url
    return e


VIDEO, CHANNEL = "https://www.films.example/watch?v={}", "https://www.films.example/@{}"


def test_the_films_of_a_page_are_a_list_when_only_two_are_seen():
    """The title of the second one takes two lines, and a channel stands under each."""
    layout = Layout([
        link(1, "What cats do all day 15 minutes", VIDEO.format("a"), 780, 112, 325),
        link(2, "Cats and dogs", CHANNEL.format("cats"), 812, 170, 80, 18),
        link(3, "Why my cat and my dog look at me like that all day long", VIDEO.format("b"), 780, 409, 588, 52),
        link(4, "Dogs", CHANNEL.format("dogs"), 812, 480, 40, 18),
    ], (0, 0, 1440, 900))  # fmt: skip
    assert [[e.id for e in group] for group in layout.lists] == [[1, 3]]


def test_one_film_alone_is_a_list_of_its_own():
    layout = Layout(
        [link(1, "What cats do all day 15 minutes", VIDEO.format("a"), 780, 112), el(2, "button", "Back", 0, 0, 30, 30)]
    )
    assert [[e.id for e in group] for group in layout.lists] == [[1]] and "A: 1 link, " in layout.text()
    assert not any(
        line.startswith("LIST") for line in layout.lines(lambda e: e.label)
    )  # a big model needs no such help


def test_an_advert_between_the_films_is_none_of_them():
    page, advert = VIDEO.format("a"), "https://www.lamps.example/aclk?id=1"
    films = [
        link(1, "Lamps for every room in your house", advert, 780, 130),
        link(2, "What cats do all day 15 minutes", VIDEO.format("a"), 780, 406),
        link(3, "Why cats sleep that long 9 minutes", VIDEO.format("b"), 780, 702),
    ]
    layout = Layout(films, (0, 0, 1440, 900), page)
    assert [[e.id for e in group] for group in layout.lists] == [[2, 3], [1]]
    assert [", to lamps.example: " in line for line in layout.heads()] == [False, True]
    assert [e.id for e in Layout(films, (0, 0, 1440, 900)).lists[0]] == [1, 2, 3]  # nobody said where you are


def test_the_results_of_a_search_all_lead_away_and_stay_one_list():
    found = [
        link(n, f"What cats do all day, page {n}", f"https://www.cats{n}.example/a/b", 200, 90 * n) for n in (1, 2, 3)
    ]
    layout = Layout(found, (0, 0, 900, 900), "https://www.search.example/search?q=cats")
    assert [e.id for e in layout.lists[0]] == [1, 2, 3] and ", to other sites: " in next(iter(layout.heads()))


def test_two_things_in_line_are_not_a_list():
    assert Layout([el(1, "button", "Yes", 0, 0, 80, 20), el(2, "button", "No", 0, 30, 80, 20)]).lists == []


@pytest.mark.parametrize(
    ("place", "label"),
    [("top left", "Back"), ("top right", "Share"), ("bottom right", "Send"), ("bottom", "Send"), ("middle", "Play")],
)
def test_the_nearest_to_a_place(place, label):
    there = [
        el(1, "button", "Back", 0, 0, 30, 30), el(2, "button", "Share", 960, 0, 30, 30),
        el(3, "button", "Play", 480, 290, 40, 40), el(4, "button", "Send", 700, 570, 60, 30),
    ]  # fmt: skip
    layout = Layout(there, (0, 0, 1000, 600))
    assert layout.nearest(place, there).label == label


def test_a_place_that_all_of_them_share_does_not_say_which():
    column = [el(n, "link", f"Film {n}", 700, 60 * n, 200 + n, 40) for n in range(1, 4)]
    row = [el(n, "button", f"Tab {n}", 100 * n, 0, 90, 30) for n in range(1, 4)]
    assert not Layout.tells_apart("right", column) and Layout.tells_apart("bottom right", column)
    assert not Layout.tells_apart("top", row) and Layout.tells_apart("left", row)


@pytest.mark.parametrize(
    "a, b, alike",
    [
        ("https://tube.example/watch?v=1&from=2", "https://tube.example/watch?v=3", True),
        ("https://tube.example/watch?v=1", "https://tube.example/results?q=cats", False),
        ("https://tube.example/watch?v=1", "https://tube.example/@ann", False),
        ("https://wiki.example/wiki/Cat", "https://wiki.example/wiki/Dog", True),
        ("https://wiki.example/wiki/Cat", "https://other.example/wiki/Dog", False),
        ("https://code.example/ann/app/issues", "https://code.example/ann/app/issues/12", False),
        ("https://chat.example/settings", "https://chat.example/profile", False),
        ("", "", False),
    ],
)
def test_two_things_of_one_kind(a, b, alike):
    assert same_kind(a, b) == alike


def test_what_cannot_be_meant_is_left_out():
    kept = el(1, "button", "Send", 0, 0, 50, 20)
    out = [
        el(2, "button", "Not on the screen", 0, 0, 0, 0), el(3, "textfield", "PIN", 0, 40, 50, 20, secure=True),
        el(4, "menu", "File", 0, 0, 40, 20),
    ]  # fmt: skip
    layout = Layout([kept, *out])
    assert names(layout.elements) == ["Send"]
    assert "File" in "\n".join(layout.lines(str))  # a brain in the cloud still sees it


def test_the_last_switch_of_a_form_with_sections():
    first = [el(n, "checkbox", f"Dock {n}", 700, 100 + 40 * n, 38, 22, group="Dock") for n in range(3)]
    second = [el(10 + n, "checkbox", f"Windows {n}", 700, 400 + 40 * n, 38, 22, group="Windows") for n in range(3)]
    layout = Layout(first + second)
    assert layout.column(layout.lists[0])[-1].label == "Windows 2"
    rows = [el(n, "row", f"Mail {n}", 0, 70 * n, 400, 70) for n in range(3)]
    assert Layout(rows).column(rows) == rows


def test_names_are_compared_without_accents_and_marks():
    assert holds("Famille, Sara: photo", "famille") == 1
    assert holds("Réunion d'équipe", "reunion equipe") == 1
    assert holds("Karim", "Sara") == 0 and holds("Karim", "") == 0


def test_a_screen_that_did_not_change():
    a, b = (Screen("Talk", 1, "x", [el(1, "row", "Karim", 0, 0, 300, 60)]) for _ in range(2))
    assert a.same(b) and a.look != b.look
    b.elements[0].rect = (0, 60, 300, 60)  # the list was scrolled
    assert not a.same(b)


def test_the_clock_of_a_video_that_plays_changes_nothing():
    def film(second):
        slider = el(1, "slider", "Seek", 0, 500, 900, 8)
        slider.value, slider.ref = str(second), f"ref {second}"
        return Screen("Film", 1, "x", [slider, el(2, "button", "Mute", 50, 520)], [f"0:{second:02} / 3:20"])

    a, b = film(1), film(2)
    assert a.same(b)
    a.refresh(b)
    assert (a.texts, a.elements[0].value, a.elements[0].ref) == (["0:02 / 3:20"], "2", "ref 2")
    b.elements[1].label = "Unmute"
    assert not a.same(b)
