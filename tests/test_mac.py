"""The Mac code, against a pretend macOS. `echodive check` tests it for real."""

import os
import subprocess
import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("objc")

from fake_macos import World, install, node, shown  # noqa: E402

import echodive.mac  # noqa: E402
from echodive.config import defaults  # noqa: E402
from echodive.core.screen import Element  # noqa: E402
from echodive.mac.chords import ALT, CMD, CTRL, Chords  # noqa: E402
from echodive.mac.keyboard import MODS, Keyboard  # noqa: E402

FRENCH = {0: "q", 12: "a", 17: "t", 13: "z", 41: "m"}


def test_french_keyboard():
    k = Keyboard(lambda code, state: FRENCH.get(code, "") if state in (0, 1) else "")
    k.refresh()
    assert k.find("cmd+a") == (12, MODS["cmd"])  # code 0 would be cmd+q
    assert k.find("shift+tab") == (48, MODS["shift"])
    with pytest.raises(ValueError):
        k.find("cmd+é")


def test_chords():
    c = Chords()
    assert c.modifiers({CTRL, ALT}, 0) is None and c.tick(0.1) is None
    assert c.tick(0.4) == "talk_start" and c.modifiers({CTRL}, 2) == "talk_end"
    c.modifiers(set(), 2.1)
    c.modifiers({CTRL, ALT}, 3), c.modifiers({CTRL, ALT, CMD}, 3.05)
    assert c.tick(3.5) is None
    assert c.modifiers({CTRL, ALT}, 3.6) == "switch" and c.tick(5) is None


def test_two_taps_switch_the_open_microphone():
    c = Chords()
    seen = [c.modifiers(keys, t) for keys, t in (({CTRL, ALT}, 0), ({ALT}, 0.1), (set(), 0.12))]
    seen += [c.modifiers(keys, t) for keys, t in (({CTRL, ALT}, 0.4), ({ALT}, 0.5), (set(), 0.52))]
    assert seen == [None, None, None, None, "live", None] and c.tick(2) is None
    for start in (10, 13):  # two slow taps are nothing
        c.modifiers({CTRL, ALT}, start)
        assert c.modifiers(set(), start + 0.1) is None


def test_other_shortcuts_are_left_alone():
    c = Chords()
    c.modifiers({CTRL, ALT}, 0)
    c.key(False, 0.1)  # for example a window manager's ctrl+option+arrow
    assert c.tick(1) is None and c.modifiers(set(), 1.1) is None


def test_double_escape():
    c = Chords()
    assert [c.key(True, t) for t in (0, 0.5, 0.7, 3)] == ["quiet", "stop", "quiet", "quiet"]
    assert c.key(False, 4) is None


PARTS = ("ax", "sonar", "ocr", "eyes", "hands", "listener", "dialogs", "witness")


def forget():
    """Drop the modules that were loaded against another pretend Mac."""
    for name in [*sys.modules]:
        part = name.removeprefix("echodive.mac.")
        if name in ("ApplicationServices", "Quartz") or part in PARTS:
            del sys.modules[name]
            if hasattr(echodive.mac, part):
                delattr(echodive.mac, part)


@pytest.fixture
def world(monkeypatch):
    forget()
    w = World()
    install(w)
    monkeypatch.setattr("echodive.mac.keyboard._carbon", lambda: lambda code, state: FRENCH.get(code, ""))
    monkeypatch.setattr("time.sleep", lambda s: None)
    w.save = node("AXButton", "Save", actions=["AXPress"])
    w.body = node("AXTextArea", "", AXValue="hello")
    w.secret = node("AXTextField", "PIN", AXSubrole="AXSecureTextField", AXValue="1234")
    icon = node("AXButton", "", children=[node("AXStaticText", AXValue="Delete note")])
    menu = node("AXMenuBarItem", "File", children=[
        node("AXMenu", box=(0, 0, 0, 0), children=[node("AXMenuItem", "Hidden item")])])  # fmt: skip
    window = node("AXWindow", "My note", (0, 0, 800, 600), [
        w.save, w.body, w.secret, icon, node("AXStaticText", AXValue="Some text"),
        node("AXButton", "Far below", (10, 900, 50, 20)), node("AXButton", "Grey", AXEnabled=False)])  # fmt: skip
    w.app.update(AXFocusedWindow=window, AXMenuBar=node("AXMenuBar", children=[menu]))
    yield w
    forget()


@pytest.fixture
def hands(world):
    from echodive.mac.hands import MacHands

    return MacHands(defaults())


def test_the_map(world, hands):
    screen = hands.look()
    assert [(e.role, e.label) for e in screen.elements] == [
        ("button", "Save"), ("textarea", ""), ("textfield", "PIN"), ("button", "Delete note"), ("menu", "File"),
    ]  # fmt: skip
    assert screen.title == "My note" and screen.texts == ["Some text"]
    assert "1234" not in screen.render() and "hello" in screen.render()


def test_what_this_may_be(world, hands):
    screen = hands.look()
    world.app["AXFocusedUIElement"] = world.body | {"AXSelectedText": " hello "}
    assert hands.meant(screen) == ((400, 300), "hello")
    world.windows = lambda: [shown(8, 2, "Mail", width=500, height=400), shown(7, 1)]
    assert hands.meant(screen) == (None, "hello")  # the mouse is on another window
    world.mouse = 700, 500
    assert hands.meant(screen) == ((700, 500), "hello")
    world.app["AXFocusedUIElement"] = world.secret | {"AXSelectedText": "1234"}
    assert hands.meant(screen) == ((700, 500), "")
    del world.app["AXFocusedUIElement"]
    assert hands.meant(screen) == ((700, 500), "")
    world.app["AXFocusedUIElement"] = world.body | {"AXSelectedText": "hello"}
    screen.hidden = True  # a password app
    assert hands.meant(screen) == (None, "")


def test_password_apps_are_never_read(world, hands):
    world.name = "1Password"
    assert hands.look().render() == "APP 1Password | hidden: password app"


def test_a_button_is_pressed_once_even_when_the_app_answers_late(world, hands):
    screen = hands.look()
    world.press_result = -25204
    assert hands.click(screen, screen.find(1)) == "unsure"
    assert world.pressed == ["Save"] and world.events == []


def test_a_field_without_press_gets_a_real_click(world, hands):
    screen = hands.look()
    hands.click(screen, screen.find(2))
    assert world.events[-1]["at"] == (35, 20) and world.events[-1]["mark"]


def test_the_link_in_a_cell_is_pressed_and_not_the_empty_space_beside_it(world, hands):
    link = node("AXLink", "docs, (Directory)", (12, 200, 40, 16), actions=["AXPress"])
    cell = node("AXCell", "docs, (Directory)", (10, 196, 400, 24), [link])
    lone = node("AXCell", "notes", (10, 230, 400, 24))
    world.app["AXFocusedWindow"]["AXChildren"] += [cell, lone]
    screen = hands.look()
    cells = {e.label: e for e in screen.elements if e.role == "cell"}
    hands.click(screen, cells["docs, (Directory)"])
    assert world.pressed == ["docs, (Directory)"] and world.events == []
    hands.click(screen, cells["notes"])
    assert world.pressed == ["docs, (Directory)"] and world.events[-1]["at"] == (210, 242)


def test_a_second_address_is_added_to_the_first(world, hands):
    to = node("AXTextField", "To", AXValue="ann@example.com, ")
    world.app["AXFocusedWindow"]["AXChildren"].append(to)
    screen = hands.look()
    field = next(e for e in screen.elements if e.label == "To")
    hands.type(screen, field, "bob@example.com")
    assert to["AXSelectedTextRange"].value == (17, 0) and written(world) == "bob@example.com"
    to["AXValue"], screen.app = "ann@example.com", "Mail"
    hands.type(screen, field, "bob@example.com")
    assert written(world).endswith(", bob@example.com")


def written(world):
    return "".join(e.get("text") or "" for e in world.events if e.get("down"))


def test_a_field_of_one_line_holds_one_thing(world, hands):
    amount = node("AXTextField", "Amount", AXValue="100", AXFocused=True)
    world.app["AXFocusedWindow"]["AXChildren"].append(amount)
    screen = hands.look()
    field = next(e for e in screen.elements if e.label == "Amount")
    hands.type(screen, field, "50")
    assert amount["AXSelectedTextRange"].value == (0, 3) and written(world) == "50"  # 50, and not 10050


def test_a_long_text_goes_on_where_you_are_and_never_in_the_middle_of_a_word(world, hands):
    screen = hands.look()
    body, world.body["AXValue"], world.body["AXFocused"] = screen.find(2), "Lunch on Friday with Ann", True
    hands.type(screen, body, "x")
    assert "AXSelectedTextRange" not in world.body  # you put the cursor there
    hands.click(screen, body)
    hands.type(screen, body, " and Bob")
    assert world.body.pop("AXSelectedTextRange").value == (24, 0)  # we did, somewhere in the middle
    hands.click(screen, body)
    hands.press(screen, "cmd+a")
    hands.type(screen, body, "Dinner")
    assert "AXSelectedTextRange" not in world.body  # all of it is marked, and will be replaced


def test_the_end_of_a_long_text_is_on_the_map(world, hands):
    world.body["AXValue"] = text = "milk, eggs, " * 12
    before = hands.look()
    world.body["AXValue"] = text + "and bread"
    after = hands.look()
    assert before.facts() == after.facts() and before.steady() != after.steady()
    assert after.news(before)[0].endswith("now also says “and bread”")
    assert "and bread" in after.render(places=True) and "and bread" not in after.render()


def test_macos_says_where_the_keys_go(world, hands):
    screen = hands.look()
    field = screen.find(2)
    world.app["AXFocusedUIElement"] = field.ref
    assert hands.still_writes_in(screen, field)
    world.app["AXFocusedUIElement"] = node("AXTextArea", "Message")
    assert not hands.still_writes_in(screen, field)
    del world.app["AXFocusedUIElement"]
    assert not hands.still_writes_in(screen, field)


def test_an_approval_sees_the_end_of_a_long_text(world, hands):
    letter = "Hello Ann, thank you for your letter of last week. I read it with my lawyer and we agree. I pay "
    world.body["AXValue"] = letter + "100 euros."
    before = hands.look()
    world.body["AXValue"] = letter + "100000 euros."
    after = hands.look()
    assert before.written() != after.written() and not after.same(before) and "100000" not in after.render()


def test_your_files_pages_and_windows_are_no_commands(world, hands):
    def item(name, *inside, **more):
        return node("AXMenuItem", name, (0, 0, 0, 0), [node("AXMenu", children=inside)] if inside else [], **more)

    def menu(name, *items):
        return node("AXMenuBarItem", name, (0, 0, 40, 20), [node("AXMenu", children=items)])

    pages = [item(f"Page {n}") for n in range(15)]
    places = [item(f"Place {n}", AXMenuItemCmdChar="D") for n in range(15)]
    files = [item(f"letter {n}.pdf") for n in range(25)]
    world.app["AXWindows"] = [node("AXWindow", "Payslip"), node("AXWindow", "Place 3")]
    world.app["AXMenuBar"] = node("AXMenuBar", children=[
        menu("Apple", item("About This Mac")),
        menu("File", item("New"), item("Open Recent", *files)),
        menu("History", item("Home"), item(""), *pages),
        menu("Go", *places),
        menu("Window", item("Zoom"), item(""), item("Payslip")),
    ])  # fmt: skip
    commands = hands.commands(hands.look())
    kept = [e.label for e in commands if not e.yours]
    assert kept[:3] == ["Apple > About This Mac", "File > New", "History > Home"] and kept[-1] == "Window > Zoom"
    assert len(kept) == 4 + 15 and len(commands) == 4 + 15 + 15 + 25 + 1  # the model on this Mac still gets them all


def test_the_windows_of_a_browser_and_the_charts_of_a_table(world, hands):
    def item(name, *inside, **more):
        return node("AXMenuItem", name, (0, 0, 0, 0), [node("AXMenu", children=inside)] if inside else [], **more)

    def menu(name, *items):
        return node("AXMenuBarItem", name, (0, 0, 40, 20), [node("AXMenu", children=items)])

    world.app["AXWindows"] = [node("AXWindow", "Shoes - Google Chrome - Ann"), node("AXWindow", "Move to Rome")]
    world.app["AXMenuBar"] = node("AXMenuBar", children=[
        menu("Apple", item("About This Mac")),
        menu("Insert", item("Chart", *[item(f"Chart {n}") for n in range(14)])),
        menu("Window", item("Zoom"), item("Move"), item(""), item("Shoes"), item("My cancer test")),
    ])  # fmt: skip
    commands = hands.commands(hands.look())
    assert [e.label for e in commands if e.yours] == ["Window > Shoes", "Window > My cancer test"]
    assert len(commands) == 1 + 14 + 4


def test_typing_and_shortcuts(world, hands):
    screen = hands.look()
    hands.type(screen, screen.find(2), "Ça va 🙂, on y va demain")
    assert "".join(e["text"] for e in world.events if e["down"]) == "Ça va 🙂, on y va demain"
    hands.press(screen, "cmd+a")
    assert world.events[-1]["key"] == 12


def test_a_new_search_takes_the_place_of_the_last_one(world, hands):
    old = node("AXTextField", "Search", AXSubrole="AXSearchField", AXValue="ann 🙂")
    world.app["AXFocusedWindow"]["AXChildren"].append(old)
    screen = hands.look()
    hands.type(screen, next(e for e in screen.elements if e.label == "Search"), "bob")
    assert old["AXSelectedTextRange"].value == (0, 6)  # all of it is marked, so typing replaces it
    world.body["AXValue"] = "milk"
    hands.type(screen, screen.find(2), "more")
    assert world.body["AXSelectedTextRange"].value == (4, 0)  # a text of several lines goes on


def test_a_changed_button_is_noticed(world, hands):
    el = hands.look().find(1)
    assert hands.still_there(el)
    world.save["AXTitle"] = "Delete"
    assert not hands.still_there(el)


def test_keys_never_go_to_another_app(world, hands):
    screen = hands.look()
    screen.pid = 99
    with pytest.raises(RuntimeError, match="another window"):
        hands.press(screen, "cmd+a")
    assert world.events == []


def test_the_listener_hears_escape_and_ignores_our_own_keys(world, hands, monkeypatch):
    import Quartz as Q

    from echodive.mac import listener
    from echodive.mac.hands import MARK
    from echodive.mac.listener import Listener

    Q.CGEventGetIntegerValueField = lambda e, f: e.get({Q.kCGEventSourceUserData: "mark"}.get(f, f), 0)
    heard, active = [], []
    ears = Listener(heard.append, active.append)
    escape = {Q.kCGKeyboardEventKeycode: 53}
    for event in (escape | {"mark": MARK}, escape | {"mark": MARK}, escape, escape):
        ears._seen(None, Q.kCGEventKeyDown, event, None)
    assert heard == ["quiet", "stop"] and len(active) == 2
    monkeypatch.setattr(listener, "FLAGS", {CTRL: 1, ALT: 2, CMD: 4})
    ears._seen(None, Q.kCGEventFlagsChanged, {"flags": 3}, None)
    ears._seen(None, Q.kCGEventFlagsChanged, {"flags": 0}, None)
    assert len(active) == 2  # letting go of the talk keys is not work: your order starts at once


class Window:
    """A pretend dialog that stays open until it is closed."""

    returncode, closed = None, False

    def poll(self):
        return self.returncode

    def kill(self):
        self.returncode, self.closed = -9, True

    def wait(self):
        pass


def test_an_answer_from_the_phone_closes_the_dialog(world, hands, monkeypatch):
    from threading import Event

    from echodive.core.question import Question
    from echodive.mac import dialogs

    q, window = Question("confirm", "Send?"), Window()
    monkeypatch.setattr(dialogs, "start", lambda question: window)
    q.put(True)
    hands.ask(q, Event())
    assert q.answer is True and window.closed

    stop, q, window = Event(), Question("confirm", "Send?"), Window()
    stop.set()
    hands.ask(q, stop)
    assert q.answer is None and window.closed


@pytest.mark.parametrize("kind, works, answer, stop, window", [
    ("confirm", True, True, False, False),
    ("confirm", True, False, False, False),
    ("confirm", True, None, True, False),  # Esc Esc
    ("confirm", False, None, False, True),  # it could not be drawn
    ("text", True, None, False, True),  # you have to write something
])  # fmt: skip
def test_the_app_asks_on_its_card(world, hands, monkeypatch, kind, works, answer, stop, window):
    from threading import Event

    from echodive.core.question import Question
    from echodive.mac import dialogs

    class Card:
        shown = closed = False

        def ask(self, question):
            self.shown, self.works = True, works
            if works and answer is not None:
                question.put(answer)

        def close(self):
            self.closed = True

    opened, stopping, question = [], Event(), Question(kind, "Send?")
    if stop:
        stopping.set()
    monkeypatch.setattr(dialogs, "start", lambda question: opened.append(1) or Window())
    monkeypatch.setattr(dialogs, "answer", lambda question, window: "said in the window")
    monkeypatch.setattr(Window, "poll", lambda self: 0)
    hands.card = Card()
    hands.ask(question, stopping)
    assert bool(opened) is window and question.answer == ("said in the window" if window else answer)
    assert hands.card.shown is (kind == "confirm") and hands.card.closed is (not window) and not hands.in_dialog


def test_the_card_goes_away_when_nobody_answers(world, hands, monkeypatch):
    from threading import Event

    from echodive.core.question import Question

    shown = []
    monkeypatch.setattr(sys.modules["echodive.mac.hands"], "SILENCE", 0.01)
    ask, close = lambda question: shown.append("ask"), lambda: shown.append("close")
    hands.card, question = SimpleNamespace(works=True, ask=ask, close=close), Question("confirm", "Send?")
    hands.ask(question, Event())
    assert shown == ["ask", "close"] and question.done and question.answer is None


def test_a_page_says_which_page_it_is_and_only_in_a_browser(world, hands, monkeypatch):
    S = sys.modules["echodive.mac.sonar"]
    advert = node("AXWebArea", AXURL="https://ads.example/1")
    page = node("AXWebArea", "Cats", (0, 0, 800, 600), [advert], AXURL="https://www.youtube.com/watch?v=1")
    world.app["AXFocusedWindow"]["AXChildren"].append(page)
    assert hands.look().page == "" and not hands.look().browser  # a mail or a chat is a page too
    monkeypatch.setattr(S.apps, "is_browser", lambda pid: True)
    screen = S.Sonar().look()
    assert screen.browser and screen.page == "https://www.youtube.com/watch?v=1"
    assert world.app["AXEnhancedUserInterface"] is True  # Chrome hides its content until somebody asks for it


def test_a_slider_says_where_it_is_and_how_far_it_goes(world, hands):
    video = node("AXSlider", "Seek slider", AXValue=42.0, AXMinValue=0, AXMaxValue=1800,
                 AXValueDescription="0 minutes 42 seconds of 30 minutes 0 seconds")  # fmt: skip
    odd = node("AXSlider", "Balance", AXValue=0.5, AXMinValue=1, AXMaxValue=1)
    world.app["AXFocusedWindow"]["AXChildren"] += [video, odd]
    screen = hands.look()
    slider, odd = (next(e for e in screen.elements if e.label == name) for name in ("Seek slider", "Balance"))
    assert slider.value == "42" and slider.limits == (0, 1800) and slider.told.startswith("0 minutes 42 seconds")
    assert odd.value == "0.5" and odd.limits is None


def test_a_long_page_is_read_to_its_end_without_your_passwords(world, hands):
    S = sys.modules["echodive.mac.sonar"]
    window = world.app["AXFocusedWindow"]
    window["AXChildren"] += [
        node("AXStaticText", AXValue="The end of the mail", box=(10, 5000, 50, 20)),
        node("AXGroup", children=[node("AXHeading", AXValue="  A title \n\n\n and more  ")]),
        node("AXWebArea", children=[node("AXStaticText", AXValue="not twice")], AXValue="All of the page"),
    ]
    screen = hands.look()
    text = S.Sonar().read(screen)
    assert text == "hello\nSome text\nThe end of the mail\nAll of the page\nDelete note\nA title\n\nand more"
    assert "1234" not in text and hands.read(screen) == text
    window["AXChildren"].append(node("AXTextArea", AXValue="x" * 50000))
    assert len(S.Sonar().read(screen)) == S.MOST_READ
    world.app.pop("AXFocusedWindow")
    assert S.Sonar().read(screen) == ""


def test_the_menu_after_a_right_click_is_on_the_map(world, hands):
    choices = [node("AXMenuItem", "Copy link"), node("AXMenuItem", "Delete")]
    world.app["AXChildren"] = [node("AXMenu", box=(100, 100, 80, 60), children=choices)]
    assert [e.label for e in hands.look().elements[:2]] == ["Copy link", "Delete"]


def test_a_row_behind_a_bar_is_pressed_where_you_see_it(world, hands, monkeypatch):
    """The middle of it belongs to something else of the same app, and a part of it does not."""
    S, A = sys.modules["echodive.mac.sonar"], sys.modules["echodive.mac.ax"]
    row = node("AXRow", "Karim", (0, 100, 400, 40))
    name = node("AXStaticText", "Karim", (10, 105, 80, 20), AXParent=row)
    bar = node("AXToolbar", "Reply", (150, 90, 200, 300))
    screen = SimpleNamespace(pid=7)
    monkeypatch.setattr(A, "at", lambda x, y: (bar if x > 150 else name, 7))
    assert S.under(SimpleNamespace(ref=row), screen, (0, 100, 400, 40)) == (100, 120)
    monkeypatch.setattr(A, "at", lambda x, y: (bar, 7))
    assert S.under(SimpleNamespace(ref=row), screen, (0, 100, 400, 40)) is None
    monkeypatch.setattr(A, "at", lambda x, y: (None, None))
    assert S.under(SimpleNamespace(ref=row), screen, (0, 100, 400, 40)) == (200, 120)  # macOS cannot say


def test_a_covered_button_is_not_clicked(world, hands):
    screen = hands.look()
    world.under = node("AXButton", "Pay", pid=99)
    with pytest.raises(RuntimeError, match="covers"):
        hands.click(screen, screen.find(2))
    assert world.events == []


def test_checkboxes_show_their_state(world, hands):
    world.save.update(AXRole="AXCheckBox", AXValue=1)
    assert '[1] checkbox "Save" = "on"' in hands.look().render()


@pytest.fixture
def lesson(world, hands):
    from echodive.core.lesson import Lesson
    from echodive.mac.witness import Witness

    hands.keyboard.table = {"s": (1, 0), "t": (17, 0)}
    witness = Witness(Lesson(), hands.keyboard)
    witness.finish()  # the tests call handle() themselves
    return witness


def typed(world, witness, field, text):
    world.app["AXFocusedUIElement"] = field
    for i in range(len(text)):
        field["AXValue"] = text[: i + 1]
        witness.handle("key", 17, 0)


def test_a_lesson_from_real_clicks_and_keys(world, lesson):
    icon = node("AXImage", "", AXParent=world.save)
    world.under = icon
    lesson.handle("click", 12, 12)
    world.under = world.body
    lesson.handle("click", 12, 12)
    typed(world, lesson, world.body, "I am late")
    lesson.handle("key", 1, MODS["cmd"])
    world.body["AXValue"] = ""
    lesson.handle("key", 36, 0)
    lesson._close_field()
    assert lesson.lesson.steps == [
        ["open", "Notes", ""], ["click", "Save", ""], ["type", "", "I am late"], ["press", "cmd+s", ""],
        ["press", "enter", ""],
    ]  # fmt: skip


def test_a_sent_message_is_still_learned(world, lesson):
    typed(world, lesson, world.body, "On my way")
    world.body["AXValue"] = ""  # the app cleared it when Enter was pressed
    lesson.handle("key", 36, 0)
    assert lesson.lesson.steps[1] == ["type", "", "On my way"]


def test_a_lesson_never_keeps_a_password(world, lesson):
    typed(world, lesson, world.secret, "hunter2")
    lesson._close_field()
    world.name = "1Password"
    typed(world, lesson, world.body, "hunter2")
    world.under = world.save
    lesson.handle("click", 12, 12)
    assert "hunter2" not in str(lesson.lesson.steps) and "Save" not in str(lesson.lesson.steps)


def test_spotlight_typing_is_not_a_step(world, lesson):
    lesson.handle("key", 49, MODS["cmd"])
    typed(world, lesson, world.body, "tex")
    lesson.handle("key", 36, 0)
    assert lesson.lesson.empty


def test_our_own_menu_is_not_a_step(world, lesson):
    import os

    world.under = node("AXMenuItem", "Finish the lesson", pid=os.getpid())
    lesson.handle("click", 12, 12)
    assert lesson.lesson.steps == []


@pytest.mark.parametrize(
    "version,title",
    [
        ("15.6.1", "Accessibility"), ("26.4", "Accessibility"), ("27", "Device Control and Data Access"),
        ("27.2.1", "Device Control and Data Access"), ("27.3", "System & App Protection Override"),
        ("28.0", "System & App Protection Override"), ("", "Accessibility"),
    ],
)  # fmt: skip
def test_the_permission_has_the_name_this_macos_shows(version, title):
    from echodive.mac import permission

    assert permission.name(version or "0") == title and title in permission.how(version or "0")
    assert "Screen & System Audio Recording" in permission.how_to_see() and "Cmd+Q" in permission.how_to_see()


def test_a_page_opens_in_the_browser_in_front(hands, monkeypatch):
    H = sys.modules[type(hands).__module__]
    ran = []
    monkeypatch.setattr(H.time, "sleep", lambda seconds: None)
    worked = SimpleNamespace(returncode=0)
    monkeypatch.setattr(H.subprocess, "run", lambda command, **_: ran.append(command[1:]) or worked)
    monkeypatch.setattr(H.apps, "is_browser", lambda pid: pid == 1)
    for pid, front in ((1, "Google Chrome"), (2, "Notes")):
        monkeypatch.setattr(H, "front_window", lambda pid=pid, front=front: (pid, front, 1, None))
        hands.open("https://www.youtube.com")
    assert ran == [["-a", "Google Chrome", "https://www.youtube.com"], ["https://www.youtube.com"]]


def test_a_link_knows_where_it_leads(world, hands):
    link = node("AXLink", "First video", AXURL="https://www.youtube.com/watch?v=a")
    world.app["AXFocusedWindow"]["AXChildren"].append(link)
    screen = hands.look()
    assert next(e for e in screen.elements if e.label == "First video").url.endswith("watch?v=a")
    assert "watch?v" not in screen.render()


def test_who_else_uses_sound(monkeypatch):
    from echodive.mac import sounds

    siri = (1, "/System/Library/CoreSpeech.framework/corespeechd", False, True)
    zoom, music = (2, "/Applications/zoom.us.app/Contents/x.app/zoom", False, True), (3, "/x/Music", True, False)
    facetime = (4, "/usr/libexec/avconferenced", False, True)
    safari = (5, "/System/x/com.apple.WebKit.GPU.xpc/Contents/MacOS/com.apple.WebKit.GPU", True, False)
    page, meeting = (6, safari[1], True, True), (7, zoom[1], True, True)  # a call in a page, and one in an app
    cases = (  # who is using sound, who talks, and with whom do you talk
        ([], "", ""),
        ([siri], "", ""),
        ([siri, zoom], "", ""),  # it only listens, as an app does that writes down what you say
        ([music], "Music", ""),
        ([music, zoom], "Music", ""),
        ([facetime], "", "FaceTime"),
        ([safari], "Safari", ""),
        ([page], "Safari", "Safari"),
        ([music, meeting], "Music", "zoom.us"),
    )
    for using, talks, calls in cases:
        monkeypatch.setattr(sounds, "programs", lambda using=using: using)
        assert (sounds.who_talks(), sounds.who_calls()) == (talks, calls)
    assert sounds.who_calls(mine=(7,)) == ""
    for using, call in (([], 0), ([siri, music], 0), ([safari], 0), ([zoom], 1), ([facetime], 1), ([music, page], 1)):
        monkeypatch.setattr(sounds, "programs", lambda using=using: using)
        assert sounds.in_a_call() == bool(call)  # then it says nothing out loud


def test_the_mac_is_muted_and_gets_its_sound_back(monkeypatch):
    from echodive.mac import sounds

    muted, video = [0], (3, "/x/Chrome", True, False)
    call, quiet = (2, "/x/zoom", True, True), (1, "/x/corespeechd", False, True)
    monkeypatch.setattr(sounds, "_ask", lambda audio, thing, what, **_: [81] if what == b"dOut" else list(muted))
    monkeypatch.setattr(sounds, "_mute", lambda audio, device, on: muted.__setitem__(0, on) or True)
    for using in ([], [quiet], [video, call]):
        monkeypatch.setattr(sounds, "programs", lambda using=using: using)
        assert sounds.hush() is None and muted == [0]
    monkeypatch.setattr(sounds, "programs", lambda: [video, quiet])
    again = sounds.hush()
    assert muted == [1]
    assert sounds.hush() is None  # already muted, perhaps by you: leave it so
    again()
    assert muted == [0]


def test_every_command_of_the_menus_without_opening_them(world, hands):
    def item(name, *inside, **more):
        return node("AXMenuItem", name, (0, 0, 0, 0), [node("AXMenu", children=inside)] if inside else [], **more)

    window = [
        item("Zoom", actions=["AXPress"]),
        item(""),
        item("Greyed out", AXEnabled=False),
        item("Move", item("Left")),
    ]
    recent = [item("About This Mac"), item("Recent Items", item("Secret plan.pdf"))]  # your files are not commands
    bar = node("AXMenuBar", children=[
        node("AXMenuBarItem", "Apple", (0, 0, 40, 20), [node("AXMenu", children=recent)]),
        node("AXMenuBarItem", "Window", (200, 0, 60, 20), [node("AXMenu", children=window)]),
    ])  # fmt: skip
    world.app["AXMenuBar"] = bar
    screen = hands.look()
    screen.commands = hands.commands(screen)
    assert [e.label for e in screen.commands] == ["Apple > About This Mac", "Window > Zoom", "Window > Move > Left"]
    _, zoom, left = screen.commands
    assert screen.find(zoom.id) is zoom and zoom.rect == (200, 0, 60, 20) and hands.still_there(zoom)
    assert hands.click(screen, zoom) is True and world.pressed == ["Zoom"] and not world.events
    with pytest.raises(RuntimeError):  # never a click on the menu bar instead
        hands.click(screen, left)
    window[0]["AXTitle"] = "Other"
    assert not hands.still_there(zoom)


def test_the_round_buttons_of_a_window_have_a_name(world):
    from echodive.mac.sonar import name_of

    close = {"AXRole": "AXButton", "AXSubrole": "AXCloseButton", "AXRoleDescription": "close button"}
    assert name_of(close) == "close window" and name_of({"AXRole": "AXButton", "AXRoleDescription": "button"}) == ""


def test_the_green_button_is_not_called_by_its_help_text(world):
    from echodive.mac.sonar import name_of

    green = {"AXRole": "AXButton", "AXSubrole": "AXFullScreenButton",
             "AXHelp": "this button also has an action to zoom the window"}  # fmt: skip
    assert name_of(green) == "full screen"


def test_opening_an_app_waits_no_longer_than_it_needs(world, hands, monkeypatch):
    H = sys.modules[type(hands).__module__]
    clock = [0.0]
    monkeypatch.setattr(H.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(H.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(H.subprocess, "run", lambda command, **_: SimpleNamespace(returncode=0))
    monkeypatch.setattr(hands, "app_name", lambda text, exact=False: text if text in ("WhatsApp", "Mail") else None)
    monkeypatch.setattr(hands, "_in_front", lambda target: target == "Mail")
    world.name = "\u200eWhatsApp"  # it begins with a mark that nobody sees
    hands.open("WhatsApp")
    assert clock[0] < 0.1
    hands.open("Mail")  # it is in front and has no window yet
    assert 1.5 < clock[0] < 1.8


@pytest.fixture
def leaves(world, hands, monkeypatch):
    """An app that is asked to quit. `ends`: when its program ends. `windows`: which it shows from what second on."""
    H, clock, asked = sys.modules[type(hands).__module__], [0.0], []
    now = SimpleNamespace(ends=99, windows={0: ()})
    app = SimpleNamespace(processIdentifier=lambda: 8, terminate=lambda: asked.append(clock[0]))
    monkeypatch.setattr(H.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    monkeypatch.setattr(H.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(H.apps, "is_gone", lambda pid: clock[0] - asked[0] >= now.ends)
    monkeypatch.setattr(H.apps, "we_run_in", lambda: {1, 9})
    monkeypatch.setattr(H.apps, "open_as", lambda name: [app] if name == "WhatsApp" else [])

    def windows():
        since = clock[0] - (asked[0] if asked else clock[0])
        mine = now.windows[max(second for second in now.windows if second <= since)]
        # A question may stand above the normal windows, and an icon in the menu bar is no window.
        above = [shown(8, number, "WhatsApp", layer=8 * (number > 1)) for number in mine]
        return [*above, shown(8, 50, "WhatsApp", 25, 30, 24), shown(7, 60, "System Settings")]

    def quit(ends, windows):
        now.ends, now.windows = ends, windows
        start = clock[0]
        try:
            return hands.quit("WhatsApp"), round(clock[0] - start, 1)
        except RuntimeError as e:
            return str(e), round(clock[0] - start, 1)
        finally:
            now.asked = len(asked)
            asked.clear()

    world.windows, now.quit, now.clock = windows, quit, clock
    return now


ASKS_YOU = "WhatsApp is still open. It may be asking you something"
UNSEEN = "WhatsApp was asked to quit. I see no window of it here"


@pytest.mark.parametrize(
    "ends, windows, said, seconds",
    [
        (0.4, {0: [1]}, None, 0.4),  # no longer than it needs
        (0.3, {0: []}, None, 0.3),
        (20, {0: [1], 0.2: []}, None, 0.7),  # WhatsApp closes its window at once and goes on for 20 seconds
        (99, {0: [1]}, ASKS_YOU, 5),  # a letter that is not saved
        (99, {0: [1], 0.2: [1, 2]}, ASKS_YOU, 1.2),  # it shows a question, so nobody has to wait for more
        (99, {0: [1], 0.2: [], 0.4: [3]}, ASKS_YOU, 1.4),  # first it closes its window, and then it asks
        (20, {0: []}, UNSEEN, 3),  # its windows are on another desktop, or it has none
        (99, {n / 2: [1, 2] if n % 2 else [1] for n in range(99)}, ASKS_YOU, 10),  # that would never end
    ],
)
def test_an_app_has_quit_when_its_windows_are_gone(leaves, ends, windows, said, seconds):
    text, took = leaves.quit(ends, windows)
    assert text == said and seconds - 0.05 <= took <= seconds + 0.15 and leaves.asked == 1


@pytest.mark.parametrize("windows", [{0: [1], 0.2: []}, {0: []}])
def test_quitting_an_app_twice_does_not_wait_for_what_it_does_unseen(leaves, windows):
    assert leaves.quit(20, windows)[0] in (None, UNSEEN)
    text, took = leaves.quit(20, {0: []})
    assert text is None and took < 0.7
    assert leaves.quit(99, {0: [1]})[0] == ASKS_YOU  # it was opened again, so now it counts again


def test_what_cannot_be_quit(leaves, hands, monkeypatch):
    assert hands.quit("Safari") == "Safari was not open"
    monkeypatch.setattr(sys.modules[type(hands).__module__].apps, "we_run_in", lambda: {1, 8})
    text, took = leaves.quit(0, {0: [1]})
    assert text.startswith("Echodive runs in WhatsApp") and not leaves.asked and took == 0


def test_the_front_window_is_a_normal_one_that_is_not_ours(world, hands):
    from echodive.mac.sonar import front_window

    ours, bar = shown(os.getpid(), 1, "Echodive"), shown(7, 2, "Clock", 25)
    world.windows = lambda: [bar, ours, shown(7, 3, "Icon", 0, 40, 40), shown(8, 4, "Mail"), shown(9, 5, "Safari")]
    assert front_window() == (8, "Mail", 4, (0, 0, 800, 600))
    world.windows = list
    assert front_window() == (None, "Desktop", 0, None)


def test_what_runs_now_and_what_we_run_in():
    from echodive.mac import apps

    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    assert apps.is_gone(ended.pid) and not apps.is_gone(os.getpid()) and not apps.is_gone(1)
    assert {os.getpid(), os.getppid()} <= apps.we_run_in()


@pytest.mark.parametrize("item, keys", [
    ({"AXMenuItemCmdChar": "Q", "AXMenuItemCmdModifiers": 0}, "cmd+q"),
    ({"AXMenuItemCmdChar": "D", "AXMenuItemCmdModifiers": 1}, "cmd+shift+d"),
    ({"AXMenuItemCmdChar": "F", "AXMenuItemCmdModifiers": 4}, "cmd+ctrl+f"),
    ({"AXMenuItemCmdChar": "\x08"}, "cmd+delete"), ({"AXMenuItemCmdGlyph": 23}, "cmd+delete"),
    ({"AXMenuItemCmdVirtualKey": 124, "AXMenuItemCmdModifiers": 2}, "alt+cmd+right"),
    ({"AXMenuItemCmdChar": " ", "AXMenuItemCmdVirtualKey": 49, "AXMenuItemCmdModifiers": 8}, "space"),
    ({}, ""), ({"AXMenuItemCmdModifiers": 0}, ""),
])  # fmt: skip
def test_the_menus_say_which_keys_do_the_same(world, hands, item, keys):
    assert hands.keys_of(Element(1, "command", "Edit > Something", ref=node("AXMenuItem", "Something", **item))) == keys
    assert hands.keys_of(Element(1, "command", "Edit > Something")) == ""


def test_a_page_of_the_settings_opens_in_the_settings(world, hands, monkeypatch):
    H, ran = sys.modules[type(hands).__module__], []
    monkeypatch.setattr(H.subprocess, "run", lambda command, **_: ran.append(command) or SimpleNamespace(returncode=0))
    monkeypatch.setattr(hands, "app_name", lambda text, exact=False: "System Settings")
    world.name = "Réglages Système"  # as it is called on a French Mac
    page = "x-apple.systempreferences:com.apple.Sound-Settings.extension"
    hands.open(page)
    assert ran == [["open", page]]


def test_double_right_and_drag(world, hands):
    screen = hands.look()
    note, save = screen.elements[3], screen.elements[0]
    hands.click(screen, save, "double")
    assert [e["clicks"] for e in world.events] == [1, 1, 1, 2, 2]  # there, then down and up, twice
    world.events.clear()
    world.save["actions"] = ["AXShowMenu"]
    assert hands.click(screen, save, "right") is True and not world.events
    hands.drag(screen, note, save)
    assert len(world.events) == 12 and all(e["mark"] for e in world.events)


def test_the_cursor_gets_there_before_the_click(world, hands, monkeypatch):
    seen = []
    monkeypatch.setattr("time.sleep", lambda s: seen.append(("wait", s, len(world.pressed))))
    hands.halo = SimpleNamespace(
        show=lambda box, label="", menu=None, says="": seen.append(("cursor", box, label or menu)) or 0.3,
        pressed=lambda: seen.append(("ring",)),
    )
    screen = hands.look()
    seen.clear()
    hands.click(screen, screen.elements[0])
    assert seen[:2] == [("cursor", (10, 10, 50, 20), "Save"), ("wait", 0.3, 0)] and world.pressed == ["Save"]
    assert seen[-1] == ("ring",)
    for act in (lambda: hands.type(screen, screen.elements[1], "hi"), lambda: hands.drag(screen, *screen.elements[:2])):
        seen.clear()
        act()
        assert seen[-1] == ("ring",)  # else the cursor waits there for a press that never comes
