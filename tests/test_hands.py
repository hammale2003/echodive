"""Sliders, corrections, places and scrolling, against pretend apps that answer as real ones do."""

import sys

import pytest
from fake_macos import AXValueRef, node
from test_mac import forget, hands, world  # noqa: F401  (fixtures)

from echodive.core.screen import Element


def units(text):
    """macOS counts a smiley as two."""
    return text.encode("utf-16-le")


class Writer(dict):
    """A text field that takes keys: what you type takes the place of what is marked."""

    counts = staticmethod(lambda start: start)  # some apps count new lines or pictures in a way of their own

    def __contains__(self, name):
        return name in ("AXSelectedText", "AXValue") or super().__contains__(name)

    def __getitem__(self, name):
        if name != "AXSelectedText":
            return super().__getitem__(name)
        start, length = self._marked()
        return units(self["AXValue"])[2 * start : 2 * (start + length)].decode("utf-16-le", "replace")

    def _marked(self):
        where = self.get("AXSelectedTextRange")
        start, length = where.value if where else (len(units(self["AXValue"])) // 2, 0)
        return max(0, self.counts(start)), length

    def write(self, text):
        start, length = self._marked()
        before = units(self["AXValue"])
        self["AXValue"] = (before[: 2 * start] + units(text) + before[2 * (start + length) :]).decode("utf-16-le")
        self["AXSelectedTextRange"] = AXValueRef(4, (start + len(units(text)) // 2, 0))


@pytest.fixture
def note(world, hands, monkeypatch):  # noqa: F811
    """A note that is open, with the cursor in it."""
    field = Writer(node("AXTextArea", "Note", (100, 100, 400, 300), AXFocused=True, settable=("AXValue",)))
    world.app["AXFocusedWindow"]["AXChildren"] = [field]
    world.app["AXFocusedUIElement"] = field
    quartz = sys.modules["Quartz"]
    keys = {code: name for name, code in (("return", 36), ("delete", 51))}

    def post(tap, event):
        world.events.append(event)
        if event.get("down") and event.get("text"):
            field.write(event["text"])
        elif event.get("down") and keys.get(event.get("key")) == "return":
            field.write("\n")
        elif event.get("down") and keys.get(event.get("key")) == "delete":
            field.write("")

    monkeypatch.setattr(quartz, "CGEventPost", post)
    return field


def on_the_map(hands, label):  # noqa: F811
    screen = hands.look()
    return screen, next(e for e in screen.elements if e.label == label)


MAIL = "Bonjour Karim 🙂,\n\nOn se voit lundi à 10 h ?\nJ’apporte “le plan”.\n\nMerci,\nSara"


@pytest.mark.parametrize(
    "old, new, text",
    [
        ("lundi", "mardi", MAIL.replace("lundi", "mardi")),  # behind a smiley, which macOS counts as two
        ('J\'apporte "le plan".', "", MAIL.replace("J’apporte “le plan”.", "")),
        ("Merci,", "Merci beaucoup,\nà bientôt,", MAIL.replace("Merci,", "Merci beaucoup,\nà bientôt,")),
        ("", "Autre chose", "Autre chose"),  # all of it
    ],
)
def test_some_words_of_a_text_are_corrected_and_the_rest_stays(hands, note, old, new, text):  # noqa: F811
    note["AXValue"] = MAIL
    screen, field = on_the_map(hands, "Note")
    hands.replace(screen, field, old, new)
    assert note["AXValue"] == text


def put_the_cursor(note, behind):
    note["AXSelectedTextRange"] = AXValueRef(4, (len(units(note["AXValue"].partition(behind)[0] + behind)) // 2, 0))


@pytest.mark.parametrize(
    "before, writes_behind, changes, after",
    [
        ("see you at 8 in Rome", "Rome", [("at 8", "at 9")], "see you at 9 in Rome\nAnn"),
        ("see you at 8 in Rome", None, [("at 8", "at 9")], "see you at 9 in Rome\nAnn"),  # nobody was in it yet
        ("🙂 at 8 in Rome\n\n--\nSara", "Rome", [("at 8", "at 10")], "🙂 at 10 in Rome\nAnn\n\n--\nSara"),
        ("at 8 in Rome\n--\nSara", "Rome", [("at 8 ", ""), ("Rome", "Pisa")], "in Pisa\nAnn\n--\nSara"),
        ("at 8 in Rome\n--\nSara", "Rome", [("Sara", "Sara B.")], "at 8 in Rome\nAnn\n--\nSara B."),
        ("see you at 8", "see", [("", "Bye")], "Bye\nAnn"),  # all of it
    ],
)
def test_a_correction_does_not_move_the_place_where_you_write(hands, note, before, writes_behind, changes, after):  # noqa: F811
    note["AXValue"] = before
    if writes_behind:
        put_the_cursor(note, writes_behind)
    else:
        note["AXFocused"] = False
    screen, field = on_the_map(hands, "Note")
    for old, new in changes:
        hands.replace(screen, field, old, new)
    hands.type(screen, field, "\nAnn")
    assert note["AXValue"] == after


def test_after_a_correction_your_own_cursor_counts(hands, note):  # noqa: F811
    note["AXValue"] = "see you at 8 in Rome"
    screen, field = on_the_map(hands, "Note")
    hands.replace(screen, field, "at 8", "at 9")
    put_the_cursor(note, "see you")
    hands.type(screen, field, " all")
    hands.type(screen, field, " there")  # and it goes on behind that
    assert note["AXValue"] == "see you all there at 9 in Rome"


def test_an_app_that_counts_new_lines_in_its_own_way(hands, note):  # noqa: F811
    """What is marked tells how far off it is, and the next try is right."""
    note["AXValue"], note.counts = MAIL, lambda start: start - 3 if start > 20 else start
    screen, field = on_the_map(hands, "Note")
    hands.replace(screen, field, "lundi", "mardi")
    assert "On se voit " in note["AXValue"] and "mardi" in note["AXValue"] and "lundi" not in note["AXValue"]


def test_words_that_cannot_be_marked_are_not_touched(world, hands, note, monkeypatch):  # noqa: F811
    note["AXValue"], note.counts = MAIL, lambda start: 0  # it always marks the beginning
    screen, field = on_the_map(hands, "Note")
    with pytest.raises(RuntimeError, match="does not let me mark"):
        hands.replace(screen, field, "lundi", "mardi")
    with pytest.raises(RuntimeError, match="not in that text"):
        hands.replace(screen, field, "vendredi", "mardi")
    assert note["AXValue"] == MAIL and not any(e.get("text") for e in world.events)


def test_a_page_has_marks_of_its_own(hands, world, monkeypatch):  # noqa: F811
    """A mail in a browser: macOS counts from the beginning of the page there."""
    ax, first = sys.modules["ApplicationServices"], 7
    page = node("AXWebArea", "Message", (0, 0, 500, 400), AXFocused=True, settable=("AXValue",))
    page["text"] = "Lunch on Monday with Ann"
    world.app["AXFocusedWindow"]["AXChildren"] = [page]
    world.app["AXFocusedUIElement"] = page
    answers = {
        "AXTextMarkerRangeForUIElement": lambda el: (first, first + len(page["text"])),
        "AXIndexForTextMarker": lambda mark: mark,
        "AXTextMarkerForIndex": lambda index: index,
        "AXTextMarkerRangeForUnorderedTextMarkers": tuple,
        "AXStringForTextMarkerRange": lambda marks: page["text"][marks[0] - first : marks[1] - first],
    }
    monkeypatch.setattr(ax, "AXTextMarkerRangeCopyStartMarker", lambda marks: marks[0], raising=False)
    monkeypatch.setattr(ax, "AXUIElementCopyParameterizedAttributeValue", lambda e, n, about, _: (0, answers[n](about)))

    def put(e, name, value):
        if not name.endswith("MarkerRange"):
            return 1  # the marks of a field are unknown here
        e[name] = value
        return 0

    monkeypatch.setattr(ax, "AXUIElementSetAttributeValue", put)
    screen, field = on_the_map(hands, "Message")
    assert field.role == "textarea" and field.text == page["text"]
    hands.replace(screen, field, "Monday", "Tuesday")
    assert page["AXSelectedTextMarkerRange"] == (first + 9, first + 15)
    assert "".join(e.get("text") or "" for e in world.events if e.get("down")) == "Tuesday"


def test_a_signature_goes_under_and_a_greeting_above(hands, note, world):  # noqa: F811
    note["AXValue"] = "See you there"
    screen, field = on_the_map(hands, "Note")
    hands.type(screen, field, "Hello Ann,\n", top=True)
    assert [e["key"] for e in world.events if e.get("down") and "key" in e][0] == 126  # to the top, and then the text


@pytest.fixture
def slider(world, monkeypatch):  # noqa: F811
    """`how`: what the app of the slider lets us do."""
    ax, quartz, H = (sys.modules[n] for n in ("ApplicationServices", "Quartz", "echodive.mac.hands"))
    monkeypatch.setattr(H, "SLIDES", 0.03)

    def make(how, value=20.0, ends=(0.0, 600.0), box=(100, 300, 600, 10), told=None):
        it = node("AXSlider", "Seek", box, AXValue=value, AXMinValue=ends[0], AXMaxValue=ends[1], settable=("AXValue",))
        it["actions"] = ["AXIncrement", "AXDecrement"] if "steps" in how else []
        world.app["AXFocusedWindow"]["AXChildren"] = [it]

        def put(e, name, to):
            if name != "AXValue" or "value" in how:
                e[name] = to
            return 0  # a page says yes, and then nothing moves

        def act(e, action):
            e["AXValue"] = min(max(e["AXValue"] + (5 if action == "AXIncrement" else -5), ends[0]), ends[1])
            return 0

        def post(tap, event):
            world.events.append(event)
            if "line" in how and "at" in event and "clicks" in event:
                x, y = event["at"]
                part = (x - box[0]) / box[2] if box[2] > box[3] else (box[1] + box[3] - y) / box[3]
                it["AXValue"] = ends[0] + part * (ends[1] - ends[0])

        monkeypatch.setattr(ax, "AXUIElementSetAttributeValue", put)
        monkeypatch.setattr(ax, "AXUIElementPerformAction", act)
        monkeypatch.setattr(quartz, "CGEventPost", post)
        return it

    return make


def test_a_slider_that_takes_a_value(world, hands, slider):  # noqa: F811
    sound = slider("value", 20.0, (0.0, 100.0))
    screen, el = on_the_map(hands, "Seek")
    assert el.role == "slider" and el.limits == (0.0, 100.0)
    assert hands.set(screen, el, "40") == "40" and sound["AXValue"] == 40 and world.events == []


def test_the_line_of_a_video_is_clicked_at_the_right_moment(world, hands, slider):  # noqa: F811
    """Its value can be set, says the page, but nothing happens then."""
    video = slider("line")
    video["AXValueDescription"] = "9 minutes of 10 minutes"
    screen, el = on_the_map(hands, "Seek")
    assert hands.set(screen, el, "9:00") == "9 minutes of 10 minutes"
    assert abs(video["AXValue"] - 540) < 2 and abs(world.events[-1]["at"][0] - 640) < 2


def test_a_slider_that_stands_upright_begins_at_the_bottom(hands, slider):  # noqa: F811
    sound = slider("line", 10.0, (0.0, 100.0), (50, 100, 10, 200))
    screen, el = on_the_map(hands, "Seek")
    hands.set(screen, el, "75%")
    assert abs(sound["AXValue"] - 75) < 2


def test_a_slider_with_only_small_steps(hands, slider):  # noqa: F811
    sound = slider("steps", 20.0, (0.0, 100.0))
    screen, el = on_the_map(hands, "Seek")
    hands.set(screen, el, "+20")
    assert sound["AXValue"] == 40


def test_a_slider_that_does_not_move_is_no_success(hands, slider):  # noqa: F811
    slider("nothing")
    screen, el = on_the_map(hands, "Seek")
    with pytest.raises(RuntimeError, match="it is at 20 now, and not at 540"):
        hands.set(screen, el, "9:00")


def test_what_is_at_a_place(world, hands, monkeypatch):  # noqa: F811
    ocr = sys.modules["echodive.mac.hands"].ocr
    monkeypatch.setattr(ocr, "words_at", lambda picture, at: "Pay 20 euros")
    screen = hands.look()
    world.under = world.save
    assert hands.what_is_at(screen, (20, 20), "the save button") is screen.find(1)  # it has a number
    world.under = node("AXImage", "", (300, 300, 40, 40), AXDescription="card")
    place = hands.what_is_at(screen, (320, 320), "the red card")
    assert (place.role, place.label, place.also) == ("place", "the red card", "card / Pay 20 euros")
    assert hands.still_there(place)
    world.under = node("AXImage", "", (300, 300, 40, 40))
    assert not hands.still_there(place)  # something else came there
    world.under = node("AXButton", "Pay", pid=99)
    with pytest.raises(RuntimeError, match="another app"):
        hands.what_is_at(screen, (320, 320))


def test_the_place_of_the_cursor(world, hands):  # noqa: F811
    screen = hands.look()
    assert hands.cursor(screen) is None
    world.app["AXFocusedUIElement"] = world.body
    assert hands.cursor(screen) is screen.find(2)
    world.app["AXFocusedUIElement"] = node("AXGroup", "", (5, 5, 90, 90))  # a page that is drawn
    place = hands.cursor(screen)
    assert place.role == "place" and place.cursor and not place.secure
    editor = node("AXTextArea", "Body", AXValue="Dear Ann", settable=("AXValue",))
    world.app["AXFocusedUIElement"] = editor
    assert hands.cursor(screen).role == "textarea" and hands.cursor(screen).text == "Dear Ann"
    editor["AXSubrole"] = "AXSecureTextField"
    assert hands.cursor(screen).secure and not hands.cursor(screen).text


def test_the_list_that_you_mean_goes_by(world, hands):  # noqa: F811
    rows = [node("AXRow", f"Mail {n}", (0, 100 + 40 * n, 200, 40)) for n in range(5)]
    text = [node("AXButton", "Reply", (400, 150, 60, 20))]
    world.app["AXFocusedWindow"]["AXChildren"] = [
        node("AXScrollArea", "", (0, 100, 200, 400), rows), node("AXScrollArea", "", (300, 100, 480, 400), text),
    ]  # fmt: skip
    screen = hands.look()
    world.mouse = (500, 300)
    hands.scroll(screen, "down")  # the mouse is on the text already
    assert not any("at" in e for e in world.events)
    down = sum(e["scroll"] for e in world.events)
    assert -400 < down < -200
    world.events.clear()
    hands.scroll(screen, "up", next(e for e in screen.elements if e.label == "Mail 1"))
    assert world.events[0]["at"] == (100, 300) and sum(e["scroll"] for e in world.events[1:]) > 200


def test_no_picture_without_your_leave(world, hands, monkeypatch):  # noqa: F811
    eyes = sys.modules["echodive.mac.hands"].eyes
    monkeypatch.setattr(eyes, "picture", lambda screen: "a picture")
    monkeypatch.setattr(eyes, "close_up", lambda screen, rect: b"dots")
    screen, button = hands.look(), Element(1, "button", "Play", rect=(10, 10, 40, 40))
    assert hands.picture(screen) is None and hands.words(screen) == [] and hands.close_up(screen, button) == b""
    world.may_see = True
    assert hands.picture(screen) == "a picture" and hands.close_up(screen, button) == b"dots"
    for el in (Element(2, "command", "File > New"), Element(3, "textfield", "Pin", secure=True, rect=(1, 1, 9, 9))):
        assert hands.close_up(screen, el) == b""
    screen.hidden = True  # a password app
    assert hands.picture(screen) is None and hands.words(screen) == [] and hands.close_up(screen, button) == b""
