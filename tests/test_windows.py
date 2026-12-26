"""The parts for Windows, tried on any computer. The windows in here say what real ones said of themselves, on Windows
Server 2025 and on Windows 11."""

import contextlib
import importlib
import threading
import types

import pytest

from echodive import system
from echodive.brains import command
from echodive.config import _default, defaults
from echodive.core import gate
from echodive.core.language import Move, shortcut
from echodive.core.question import Question
from echodive.core.screen import Element, Screen
from echodive.win import api, apps, hands, keys, sonar, uia


@pytest.fixture(autouse=True)
def on_a_pc(monkeypatch):
    monkeypatch.setattr(system, "HERE", system.WINDOWS)
    monkeypatch.setattr(keys, "_here", dict)


def n(kind, name="", box=(0, 0, 0, 0), *inside, can="", **more):
    """One thing of a window. `can`: what it can do, as Windows says it."""
    return uia.Node(kind, name, box, can=frozenset(can.split()), inside=list(inside), **more)


def seen(*roots, app="Notepad", bounds=(130, 130, 768, 519), browser=False, **around):
    screen = Screen(app, 7, "", bounds=bounds, browser=browser)
    sonar.fill(screen, [(root, sonar.Around(bounds, **around)) for root in roots])
    return screen


def lines(screen):
    return [f"{e.role} {e.label}" for e in screen.elements]


def the(screen, label, role=None):
    return next(e for e in screen.elements if e.label == label and role in (None, e.role))


TITLE_BAR = [
    n("Button", "Minimize", (751, 131, 47, 30), id="Minimize-Restore", can="Invoke"),
    n("Button", "Maximize", (798, 131, 46, 30), id="Maximize-Restore", can="Invoke"),
    n("Button", "Close", (844, 131, 47, 30), id="Close", can="Invoke"),
]
NOTEPAD = [
    n("Document", "Text Editor", (138, 181, 752, 437),
      n("ScrollBar", "Vertical", (873, 181, 17, 420), n("Button", "Line up", (873, 181, 17, 17), can="Invoke")),
      toolkit="Win32", value="Dear Sam\r\nsee you", fixed=False, focused=True, can="Value Text Scroll"),
    n("StatusBar", "Status Bar", (138, 618, 752, 23), n("Text", "  Ln 1, Col 1", (462, 620, 138, 21))),
    n("TitleBar", "", (154, 133, 736, 28),
      n("MenuBar", "System", (138, 138, 22, 22), n("MenuItem", "System", (138, 138, 22, 22), can="ExpandCollapse"),
        id="SystemMenuBar"), *TITLE_BAR),
    n("MenuBar", "Application", (138, 161, 752, 19),
      n("MenuItem", "File", (138, 161, 32, 19), letter="Alt+f", opened=uia.FOLDED, can="Invoke ExpandCollapse")),
]  # fmt: skip


# reading a window
@pytest.mark.parametrize("name", "api app apps bar check computer eyes hands keys sonar uia".split())
def test_every_part_can_be_read_on_every_computer(name):
    if name in ("app", "bar"):
        pytest.importorskip("tkinter")
    importlib.import_module(f"echodive.win.{name}")


def test_notepad():
    screen = seen(n("Window", "Untitled - Notepad", (130, 130, 768, 519), *NOTEPAD))
    assert lines(screen) == [
        "textarea Text Editor", "button minimize window", "button maximize window", "button close window", "menu File",
    ]  # fmt: skip
    text = the(screen, "Text Editor")
    assert text.text == "Dear Sam\nsee you" and text.cursor
    assert the(screen, "File").keys == "alt+f" and the(screen, "close window").keys == "alt+f4"
    assert screen.texts == ["Ln 1, Col 1"]


def test_an_open_menu_tells_its_shortcuts():
    entry = {"can": "Invoke"}
    menu = n("Menu", "File", (138, 180, 237, 200),
             n("MenuItem", "Save", (141, 249, 231, 22), letter="s", keys="Ctrl+S", **entry),
             n("MenuItem", "Exit", (141, 355, 231, 22), letter="x", **entry), toolkit="Win32")  # fmt: skip
    screen = seen(menu, above=True)
    assert [(e.role, e.label, e.keys) for e in screen.elements] == [
        ("menuitem", "Save", "ctrl+s alt+s s"), ("menuitem", "Exit", "alt+x x"),
    ]  # fmt: skip


def test_a_shortcut_that_does_not_save_is_asked_about(diver):
    asks = n("Window", "Notepad", (347, 260, 334, 134),
             n("Button", "Save", (421, 359, 72, 23), id="CommandButton_6", letter="Alt+S", focused=True, can="Invoke"),
             n("Button", "Don't Save", (499, 359, 92, 23), id="CommandButton_7", letter="Alt+n", can="Invoke"),
             n("Button", "Cancel", (597, 359, 72, 23), id="CommandButton_2", can="Invoke"))  # fmt: skip
    screen = seen(asks, dialog=True)
    assert the(screen, "Don't Save").keys == "alt+n n" and the(screen, "Save").keys == "alt+s s enter space"
    d = diver([])
    for move in (Move("click", 2), Move("press", text="alt+n"), Move("press", text="n")):
        assert d.verdict(move, screen)[0] == gate.ASK, move
    assert d.verdict(Move("click", 3), screen)[0] == gate.OK


def page(*things, toolkit="Chrome", **more):
    return n("Document", "Shop", (22, 90, 980, 608), *things, toolkit=toolkit, value="https://shop.example/", **more)


def test_a_page_in_edge():
    web = {"toolkit": "Chrome"}
    tab = n("TabItem", "Shop - Memory usage - 23.9 MB", (50, 10, 256, 41), can="SelectionItem", chosen=True, **web)
    things = [
        n("Text", "Name ", (30, 206, 43, 18), **web),
        n("Edit", "Name", (72, 205, 178, 22), fixed=False, can="Value Text", **web),
        n("Edit", "Find", (286, 205, 178, 22), aria="searchbox", fixed=False, can="Value Text", **web),
        n("Edit", "Secret", (511, 205, 178, 22), secret=True, value="•••", fixed=False, can="Value Text", **web),
        n("Edit", "Message", (752, 169, 169, 52), more="multiline=true", fixed=False, value="one", can="Value", **web),
        n("Edit", "Fixed", (30, 262, 177, 22), value="nobody", fixed=True, can="Value Text", **web),
        n("Group", "A row that you can press", (30, 283, 964, 19), can="Invoke", **web),
        n("Slider", "Seek slider", (30, 369, 300, 13), value="0 minutes 42 seconds", at=42.0, high=634.0,
          can="RangeValue Value", **web),
        n("Button", "Below", (30, 900, 60, 20), can="Invoke", **web),
    ]  # fmt: skip
    screen = seen(
        n("Pane", "", (0, 0, 1024, 720), tab, page(*things)),
        app="Microsoft Edge",
        bounds=(0, 0, 1024, 720),
        browser=True,
    )  # noqa: E501
    assert screen.page == "https://shop.example/"
    assert lines(screen) == [
        "radio Shop", "textfield Name", "searchfield Find", "textfield Secret", "textarea Message",
        "item A row that you can press", "slider Seek slider",
    ]  # fmt: skip
    assert the(screen, "Secret").secure and not the(screen, "Secret").text and "•" not in screen.render()
    assert the(screen, "Seek slider").told == "0 minutes 42 seconds"
    assert "nobody" in screen.texts and "Name" not in screen.texts


def test_firefox_lets_you_press_the_words_beside_a_field_too():
    web = {"toolkit": "Gecko"}
    name = n("Edit", "Name", (54, 188, 170, 20), fixed=False, can="Value Text", **web)
    box = n("CheckBox", "Remember me", (16, 358, 13, 13), can="Toggle", toggled=0, **web)
    letter = n("Edit", "Body", (15, 272, 994, 38), n("Text", "Dear all", (17, 274, 52, 18), **web),
               n("Text", "second line", (17, 292, 70, 18), **web), fixed=False, can="Value Text", **web)  # fmt: skip
    things = [
        n("Text", "Name", (8, 188, 216, 20), n("Text", "Name ", (8, 188, 40, 18), **web), name, can="Invoke", **web),
        n("Text", "Remember me", (16, 358, 114, 18), box, can="Invoke", **web), letter,
    ]  # fmt: skip
    top = [n("Button", "", (x, 0, 46, 44), can="Invoke", **web) for x in (886, 932, 978)]
    own = [n("Button", "Close", (1002, 0, 22, 22), id="Close", can="Invoke"),
           n("Button", "Minimize", (958, 0, 22, 22), id="Minimize", can="Invoke")]  # fmt: skip
    root = n("Window", "Shop", (0, 0, 1024, 720), *own, *top, page(*things, toolkit="Gecko"), toolkit="Gecko")
    screen = seen(root, app="Firefox", bounds=(0, 0, 1024, 720), browser=True)
    assert lines(screen) == [
        "button close window", "button minimize window", "textarea Body", "textfield Name", "checkbox Remember me",
    ]  # fmt: skip
    assert [e.id for e in screen.elements] == [1, 2, 3, 4, 5]


def explorer(*rows, address="Address Bar"):
    files = {"toolkit": "DirectUI"}
    arrow = n("Button", "Filter dropdown", (546, 206, 15, 25), can="Invoke", **files)
    head = n("SplitButton", "Name", (290, 206, 272, 25), arrow, can="Invoke", **files)
    return n("Window", "Things - File Explorer", (122, 70, 800, 600),
             n("Edit", address, (240, 110, 400, 32), fixed=False, can="Value Text", toolkit="XAML"),
             n("Edit", "Search Things", (680, 110, 200, 32), n("Text", "Search Things", (690, 118, 90, 16)),
               fixed=False, can="Value Text", toolkit="XAML"),
             n("List", "Items View", (290, 206, 624, 432), n("Header", "Header", (290, 206, 626, 25), head, **files),
               *rows, can="Scroll", **files))  # fmt: skip


def a_file(name, top, *more, **state):
    files = {"toolkit": "DirectUI"}
    return n("ListItem", name, (304, top, 598, 24),
             n("Edit", "Name", (326, top, 236, 19), value=name, fixed=False, can="Value", **files),
             n("Edit", "Type", (706, top, 120, 19), value="Text Document", can="Value", **files), *more,
             can="Invoke SelectionItem Value", value=name, **state, **files)  # fmt: skip


def risky(screen, app="File Explorer"):
    lists = {e.home for e in screen.elements if e.role == "row"}
    return [e.label for e in screen.elements if sonar._starts_programs(e, app, lists)]


def test_the_files():
    screen = seen(explorer(a_file("letter.txt", 237, chosen=True), a_file("list.txt", 265)), app="File Explorer")
    assert lines(screen) == [
        "textfield Address Bar", "textfield Search Things", "row letter.txt", "row list.txt", "button Name",
    ]  # fmt: skip
    assert the(screen, "letter.txt").value == "selected"
    assert risky(screen) == ["Address Bar"]  # what you write there can start any program


def test_a_new_name_for_a_file_starts_nothing():
    field = n(
        "Edit", "", (326, 237, 236, 19), value="letter", fixed=False, focused=True, can="Value Text", toolkit="Win32"
    )
    root = explorer(a_file("letter.txt", 237), a_file("list.txt", 265))
    root.parts[2].parts.append(field)
    screen = seen(root, app="File Explorer")
    assert any(e.cursor for e in screen.elements) and risky(screen) == ["Address Bar"]


def test_the_menu_of_a_right_click_is_drawn_twice():
    def popup(moved):
        names = ("Open", "Cut", "Delete")
        entries = [
            n("MenuItem", name, (500, 300 + 30 * k + moved, 200, 28), can="Invoke") for k, name in enumerate(names)
        ]
        return n("Pane", "", (490, 290 + moved, 220, 110), *entries, toolkit="XAML")

    assert lines(seen(popup(0), popup(5), above=True)) == ["menuitem Open", "menuitem Cut", "menuitem Delete"]


def test_firefox_leaves_out_where_a_line_ends():
    """This is how it describes a letter. Its text would be "Dear allsecond lineSee you there."."""
    f = {"toolkit": "Gecko"}
    text = lambda words, top, left=17: n("Text", words, (left, top, 50, 20), **f)  # noqa: E731
    line = lambda top, *parts: n("Group", "", (17, top, 990, 20), *parts, **f)  # noqa: E731
    parts = (line(271, text("Dear all", 271)), line(291), line(311, text("second line", 311)),
             line(331, text("See ", 331), n("Hyperlink", "you", (60, 331, 30, 20), text("you", 331, 60), **f),
                  text(" there.", 331, 90)))  # fmt: skip
    letter = n("Edit", "Body", (12, 266, 1000, 90), *parts, value="Dear allsecond lineSee you there.", fixed=False,
               can="Value Text", **f)  # fmt: skip
    whole = (0, 0, 1024, 720)
    screen = seen(n("Window", "Mail", whole, letter, **f), app="Firefox", bounds=whole)
    assert screen.elements[0].role == "textarea"
    assert screen.elements[0].text == "Dear all\n\nsecond line\nSee you there."
    name = n("Edit", "Name", (12, 100, 200, 22), text("Ada", 100), value="Ada", fixed=False, can="Value Text", **f)
    screen = seen(n("Window", "Mail", whole, name, **f), app="Firefox", bounds=whole)
    assert screen.elements[0].line() == '[1] textfield "Name" = "Ada"'


def test_an_old_field_is_asked_itself(monkeypatch):
    """What Windows says of it stays the old text when the new one is as long. The field knows, and marks by itself."""
    inside, marks = "at 9 😀\r\nin Rome\r\n\r\nAnn", [0, 0]
    monkeypatch.setattr(api, "kind_of", {5: "Edit", 6: "_WwG", 7: "RichEdit20W"}.get)

    def asks(field, what, size=0, answer=None):
        if what == api.TEXT:
            answer.value = inside
        elif what == api.MARK:
            marks[:] = size, len(inside) + 1 if answer.value == 2**64 - 1 else answer.value or 0
        return len(inside)

    monkeypatch.setattr(api, "_asks", asks)
    monkeypatch.setattr(api, "marked_in", lambda field: tuple(marks))
    monkeypatch.setattr(uia, "_document", lambda node: node.name)
    monkeypatch.setattr(uia, "_said", lambda whole, most: "at 8")
    field = n("Edit", "Time", window=5, toolkit="Win32", can="Value Text", live=object())
    now = uia.flat(inside)
    assert uia.text(field) == uia.written(field) == now
    for words in ("at 9", "😀", "Rome", "Ann", "in Rome\n\nAnn"):
        assert uia.mark(field, words, now[: now.index(words)]) == uia.marked(field) == words
    assert uia.mark(field) == now and marks[0] == 0
    assert uia.mark_between(field, 0, 4) is None
    for other in (6, 7):  # one that would say its title, and one that counts in another way
        field.window = other
        assert uia.text(field) == "at 8"


class Broken(Exception):
    pass


class Live:
    """A part of a window that can be asked for all that it holds, unless something in there does not answer."""

    def __init__(self, name, *parts, broken=False):
        self.name, self.parts, self.broken = name, parts, broken or any(part.broken for part in parts)

    def BuildUpdatedCache(self, wanted):
        if self.broken and wanted == "all":
            raise Broken
        return self

    def GetFirstChildElementBuildCache(self, el, wanted):
        self.ways = dict(zip(el.parts, el.parts[1:], strict=False)) | getattr(self, "ways", {})
        return next(iter(el.parts), None)

    def GetNextSiblingElementBuildCache(self, el, wanted):
        return self.ways.get(el)


def test_a_part_that_does_not_answer_hides_nothing_else(monkeypatch):
    """With the bar of Copilot in Edge, nothing of the page was on the map."""
    page = Live("page", Live("Send"), Live("Name"))
    window = Live("window", Live("tabs"), Live("middle", page, Live("bar", Live("Copilot", broken=True))), Live("foot"))
    asks = types.SimpleNamespace(ElementFromHandleBuildCache=lambda id, wanted: window.BuildUpdatedCache(wanted),
                                 CreateTreeWalker=lambda which: Live("walk"))  # fmt: skip
    every = type("Every", (str,), {"TreeFilter": None})("all")
    monkeypatch.setattr(uia, "_com", lambda: types.SimpleNamespace(asks=asks, seen=every, one="one", errors=(Broken,)))
    monkeypatch.setattr(uia, "_node", lambda el: uia.Node(name=el.name, live=el))
    monkeypatch.setattr(uia, "_parts", lambda el: [uia._node(part) for part in el.parts])

    def names(node):
        return [node.name, *(name for part in node.parts for name in names(part))]

    assert names(uia.window(1)) == ["window", "tabs", "middle", "page", "Send", "Name", "bar", "Copilot", "foot"]


class Late(Broken):
    hresult = uia.TOO_LATE


@pytest.mark.parametrize("before, asked", [
    ((), 1),  # nearly always
    (("late", "all"), 3),
    (("late", "late", "a part", "all"), 5),  # Firefox, a moment after its start
    (("late", "a part", "all", "a part", "all"), 5),  # a page that changes all the time
    (("late",) * 7 + ("slowly",), 8),  # its first answer comes when there is no time for another
    (("broken",), 2),
])  # fmt: skip
def test_an_app_that_does_not_answer_for_a_moment_is_asked_again(monkeypatch, before, asked):
    """Its page would be empty, or the half of its fields would be missing."""
    clock, times = [0.0], []
    everything = Live("window", Live("page", Live("Send"), Live("Name")))
    a_part = Live("window", Live("page"))
    answers = {"all": everything, "slowly": everything, "a part": a_part, "late": Late(), "broken": Broken()}

    def says(id, wanted):
        what = before[len(times)] if len(times) < len(before) else "all"
        times.append(what)
        clock[0] += {"late": 2.0, "slowly": 2.5}.get(what, 0.03)
        if isinstance(answers[what], Exception):
            raise answers[what]
        return answers[what]

    every = type("Every", (str,), {"TreeFilter": None})("all")
    com = types.SimpleNamespace(
        asks=types.SimpleNamespace(ElementFromHandleBuildCache=says), seen=every, one="one", errors=(Broken,)
    )
    monkeypatch.setattr(uia, "_com", lambda: com)
    monkeypatch.setattr(uia, "_node", lambda el: uia.Node(name=el.name, live=el))
    monkeypatch.setattr(uia, "_parts", lambda el: [uia._node(part) for part in el.parts])
    monkeypatch.setattr(uia, "time", types.SimpleNamespace(
        monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)))  # fmt: skip
    assert uia._size(uia.window(1)) == 4 and len(times) == asked
    before = ("late",) * 99  # one that hangs is not waited for much longer
    times.clear()
    clock[0] = 0.0
    assert uia.window(1) is None and clock[0] <= uia.AWAY + 4.1  # two more questions, of two seconds


def test_what_is_too_much_for_a_slow_pc(monkeypatch):
    """All the parts of a long page take it longer than Windows waits. Then only what you see is read, and at once."""
    asked = []

    def says(id, wanted):
        asked.append(wanted)
        if wanted == "all":
            raise Late()
        return Live("window", Live("page"))

    asks = types.SimpleNamespace(ElementFromHandleBuildCache=says)
    com = types.SimpleNamespace(asks=asks, seen="seen", all="all", errors=(Broken,))
    monkeypatch.setattr(uia, "_com", lambda: com)
    monkeypatch.setattr(uia, "_node", lambda el: uia.Node(name=el.name, live=el))
    assert uia.window(1, everything=True).name == "window" and asked == ["all", "seen"]
    lines = types.SimpleNamespace(Length=10**6, GetElement=lambda n: Live(f"line {n}"))
    assert len(uia._parts(types.SimpleNamespace(GetCachedChildren=lambda: lines))) == uia.MOST_PARTS


def test_two_buttons_with_the_same_name():
    def part(name, top):
        return n("Group", name, (375, top, 448, 50), n("Text", name, (433, top + 16, 152, 19)),
                 n("Button", "Add device", (649, top + 9, 130, 32), can="Invoke"), toolkit="XAML")  # fmt: skip

    window = n(
        "Window", "Settings", (40, 32, 816, 641), part("Pair an output device", 271), part("Pair a microphone", 626)
    )
    screen = seen(window, app="Settings", bounds=(40, 32, 816, 641))
    assert lines(screen) == ["button Add device, Pair an output device", "button Add device, Pair a microphone"]


def test_the_window_that_starts_any_program():
    field = n(
        "Edit", "Öffnen:", (91, 581, 280, 22), id="1001", fixed=False, focused=True, can="Value Text", toolkit="Win32"
    )
    box = n("ComboBox", "Öffnen:", (88, 578, 300, 28), field, id=apps.STARTS_ANYTHING, can="ExpandCollapse Value")
    window = api.Window(1, 7, sonar.DIALOG, "Ausführen", (15, 480, 413, 229))
    assert sonar._is_run(window, n("Window", "Ausführen", (15, 480, 413, 229), box))
    assert not sonar._is_run(window, n("Window", "Speichern unter", (15, 480, 413, 229), field))


def read(monkeypatch, root, title="", kind=api.FIREFOX):
    """The text of a window, and how it was asked for: only what can be seen, or everything."""
    asked = []
    monkeypatch.setattr(uia, "window", lambda id, everything=False: asked.append(everything) or root)
    return sonar.Sonar().read(Screen("Browser", window=api.Window(1, 7, kind, title, ()))), asked


def test_only_the_tab_that_you_see_is_read(monkeypatch):
    """Firefox tells what is in the other ones too. But a part of your page that is scrolled away belongs to it."""

    def page(text, *more, **how):
        return n("Document", "", (0, 90, 900, 600), n("Text", text), *more, toolkit="Gecko", **how)

    secret = n("Edit", "Password", (0, 0, 9, 9), n("Text", "abc"), secret=True)
    letter = page("Dear Ann,", page("a part of it", hidden=True), secret)
    root = n("Window", "Mail", (0, 0, 900, 700),
             n("TitleBar", "Mail", (0, 0, 900, 30), n("Text", "of the window")),
             n("Pane", "", (0, 90, 900, 600), page("the news", hidden=True)),
             n("Pane", "", (0, 90, 900, 600), letter))  # fmt: skip
    assert read(monkeypatch, root) == ("Dear Ann,\na part of it", [False, True])


ALL, LEFT, RIGHT = (0, 90, 900, 600), (0, 90, 450, 600), (450, 90, 450, 600)


@pytest.mark.parametrize("title, tabs, there", [
    ("Mail — Firefox", {"News": ALL, "Mail": ALL}, ["Mail"]),
    ("Mail (2) — Firefox", {"Mail (2)": ALL, "Mail": ALL}, ["Mail (2)"]),
    ("Mail — Firefox", {"News": LEFT, "Mail": RIGHT}, ["News", "Mail"]),  # two pages side by side
    ("Firefox", {"News": ALL, "Mail": ALL}, ["News", "Mail"]),  # nobody knows which one it is
    ("Mail — Firefox", {"": ALL, "Mail": ALL}, ["Mail"]),
    ("shop.example — Firefox", {"News": ALL, "": ALL}, [""]),  # a page without a title
])  # fmt: skip
def test_the_tab_that_you_have_just_left(monkeypatch, title, tabs, there):
    """Firefox still counts it as seen for a third of a second, and its buttons were on the map beside the new ones."""

    def window(id=1, everything=False):
        pages = [n("Document", name, box, n("Text", f"in {name}", box), n("Button", f"of {name}", box, can="Invoke"),
                   toolkit="Gecko") for name, box in tabs.items()]  # fmt: skip
        return n("Window", title, (0, 0, 900, 700), *(n("Pane", "", page.box, page) for page in pages))

    assert read(monkeypatch, window(), title)[0].split("\n") == [f"in {name}".strip() for name in there]
    monkeypatch.setattr(uia, "window", window)
    root = sonar.Sonar()._read(api.Window(1, 7, api.FIREFOX, title, (0, 0, 900, 700)))
    assert lines(seen(root, app="Firefox", bounds=(0, 0, 900, 700))) == [f"button of {name}".strip() for name in there]


def test_a_long_page_is_read_at_once(monkeypatch):
    """Edge and Chrome give the text of a page in one piece. To ask for its thousand parts took a slow PC 13 seconds."""

    def shop(text):
        page = n("Document", "Shop", (0, 90, 900, 600), n("Text", "part by part"), toolkit="Chrome", value=text)
        return n("Window", "Shop", (0, 0, 900, 700), n("Pane", "", (0, 90, 900, 600), page), toolkit="Chrome")

    chrome = "Chrome_WidgetWin_1"
    assert read(monkeypatch, shop("all of it"), kind=chrome) == ("all of it", [False])
    assert read(monkeypatch, shop(""), kind=chrome) == (
        "part by part",
        [False, True],
    )  # it does not say it in one piece


def test_the_start_menu_can_start_everything():
    field = n("Edit", "Search box", (112, 60, 700, 40), fixed=False, can="Value Text", toolkit="XAML")
    power = n("MenuItem", "Shut down", (700, 600, 100, 30), can="Invoke", toolkit="XAML")
    screen = seen(n("Window", "Search", (112, 36, 800, 684), field, power), app=apps.START, bounds=(112, 36, 800, 684))
    assert risky(screen, apps.START) == ["Search box", "Shut down"]


def test_an_app_of_the_store_first_shows_only_its_name():
    bar = n("Window", "Calculator", (640, 64, 188, 32), *TITLE_BAR, id="TitleBar")
    root, frame = n("Window", "Calculator", (87, 64, 320, 500), bar), api.Window(1, 7, api.FRAME, "Calculator", ())
    assert sonar._may_take(root, frame) == sonar.SHOWS_ITS_NAME
    root.parts.append(n("Window", "Calculator", (87, 64, 320, 500), n("Button", "Seven", (100, 400, 60, 50))))
    assert not sonar._may_take(root, frame)


def test_an_app_that_answers_slowly(monkeypatch):
    """Firefox is busy when it has just started, and half of its page was missing. What came along with the window is on
    the map, and after a while nothing more is asked."""
    clock, asked = [0.0], []

    @uia._quiet
    def document(node):
        asked.append(node.name)
        clock[0] += 1

    def slow_field(window, most):
        asked.append(window)
        clock[0] += 1

    now = types.SimpleNamespace(monotonic=lambda: clock[0])
    monkeypatch.setattr(uia, "_document", document)
    monkeypatch.setattr(uia, "time", now)
    monkeypatch.setattr(api, "is_field", lambda window: True)
    monkeypatch.setattr(api, "has_lines", lambda window: False)
    monkeypatch.setattr(api, "written_in", slow_field)
    how = {"fixed": False, "can": "Value Text", "live": object()}
    for toolkit in ("Gecko", "Win32"):
        fields = [n("Edit", f"{toolkit} {at}", (140, 200 + 20 * at, 90, 19), toolkit=toolkit, window=at + 1, **how)
                  for at in range(9)]  # fmt: skip
        fields[8].value = "written before"
        screen = seen(n("Window", "Shop", (130, 130, 768, 519), *fields, n("Button", "Send", (140, 420, 90, 19))))
        assert len(screen.elements) == 10 and the(screen, f"{toolkit} 8").text == "written before"
        assert len(asked) <= 3
        asked.clear()
        assert uia.text(fields[0]) == "" and asked  # and later it is asked again
        asked.clear()


def test_what_an_empty_place_to_write_is_called_is_no_text(monkeypatch):
    said = {}
    monkeypatch.setattr(uia, "_document", lambda node: node.name)
    monkeypatch.setattr(uia, "_said", lambda whole, most: said[whole])
    chat = n("Edit", "Chat", can="Value Text", toolkit="Chrome", live=object())
    said["Chat"] = "Chat"
    assert uia.text(chat) == ""
    said["Chat"] = "Chat with Ann"
    assert uia.text(chat) == "Chat with Ann"


@pytest.mark.parametrize("inside, has_a_page, waits", [
    ([page()], True, True),  # its page is empty
    ([n("Button", "Reload", toolkit="Chrome")], True, True),  # or is not there at all yet
    ([page(n("Text", "Hi"))], True, False),
    ([n("Button", "Small", toolkit="Chrome")], False, False),  # a small window of a browser, without a page
    ([n("Window", "Says", (0, 0, 9, 9), n("Button", "Cancel"), aria="dialog", toolkit="Chrome")], True, False),
    (NOTEPAD, False, False),
])  # fmt: skip
def test_a_browser_that_says_nothing_yet(monkeypatch, inside, has_a_page, waits):
    monkeypatch.setattr(api, "has_a_page", lambda window: has_a_page)
    window = api.Window(1, 7, "Chrome_WidgetWin_1", "Shop", (0, 0, 9, 9))
    assert sonar._may_take(n("Window", "Shop", (0, 0, 9, 9), *inside), window) == (sonar.WAKES_UP if waits else 0)


def test_an_empty_page_is_waited_for_once(monkeypatch):
    """One that stays empty must not cost three seconds at each look. But the next page gets its time again."""
    clock, full_at = [0.0], [0.0]
    edge = api.Window(1, 7, "Chrome_WidgetWin_1", "Shop", (0, 0, 900, 700))
    for part, does in {
        (uia, "window"): lambda id, everything=False: n(
            "Window", "Shop", edge.box, page(*([n("Text", "Hi")] if clock[0] >= full_at[0] else []))
        ),
        (sonar, "time"): types.SimpleNamespace(
            monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)
        ),
    }.items():
        monkeypatch.setattr(*part, does)
    mine, took = sonar.Sonar(), []
    for empty_for in (99, 99, 0, 1, 99):
        start, full_at[0] = clock[0], clock[0] + empty_for
        assert mine._read(edge)
        took.append(clock[0] - start)
    assert took == pytest.approx([sonar.WAKES_UP, 0, 0, 1, sonar.WAKES_UP], abs=0.11)


@pytest.mark.parametrize(
    "kinds, shown, has_one",
    [
        (("Chrome_WidgetWin_1", "Chrome_RenderWidgetHostHWND"), True, True),
        (("Chrome_WidgetWin_1", "Chrome_RenderWidgetHostHWND"), False, False),  # an app keeps one that you do not see
        ((api.FIREFOX,), True, True),
        (("Notepad", "Edit"), True, False),
    ],
)
def test_does_a_window_show_a_page(monkeypatch, kinds, shown, has_one):
    monkeypatch.setattr(api, "kind_of", lambda window: kinds[window - 1])
    monkeypatch.setattr(api, "user32", types.SimpleNamespace(
        IsWindowVisible=lambda part: shown,
        EnumChildWindows=lambda window, one, _: [one(part, 0) for part in range(window + 1, len(kinds) + 1)],
    ))  # fmt: skip
    assert api.has_a_page(1) == has_one


@pytest.mark.parametrize("empty", [0, 1])
def test_a_menu_of_a_browser_is_read_at_once(monkeypatch, empty):
    """Edge draws its menus like a page, but no page ever comes in them."""
    clock, asked = [0.0], []
    edge = api.Window(1, 7, "Chrome_WidgetWin_1", "Shop", (0, 0, 900, 700))
    menu = api.Window(2, 7, "Chrome_WidgetWin_1", "", (200, 400, 90, 60))
    rows = [n("ListItem", name, (200, 400 + 20 * at, 90, 20), can="SelectionItem", toolkit="Chrome") for at, name in
            enumerate(("Small", "Large"))]  # fmt: skip

    def says(id, everything=False):
        asked.append(id)
        if id == edge.id:
            return n("Window", "Shop", edge.box, page(n("Text", "Hi", (9, 90, 40, 20))))
        return n("Pane", "", menu.box, *(rows if asked.count(id) > empty else ()), toolkit="Chrome")

    for part, does in {
        (uia, "window"): says, (api, "front"): lambda: edge, (api, "above"): lambda window: [menu],
        (api, "is_large"): lambda id: False, (api, "scale"): lambda id: 1.0, (api, "may_touch"): lambda pid: True,
        (apps, "name_of"): lambda window: "Microsoft Edge", (apps, "is_private"): lambda *_: False,
        (apps, "is_browser"): lambda pid: True, (apps, "is_of_windows"): lambda window: False,
        (sonar, "time"): types.SimpleNamespace(
            monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)
        ),
    }.items():  # fmt: skip
        monkeypatch.setattr(*part, does)
    assert {"row Small", "row Large"} <= set(lines(sonar.Sonar().look()))
    assert clock[0] < 0.15 and asked.count(menu.id) == empty + 1


# the hands
def element(role, *can, toolkit="", **more):
    return Element(1, role, "x", ref=n("Button", "x", (0, 0, 9, 9), can=" ".join(can), toolkit=toolkit, **more))


@pytest.mark.parametrize("el, how, way", [
    (element("button", "Invoke"), "click", "Invoke"),
    (element("button", "Invoke"), "right", ""),  # only a real mouse can do that
    (element("checkbox", "Toggle"), "click", "Toggle"),
    (element("radio", "SelectionItem", "Invoke"), "click", "Select"),
    (element("popup", "ExpandCollapse", opened=uia.FOLDED), "click", "Expand"),
    (element("popup", "ExpandCollapse", opened=uia.UNFOLDED), "click", "Collapse"),
    (element("row", "SelectionItem", "Invoke", toolkit="DirectUI"), "click", "Select"),  # a file: this opens nothing
    (element("row", "SelectionItem", "Invoke", toolkit="DirectUI"), "double", "Invoke"),
    (element("textfield", "Invoke"), "click", ""),
    (element("button", "Invoke"), "double", ""),
])  # fmt: skip
def test_the_way_in_which_an_app_presses_it(el, how, way):
    assert hands._by_itself(el, how) == way


@pytest.mark.parametrize("box, toolkit, thought, waits", [
    ("dialog", "Chrome", 0.1, 0.45),  # half a second, and a little more
    ("alertdialog", "Chrome", 2.0, 0.0),  # the brain needed longer than that
    ("dialog", "Gecko", 0.1, 0.0),  # Firefox takes an answer at once
    ("region", "Chrome", 0.1, 0.0),  # a button of the page
    ("dialog", "Win32", 0.1, 0.0),  # Windows takes an answer at once
])  # fmt: skip
def test_the_first_moment_of_a_question_in_a_browser(monkeypatch, box, toolkit, thought, waits):
    """Chrome ignores a press then, without a word, so that nobody agrees by accident."""
    clock, pressed = [0.0], []
    held_by = [n("Pane", "", aria="region", toolkit=toolkit), n("Window", "Says", aria=box, toolkit=toolkit), None]
    for part, does in {
        (uia, "holder"): lambda node: held_by.pop(0),
        (uia, "press"): lambda node, way: pressed.append(clock[0]) or True,
        (hands, "_bring_front"): lambda screen: None, (hands.WinHands, "_point_at"): lambda self, el: el.rect,
        (hands.WinHands, "signs"): lambda self: None, (hands.WinHands, "_pressed"): lambda self: None,
        (api, "user32"): types.SimpleNamespace(GetDoubleClickTime=lambda: 500),
        (hands, "time"): types.SimpleNamespace(monotonic=lambda: clock[0], sleep=lambda s: None),
    }.items():  # fmt: skip
        monkeypatch.setattr(*part, does)
    mine, no = hands.WinHands({}), element("button", "Invoke", toolkit=toolkit)
    mine.sonar = types.SimpleNamespace(look=lambda: Screen("Shop", elements=[no]))
    mine.stopping = types.SimpleNamespace(wait=lambda s: clock.__setitem__(0, clock[0] + s))
    screen = mine.look()
    clock[0] += thought
    assert mine.click(screen, no) and pressed == [pytest.approx(thought + waits)]
    if waits:
        mine.stopping, held_by[:] = threading.Event(), [n("Window", "Says", aria=box, toolkit=toolkit)]
        mine.stopping.set()  # you pressed Esc twice while it waited
        with pytest.raises(RuntimeError, match="stopped"):
            mine.click(mine.look(), no)
        assert len(pressed) == 1


def test_where_a_value_is_on_a_slider():
    el = Element(1, "slider", "Volume", limits=(0, 100))
    assert hands._spot_of(el, (100, 50, 200, 10), 50)[:2] == (199, 54)
    assert hands._spot_of(el, (100, 50, 10, 200), 25)[:2] == (104, 199)  # high ones begin at the bottom


@pytest.mark.parametrize("at, late, moved, asked", [
    (0.0, 0.0, True, [20.0]),  # an app that does it at once
    (0.0, 0.3, True, [20.0]),  # Edge says a moment later that it was scrolled
    (90.0, 0.0, True, [100.0]),  # not further than its end
    (100.0, 0.0, False, []),  # where it is already
    (0.0, 99.0, False, [20.0]),  # it does not do it
])  # fmt: skip
def test_a_page_is_scrolled_once(monkeypatch, at, late, moved, asked):
    """When it says so later, the wheel of the mouse was used too, and half a page went by that nobody had seen."""
    clock, went = [0.0], []

    class Way:
        CurrentVerticallyScrollable, CurrentVerticalViewSize = True, 50.0
        CurrentVerticalScrollPercent = property(lambda self: went[-1] if went and clock[0] >= late else at)
        SetScrollPercent = staticmethod(lambda across, down: went.append(down))

    monkeypatch.setattr(uia, "_way", lambda node, name: Way())
    monkeypatch.setattr(uia, "time", types.SimpleNamespace(
        monotonic=lambda: clock[0], sleep=lambda s: clock.__setitem__(0, clock[0] + s)))  # fmt: skip
    assert uia.scroll(n("Document", can="Scroll"), 0.2) == moved and went == asked
    assert clock[0] <= uia.MOVES + 0.1


@pytest.mark.parametrize("scrolls, wheel", [(3, 0), (25, 0), (None, 4), (99, 4)])
def test_what_scrolls_may_be_far_above(monkeypatch, scrolls, wheel):
    """The word in the middle of a page can lie in thirty boxes. What finds none that scrolls uses the wheel."""
    turned, high = [], range(100)
    pretend = {
        (hands, "_bring_front"): lambda screen: None,
        (uia, "thing_at"): lambda x, y: high[0],
        (uia, "holder"): lambda part: high[part + 1],
        (uia, "scroll"): lambda part, far: part == scrolls,
        (api, "move"): lambda x, y: None,
        (api, "mouse"): lambda how, data: turned.append(data),
        (api, "scale"): lambda window: 1.0,
        (hands.time, "sleep"): lambda seconds: None,
    }
    for (where, name), does in pretend.items():
        monkeypatch.setattr(where, name, does)
    mine = hands.WinHands({})
    monkeypatch.setattr(mine, "wait_for_owner", lambda stopping: None)
    mine.scroll(Screen("Mail", bounds=(0, 0, 800, 600), window=api.Window(1, 7, "", "", ())), "down")
    assert turned == [-api.NOTCH] * wheel


@pytest.mark.parametrize("began, ours", [(5, {50, 40, 30}), (99, {50, 40})])
def test_the_programs_that_started_us(monkeypatch, began, ours):
    """The number of a program that has ended is given to another one, and that one may be quit."""
    programs = [(50, 40, "python.exe"), (40, 30, "cmd.exe"), (30, 20, "launcher.exe"), (20, 0, "Explorer.EXE")]
    more = iter(programs)

    def one(_, program):
        p, row = program._obj, next(more, None)
        p.pid, p.parent, p.exe = row or (0, 0, "")
        return bool(row)

    monkeypatch.setattr(api, "kernel32", types.SimpleNamespace(
        CreateToolhelp32Snapshot=lambda *_: 1, Process32FirstW=one, Process32NextW=one, CloseHandle=lambda _: None,
        GetConsoleWindow=lambda: None))  # fmt: skip
    monkeypatch.setattr(api, "os", types.SimpleNamespace(getpid=lambda: 50))
    monkeypatch.setattr(api, "_began", {50: 12, 40: 11, 30: began, 20: 1}.get)
    assert api.we_run_in.__wrapped__() == ours


@pytest.mark.parametrize("stopped", [False, True])
def test_a_shortcut_is_held_for_a_moment(monkeypatch, stopped):
    """Else the newest apps see the letter when ctrl is up again, and write it. Whatever happens, no key stays down."""
    went = []

    def sleep(seconds):
        went.append(seconds)
        if stopped:
            raise KeyboardInterrupt

    monkeypatch.setattr(api, "user32", types.SimpleNamespace(MapVirtualKeyW=lambda code, how: 0))
    monkeypatch.setattr(api, "time", types.SimpleNamespace(sleep=sleep, monotonic=lambda: 0.0))
    monkeypatch.setattr(api, "send", lambda *keys: went.append([(k.key.code, bool(k.key.how & api.UP)) for k in keys]))
    ctrl, a, enter = 0x11, 0x41, 0x0D
    with pytest.raises(KeyboardInterrupt) if stopped else contextlib.nullcontext():
        api.press(keys.find("ctrl+a"))
    assert went == [[(ctrl, False), (a, False)], api.HELD, [(a, True), (ctrl, True)]]
    went.clear()
    api.press(keys.find("enter"))
    assert went == [[(enter, False), (enter, True)]]


@pytest.mark.parametrize("app, toolkit, kind, wants", [
    ("Microsoft Edge", "Chrome", "Chrome_WidgetWin_1", "shift+enter"),
    ("WhatsApp", "XAML", "WinUIDesktopWin32WindowClass", "shift+enter"),
    ("Notepad", "Win32", "Notepad", "enter"),
    ("Notepad", "Win32", sonar.DIALOG, "ctrl+enter"),  # Enter alone presses its button
])  # fmt: skip
def test_a_new_line_sends_nothing(app, toolkit, kind, wants):
    screen = Screen(app, window=api.Window(1, 7, kind, "", (0, 0, 9, 9)))
    el = Element(1, "textarea", "Body", ref=n("Edit", "Body", toolkit=toolkit))
    assert hands._new_line(screen, el) == wants


class Pad:
    """A window with one place to write, which does what a real one does with the keys that reach it."""

    def __init__(self, monkeypatch, text, toolkit="Win32", role="textarea", app="Notepad"):
        self.text, self.start, self.end, self.focused, self.pressed = text, len(text), len(text), False, []
        self.node = n("Document", "Body", (0, 0, 400, 300), toolkit=toolkit, fixed=False, can="Value Text", live=self)
        window = api.Window(1, 7, "Pad", app, (0, 0, 400, 300))
        self.screen = Screen(app, 7, app, [Element(1, role, "Body", rect=self.node.box, ref=self.node)], window=window)
        self.at = self.screen.elements[0]
        for part, does in {
            (uia, "again"): self.now, (uia, "focused"): self.now, (uia, "focus"): self.take,
            (uia, "text"): lambda node: self.text, (uia, "mark"): self.mark, (uia, "mark_between"): lambda *a: None,
            (uia, "same"): lambda a, b: a is b, (api, "write"): self.write, (api, "press"): self.press,
            (api, "front"): lambda: window, (api, "is_on_top"): lambda id: True, (api, "to_front"): lambda id: True,
            (api, "owner_of"): lambda id: 7, (api, "may_touch"): lambda pid: True, (uia, "press"): self.take,
            (hands, "_by_itself"): lambda *a: "Invoke", (hands.WinHands, "signs"): lambda self: None,
        }.items():  # fmt: skip
            monkeypatch.setattr(*part, does)
        monkeypatch.setattr(hands.time, "sleep", lambda s: None)
        self.hands = hands.WinHands({})

    def now(self, node=None):
        self.node.focused = self.focused
        return self.node

    def take(self, *_):
        self.focused = True
        return True

    def mark(self, node, words=None, before=""):
        self.start = 0 if words is None else self.text.find(words, len(before))
        self.end = len(self.text) if words is None else self.start + len(words)
        return self.text[self.start : self.end]

    def write(self, words):
        self.text = self.text[: self.start] + words + self.text[self.end :]
        self.start = self.end = self.start + len(words)

    def press(self, codes):
        key = next(
            name
            for name in ("ctrl+a ctrl+end end ctrl+home delete enter shift+enter".split())
            if keys.find(name) == codes
        )
        self.pressed.append(key)
        if key == "ctrl+a":
            self.start, self.end = 0, len(self.text)
        elif key in ("end", "ctrl+end", "ctrl+home"):
            self.start = self.end = 0 if key == "ctrl+home" else len(self.text)
        else:
            self.write("" if key == "delete" else "\n")


def test_what_is_typed_goes_behind_what_is_there(monkeypatch):
    pad = Pad(monkeypatch, "Dear Sam")
    pad.start = pad.end = 0
    pad.hands.type(pad.screen, pad.at, "\nsee you\nAnn")
    assert pad.text == "Dear Sam\nsee you\nAnn" and "shift+enter" not in pad.pressed
    pad.hands.type(pad.screen, pad.at, "Hello\n", top=True)
    assert pad.text == "Hello\nDear Sam\nsee you\nAnn"


def test_after_a_correction_the_next_words_go_to_the_end(monkeypatch):
    pad = Pad(monkeypatch, "see you at 8 in Rome")
    pad.hands.replace(pad.screen, pad.at, "at 8", "at 9")
    assert pad.text == "see you at 9 in Rome"
    pad.hands.type(pad.screen, pad.at, ", Ann")
    assert pad.text == "see you at 9 in Rome, Ann"
    pad.hands.replace(pad.screen, pad.at, " in Rome", "")
    pad.hands.replace(pad.screen, pad.at, "", "all new")
    assert pad.text == "all new"


def test_the_new_notepad_gets_a_text_in_one_piece(monkeypatch):
    """Letters that come fast get mixed up in there: "there" became "eeeee"."""
    pad, pieces = Pad(monkeypatch, "Dear Sam"), []
    monkeypatch.setattr(api, "kind_of", {5: "RichEditD2DPT", 6: "Edit"}.get)
    monkeypatch.setattr(api, "put_in", lambda field, words: pieces.append((field, words)) or pad.write(words) or True)
    pad.node.window = 5
    pad.hands.type(pad.screen, pad.at, "\nsee you at 8\nAnn")
    pad.hands.replace(pad.screen, pad.at, "at 8", "at 9")
    assert pad.text == "Dear Sam\nsee you at 9\nAnn" and pad.pressed == ["ctrl+end"]
    assert pieces == [(5, "\nsee you at 8\nAnn"), (5, "at 9")]
    for window, fixed in ((6, False), (5, True)):  # an old one takes letters, and one to read only takes nothing
        pad.node.window, pad.node.fixed = window, fixed
        pad.hands.type(pad.screen, pad.at, "!")
        assert len(pieces) == 2
    pad.node.fixed = False
    monkeypatch.setattr(api, "put_in", lambda field, words: False)
    with pytest.raises(RuntimeError, match="does not answer"):
        pad.hands.type(pad.screen, pad.at, "more")


def test_a_piece_for_a_rich_field(monkeypatch):
    got = []

    def asks(field, what, size=0, answer=None, within=0):
        got.append((what, size, answer and answer.value))
        return None if field == 8 else 0

    monkeypatch.setattr(api, "_asks", asks)
    assert api.put_in(5, "one\ntwo") and got[0] == (api.PUT, 1, "one\r\ntwo")  # 1: ctrl+z takes it away again
    assert not api.put_in(8, "one")


def test_a_window_that_comes_while_it_writes_may_have_got_the_last_letters(monkeypatch):
    pad = Pad(monkeypatch, "")
    monkeypatch.setattr(apps, "own_name", lambda window: window.kind)

    def comes(kind):  # with the next letters
        other, write = api.Window(2, 9, kind, "", (0, 0, 200, 90)), pad.write
        monkeypatch.setattr(api, "front", lambda: pad.screen.window)
        monkeypatch.setattr(
            api, "write", lambda words: write(words) or monkeypatch.setattr(api, "front", lambda: other)
        )

    comes("Teams")
    with pytest.raises(RuntimeError, match="another window came"):
        pad.hands.type(pad.screen, pad.at, "hello")
    comes("Notepad")  # a list of suggestions of the same app is fine
    pad.hands.type(pad.screen, pad.at, " Sam")
    assert pad.text == "hello Sam"


CHROME = api.Window(1, 7, "Google Chrome", "News", (0, 0, 800, 600))
TERMINAL = api.Window(3, 9, "Terminal", "Windows PowerShell", (0, 0, 800, 600))


class Opening:
    """An app that is started, and what is in front some seconds later."""

    def __init__(self, monkeypatch, now, later=None, after=0.0):
        self.clock, self.started = 0.0, []

        def front():
            return later if later and self.started and self.clock >= after else now

        def there(**_):
            return list({window.id: window for window in (CHROME, TERMINAL, front()) if window}.values())

        clock = types.SimpleNamespace(monotonic=lambda: self.clock, sleep=self.sleep)
        for part, does in {
            (hands, "time"): clock, (hands, "_start"): lambda name, target: self.started.append(name),
            (api, "front"): front, (api, "windows"): there,
            (apps, "own_name"): lambda window: window.kind, (apps, "open_as"): lambda name: [],
            (apps, "is_terminal"): lambda window: window.kind == "Terminal", (apps, "id_of"): lambda name: name,
            (api, "to_front"): lambda id: True,
        }.items():  # fmt: skip
            monkeypatch.setattr(*part, does)
        self.hands = hands.WinHands({})

    def sleep(self, seconds):
        self.clock += seconds


def test_a_slow_app_gets_time_to_open(monkeypatch):
    its = Opening(monkeypatch, CHROME, api.Window(2, 8, "Notepad", "Untitled", (0, 0, 800, 600)), after=9)
    its.hands.open("Notepad")
    assert its.started == ["Notepad"] and 9 <= its.clock < 9.2


def test_a_page_that_changes_its_title_is_not_the_app_that_opens(monkeypatch):
    its = Opening(monkeypatch, CHROME, api.Window(1, 7, "Google Chrome", "The next song", (0, 0, 800, 600)), after=2)
    with pytest.raises(RuntimeError, match="Notepad has no window yet"):
        its.hands.open("Notepad")


def test_an_app_without_a_window_ends_the_order(monkeypatch):
    """What comes next was meant for it, and would go into the window in front."""
    its = Opening(monkeypatch, CHROME)
    with pytest.raises(RuntimeError, match="Notepad has no window yet"):
        its.hands.open("Notepad")
    assert its.clock > 14
    its.clock, its.hands.stopping = 0.0, threading.Event()
    its.hands.stopping.set()
    with pytest.raises(RuntimeError):
        its.hands.open("Notepad")
    assert its.clock < 1


@pytest.mark.parametrize("now, later", [
    (CHROME, 3),  # a window that was there, behind the others
    (CHROME, 4),  # a new one
    (TERMINAL, 3),  # one more tab in the window in front
    (None, 3),  # and nothing was in front
])  # fmt: skip
def test_the_command_prompt_opens_in_the_terminal(monkeypatch, now, later):
    its = Opening(monkeypatch, now, api.Window(later, 9, "Terminal", "Command Prompt", (0, 0, 800, 600)), after=0.5)
    its.hands.open("Command Prompt")
    assert hands.NO_WINDOW <= its.clock < hands.NO_WINDOW + 0.2


def test_where_you_put_the_cursor_yourself_it_stays(monkeypatch):
    pad = Pad(monkeypatch, "one  three")
    pad.focused, pad.start, pad.end = True, 4, 4
    pad.hands.type(pad.screen, pad.at, "two")
    assert pad.text == "one two three"


def test_a_field_of_one_line_holds_one_thing(monkeypatch):
    pad = Pad(monkeypatch, "50", role="textfield")
    pad.hands.type(pad.screen, pad.at, "70\n")
    assert pad.text == "70" and "enter" not in pad.pressed


def test_a_new_line_in_a_chat_does_not_send_it(monkeypatch):
    pad = Pad(monkeypatch, "", toolkit="Chrome", app="WhatsApp")
    pad.hands.type(pad.screen, pad.at, "one\ntwo")
    assert pad.text == "one\ntwo" and pad.pressed == ["shift+enter"]


def test_nothing_is_written_into_a_password(monkeypatch):
    pad = Pad(monkeypatch, "")
    pad.node.secret = True
    with pytest.raises(RuntimeError, match="password"):
        pad.hands.type(pad.screen, pad.at, "hello")
    assert pad.text == ""


# the keys
@pytest.mark.parametrize("says, is_", [("Ctrl+S", "ctrl+s"), ("Ctrl+Shift+N", "ctrl+shift+n"), ("F5", "f5"),
                                       ("", ""), ("Double-click", "")])  # fmt: skip
def test_a_shortcut_as_a_button_says_it(says, is_):
    assert keys.told(says) == is_


def test_a_german_keyboard():
    names = {"strg": "ctrl", "umschalt": "shift", "entf": "delete"}
    assert keys.told("Strg+Umschalt+N", names) == "ctrl+shift+n" and keys.told("Entf", names) == "delete"


def test_the_codes_of_a_shortcut():
    assert keys.find("ctrl+shift+t") == [(0x11, False), (0x10, False), (0x54, False)]
    assert keys.find("cmd+a") == keys.find("ctrl+a")  # as a model may write it that knows the Mac
    assert keys.find("delete") == [(0x2E, True)]


# what is asked about
@pytest.mark.parametrize("combo, verdict", [
    ("ctrl+a", gate.OK), ("ctrl+shift+t", gate.OK), ("win+e", gate.OK),
    ("alt+f4", gate.ASK), ("win+r", gate.ASK), ("ctrl+shift+delete", gate.ASK), ("ctrl+d", gate.ASK),
])  # fmt: skip
def test_shortcuts(combo, verdict):
    screen = seen(n("Window", "Untitled - Notepad", (130, 130, 768, 519), *NOTEPAD))
    assert gate.check(Move("press", text=shortcut(combo)), screen)[0] == verdict


def test_a_field_that_starts_programs():
    screen = seen(explorer(a_file("a.txt", 237)), app="File Explorer")
    screen.elements[0].risky = True
    verdict, why = gate.check(Move("type", 1, "cmd /c del *"), screen)
    assert verdict == gate.ASK and "start a program" in why


@pytest.mark.parametrize("app", ["Terminal", "Windows PowerShell", "Command Prompt", "Run"])
def test_enter_in_a_terminal(app):
    assert gate.check(Move("press", text="enter"), Screen(app))[0] == gate.ASK


def test_a_terminal_ends_what_runs_in_it():
    assert gate.check(Move("quit", text="Command Prompt"), Screen("Notepad"))[0] == gate.ASK
    assert gate.check(Move("quit", text="Notepad"), Screen("Notepad"))[0] == gate.OK


# the apps
START_MENU = [
    ("Bloc-notes", r"{1AC14E77}\notepad.exe", r"C:\Windows\system32\notepad.exe"),
    ("Explorateur de fichiers", "Microsoft.Windows.Explorer", "::{52205FD8-5DFB-447D-801A-D0B52F2E83E1}"),
    ("Paramètres", "windows.immersivecontrolpanel_cw5n1h2txyewy!microsoft.windows.immersivecontrolpanel", ""),
    ("Calculatrice", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", ""),
    ("Kit", "Kits.Link", r"C:\Windows\explorer.exe"),
    ("Uninstall Git", "Git.Uninstall", r"C:\Program Files\Git\unins000.exe"),
    ("Git Release Notes", "Git.Notes", r"C:\Program Files\Git\ReleaseNotes.html"),
    ("Microsoft Edge", "MSEdge", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
]
CALLED = {"notepad.exe": "Notepad", "explorer.exe": "Windows Explorer", "msedge.exe": "Microsoft Edge"}


@pytest.fixture
def start_menu(monkeypatch):
    names = apps.named_in_all_ways(START_MENU, called=lambda exe: CALLED.get(exe.rpartition("\\")[2], ""))
    monkeypatch.setattr(apps, "installed", lambda: names)
    return names


@pytest.mark.parametrize("said, name", [
    ("Notepad", "Bloc-notes"), ("bloc notes", "Bloc-notes"), ("the notepad", "Bloc-notes"),
    ("the settings", "Paramètres"), ("calculator", "Calculatrice"), ("edge", "Microsoft Edge"), ("photoshop", None),
    ("file explorer", "Explorateur de fichiers"), ("explorer", "Explorateur de fichiers"),
])  # fmt: skip
def test_an_app_has_its_english_name_too(start_menu, said, name):
    assert apps.named(said) == name


def test_what_is_no_app(start_menu):
    assert not {"Uninstall Git", "Git Release Notes", "Windows Explorer"} & set(start_menu)


# the models
MADE_BY_NPM = """@ECHO off
GOTO start
:find_dp0
SET dp0=%~dp0
EXIT /b
:start
SETLOCAL
CALL :find_dp0
endLocal & goto #_undefined_# 2>NUL || title %COMSPEC% & "%_prog%"  "%dp0%\\node_modules\\tool\\{script}" %*
"""


@pytest.mark.parametrize("script", ["cli.js", "claude.exe"])
def test_a_tool_of_npm_gets_every_line_of_the_rules(tmp_path, monkeypatch, script):
    """Its .cmd file would cut them at the first new line."""
    inner = tmp_path / "node_modules" / "tool" / script
    text = MADE_BY_NPM.replace("{script}", script).replace("\\", "/")
    inner.parent.mkdir(parents=True)
    inner.write_text("")
    (tmp_path / "claude.cmd").write_text(text)
    monkeypatch.setattr(
        command, "find", lambda tool: {"claude": str(tmp_path / "claude.cmd"), "node": "/node"}.get(tool)
    )
    monkeypatch.setattr(command, "STARTS", command.re.compile(command.STARTS.pattern.replace(r"\\?", "/?")))
    runs = ["/node"] if script == "cli.js" else []
    got = command.full(["claude", "-p", "one\ntwo"])
    assert [part.replace("\\", "/") for part in got] == [*runs, str(inner).replace("\\", "/"), "-p", "one\ntwo"]


def test_the_rules_speak_of_a_pc():
    from echodive.core import choose, meaning, prompts

    text = system.worded(_default())
    assert "These do nothing on Windows yet" in text and "Screen Recording" not in text
    for part in (prompts, choose, meaning):
        for name, value in vars(part).items():
            if name.strip("_").isupper() and isinstance(value, str):
                said = system.worded(value)
                for word in ("macOS", "Finder", "Safari", "TextEdit", "cmd+", "System Settings"):
                    assert word not in said, (part.__name__, name, word)


def test_who_has_no_model_is_told_what_else_there_is(monkeypatch):
    pytest.importorskip("tkinter")
    from echodive.win import app

    cfg = defaults()
    monkeypatch.setattr(app.brains, "key_for", lambda name, brain: "")
    monkeypatch.setattr(app.brains, "find", lambda tool: "C:/claude.exe" if tool == "claude" else None)
    assert app._others(cfg).endswith("echodive use claude")
    monkeypatch.setattr(app.brains, "find", lambda tool: None)
    assert app._others(cfg) == ""


def test_a_question_in_words():
    yes_or_no = Question(
        "confirm", "", {"what": "Click “Send”", "app": "Mail", "why": "it sends", "written": ["Hi Sam"]}
    )
    title, why, written = yes_or_no.parts
    assert "Send" in title and "sends" in why and "Hi Sam" in written
