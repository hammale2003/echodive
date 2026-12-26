"""The cursor that you see. Needs macOS, and shows nothing: the layers are real, but they are in no window,
and the clock, your pointer and the display are pretend."""

import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("AppKit")

from echodive.ui import overlay  # noqa: E402

SEND = (580, 390, 90, 30)
MIDDLE = (625, 405)
DISPLAY = (0.0, 0.0, 1600.0, 1000.0)
real_panel = overlay._panel


class Panel:
    shown = False

    def orderFrontRegardless(self):
        self.shown = True

    def orderOut_(self, _):
        self.shown = False


class Scene:
    """Time that only goes on when a test says so."""

    def __init__(self):
        self.now, self.later, self.pointer, self.flights, self.step = 100.0, [], (1000.0, 800.0), [], None
        self.displays_changed = None

    def wait(self, seconds):
        end = self.now + seconds
        while (due := sorted((t for t in self.later if t[0] <= end), key=lambda t: t[0])) or self.step:
            at = min(due[0][0] if due else end, self.now + 1 / 60 if self.step else end)
            if at >= end:
                break
            self.now = at
            if due and due[0][0] <= at:
                self.later.remove(due[0])
                due[0][1]()
            elif self.step:
                self.step()
        self.now = end

    def follow(self, step):
        self.step = step
        return SimpleNamespace(invalidate=lambda: setattr(self, "step", None))


@pytest.fixture
def scene(monkeypatch):
    s = Scene()
    frame = overlay.Q.CGRectMake(0, 0, *DISPLAY[2:])
    areas = lambda: [DISPLAY]  # noqa: E731
    areas.cache_clear = lambda: None
    for name, pretend in {
        "time": SimpleNamespace(monotonic=lambda: s.now),
        "_panel": lambda *_: Panel(),
        "_displays": lambda: [(frame, 2.0)],
        "_areas": areas,
        "_your_pointer": lambda: s.pointer,
        "_later": lambda seconds, draw: s.later.append((s.now + seconds, overlay.safely(draw))),
        "_every_picture": s.follow,
        "_when_displays_change": lambda draw: setattr(s, "displays_changed", draw),
        "_calm": lambda: False,
        "_strong": lambda: False,
    }.items():
        monkeypatch.setattr(overlay, name, pretend)
    monkeypatch.setattr(overlay.AppHelper, "callAfter", lambda f, *a: f(*a))
    fly = overlay.Stage.fly
    monkeypatch.setattr(overlay.Stage, "fly", lambda self, flight: (s.flights.append(flight), fly(self, flight)))
    monkeypatch.setattr(overlay.Stage, "jump", lambda self, a, b: (s.flights.append((a, b)), self.put(b)))
    s.halo = overlay.Halo()
    s.stage = s.halo.stages[0]
    return s


def visible(scene):
    return {name for name in overlay.PARTS if getattr(scene.stage, name).opacity() > 0} if scene.halo.state else set()


def test_it_flies_from_your_pointer_to_the_middle_of_the_button(scene):
    seconds = scene.halo.show(SEND, "Send")
    (flight,) = scene.flights
    assert flight.start == scene.pointer and flight.end == MIDDLE and 0.1 < seconds < flight.total < 0.42
    assert visible(scene) == {"card"} and scene.stage.panel.shown  # you read the name before it is there
    assert scene.stage.place() == MIDDLE


def test_a_flight_and_a_fade_have_their_own_start_time():
    """Or macOS starts them again when the panel gets its first picture, and the press comes before the cursor."""
    before, stage = overlay.Q.CACurrentMediaTime(), overlay.Stage(((0, 0), (1600, 1000)), 2.0)
    stage.fade(1.0, 0.12)
    stage.fly(overlay.Flight((1000, 800), MIDDLE, 0.3))
    for layer, name in ((stage.sky, "fade"), (stage.body, "flight"), (stage.wake, "flight")):
        assert before <= layer.animationForKey_(name).beginTime() <= overlay.Q.CACurrentMediaTime()


def test_it_appears_with_its_target_from_the_first_moment(scene, monkeypatch):
    soft, drawing = [], overlay.drawing
    monkeypatch.setattr(overlay, "drawing", lambda seconds=0.0: (soft.append(seconds), drawing(seconds))[1])
    scene.halo.show(SEND, "Send")
    assert not any(soft)  # the whole of it fades in, not its parts once more
    assert "contents" in scene.stage.words.actions()  # or macOS lets the first words appear slowly, in 0.25 s
    scene.halo.asks("Sure?")
    assert overlay.TURNS_COLOR in soft  # later, a change is soft


def test_the_same_button_again_does_not_start_again(scene):
    seconds = scene.halo.show(SEND, "Send")
    scene.wait(0.1)
    assert scene.halo.show(SEND, "Send") == pytest.approx(seconds - 0.1)
    scene.wait(1)
    assert scene.halo.show(SEND, "Send") == 0 and len(scene.flights) == 1


def test_another_button_on_the_way_continues_from_where_it_is(scene, monkeypatch):
    scene.halo.show(SEND, "Send")
    scene.wait(0.08)
    first = scene.flights[0]
    here = first.at(0.08 / first.total)[:2]
    assert here not in (first.start, first.end)
    monkeypatch.setattr(overlay.Stage, "place", lambda self: here)
    scene.halo.show((100, 100, 60, 24), "Back")
    second = scene.flights[1]
    assert second.start == here == pytest.approx(scene.halo.aim.flight.start) and second.end == (130, 112)
    assert second.push == pytest.approx(first.velocity(0.08 / first.total)) and second.push[0] < -100


def test_what_python_lost_before_the_drawing_is_won_back(scene, monkeypatch):
    waiting = []
    monkeypatch.setattr(overlay.AppHelper, "callAfter", lambda f, *a: waiting.append((f, a)))
    seconds = scene.halo.show(SEND, "Send")
    scene.now += 0.05
    for f, a in waiting:
        f(*a)
    plan, drawn = scene.halo.aim.flight, scene.flights[0]
    assert 0.05 + drawn.total * seconds / plan.total == pytest.approx(seconds)


@pytest.mark.parametrize("nowhere", [None, (0, 0, 0, 0), (50, 50, 0, 20), (50, 50, float("nan"), 20), ()])
def test_without_a_place_it_does_not_fly_to_the_corner(scene, nowhere):
    assert scene.halo.show(nowhere, "Send") == 0
    assert not scene.flights and not scene.stage.panel.shown
    scene.halo.show(SEND, "Send")
    assert scene.halo.show(nowhere, "Other") == 0 and len(scene.flights) == 1
    scene.wait(1)
    assert not scene.stage.panel.shown  # and it does not stay on the last button


def test_a_menu_command_has_its_name_under_the_title_of_the_menu(scene):
    title = (200, 0, 50, 24)
    assert 0 < scene.halo.show(title, "Previous Chat", "View") < 0.42
    assert visible(scene) == {"card"}
    corner, size = scene.stage.card.position(), scene.stage.card.bounds().size
    assert (corner.x, corner.y) == (200, 24 + 6)
    assert str(scene.stage.words.string().string()).split() == ["View", "Previous", "Chat"]
    x, y = scene.stage.place()
    assert corner.x + size.width - 10 <= x < corner.x + size.width and corner.y < y < corner.y + size.height
    scene.halo.show(title, "Next Chat", "View")  # the same menu, but another command
    assert len(scene.flights) == 2


def test_a_menu_command_without_a_title_is_shown_at_the_top(scene):
    assert scene.halo.show(None, "Previous Chat", "View") == 0
    corner, width = scene.stage.card.position(), scene.stage.card.bounds().size.width
    assert corner.x + width / 2 == pytest.approx(800, abs=1) and corner.y < 120
    assert visible(scene) == {"card"} and not any(isinstance(f, overlay.Flight) for f in scene.flights)


def test_the_whole_path_of_a_command_is_enough(scene):
    assert scene.halo.show(None, menu="View > Previous Chat") == 0
    assert scene.halo.text == "Previous Chat" and visible(scene) == {"card"}
    assert str(scene.stage.words.string().string()).split() == ["View", "Previous", "Chat"]


def test_a_press_then_it_leaves_and_starts_from_your_pointer_again(scene):
    scene.wait(scene.halo.show(SEND, "Send"))
    scene.halo.pressed()
    assert all(part.animationForKey_("press") for part in (scene.stage.touch, scene.stage.ring, scene.stage.dart))
    scene.wait(1.1)
    assert scene.stage.panel.shown
    scene.wait(0.5)
    assert not scene.stage.panel.shown and scene.halo.aim is None
    scene.halo.show(SEND, "Send")
    assert scene.flights[-1].start == scene.pointer


def _box_of(layer, sky):
    path = layer.path() if hasattr(layer, "path") else None
    return sky.convertRect_fromLayer_(overlay.Q.CGPathGetBoundingBox(path) if path else layer.bounds(), layer)


@pytest.mark.parametrize("menu", ["", "View"])
def test_nothing_is_drawn_around_what_it_presses(scene, menu):
    """No frame, no colored box: not on the way, not at the press and not while it asks."""
    for step in (lambda: scene.halo.show(SEND, "Send", menu), scene.halo.pressed, lambda: scene.halo.asks("Sure?")):
        scene.wait(step() or 0)
        for layer in scene.stage.sky.sublayers():
            if layer.opacity() > 0:
                box = _box_of(layer, scene.stage.sky)
                assert not overlay.Q.CGRectContainsRect(box, overlay.Q.CGRectMake(*SEND))
    assert visible(scene) == {"glow", "card"}  # it waits for you


@pytest.mark.parametrize("calm", [False, True])
def test_while_it_waits_for_you_its_light_breathes(monkeypatch, calm):
    monkeypatch.setattr(overlay, "_calm", lambda: calm)
    stage = overlay.Stage(((0, 0), (1600, 1000)), 2.0)
    stage.look("ask", {"glow"})
    assert stage.glow.opacity() == 1 and bool(stage.glow.animationForKey_("again")) != calm
    stage.look("act", ())
    assert stage.glow.opacity() == 0 and not stage.glow.animationForKey_("again")


def test_it_leaves_without_a_press(scene):
    scene.halo.show(SEND, "Send")
    scene.halo.leave()
    assert not scene.stage.dart.animationForKey_("press")
    scene.wait(0.4)
    assert not scene.stage.panel.shown
    scene.halo.pressed()  # too late: nothing to press
    assert not scene.stage.panel.shown and not scene.stage.dart.animationForKey_("press")


def test_nobody_says_that_it_was_pressed(scene):
    scene.halo.show(SEND, "Send")
    scene.wait(overlay.STAYS["act"] + 1)
    assert not scene.stage.panel.shown


def test_it_listens_beside_your_pointer_and_follows_it(scene):
    scene.halo.listens(0.5, "open")
    assert scene.stage.place() == (1022, 818) and visible(scene) == {"echo", "card"}
    scene.pointer = (400.0, 300.0)
    for n in range(30):
        scene.halo.listens(1.0, "open the first conversation of the list on the left"[: 10 + 2 * n])
        scene.wait(1 / 30)
    assert scene.stage.place() == pytest.approx((422, 318), abs=0.5)
    assert scene.stage.echo.opacity() > 0.95
    words = scene.stage.words.string().string()
    assert words.startswith("…") and words.endswith("on the left") and len(words) <= 41
    scene.wait(overlay.SILENCE + 1)
    assert not scene.stage.panel.shown and scene.step is None  # nothing runs when nothing is shown


def test_the_card_beside_your_pointer_is_never_between_two_pixels(scene):
    scene.halo.listens(0.5, "open the first one")
    scene.pointer = (613.37, 402.81)
    for _ in range(12):
        scene.wait(1 / 60)
        corner = scene.stage.card.position()
        assert (corner.x * 2, corner.y * 2) == (round(corner.x * 2), round(corner.y * 2))  # sharpness 2


def test_a_long_sentence_shows_its_newest_words():
    said = "WWW MMM " * 8 + "the last word"
    start, end = (str(overlay._words(said, newest=new).string()) for new in (False, True))
    assert start.startswith("WWW") and start.endswith("…")
    assert end.startswith("…") and end.endswith("the last word")
    assert overlay._words(said, newest=True).size().width <= overlay.WIDEST


def test_it_goes_when_the_screen_makes_no_new_pictures(scene):
    scene.halo.listens(0.5, "open")
    scene.step = None  # the display sleeps, or somebody pulled its cable
    scene.wait(overlay.SILENCE + 1)
    assert not scene.stage.panel.shown and scene.halo.state is None


def test_you_see_a_press_also_while_you_go_on_talking(scene):
    scene.wait(scene.halo.show(SEND, "Send"))
    scene.halo.pressed()
    scene.wait(0.1)
    scene.halo.listens(0.8, "and then")
    assert scene.halo.state == "press" and visible(scene) == {"card"}
    scene.wait(overlay.SEEN)
    scene.halo.listens(0.8, "and then")
    assert scene.halo.state == "listen" and scene.step


def test_the_end_of_a_voice_does_not_bring_it_back(scene):
    scene.halo.listens(0)
    assert not scene.stage.panel.shown
    scene.wait(scene.halo.show(SEND, "Send"))
    scene.halo.pressed()
    scene.wait(1)
    scene.halo.listens(0, "press send")  # you were still talking when it pressed
    assert scene.halo.state == "press"


def test_a_voice_disturbs_neither_a_flight_nor_a_question(scene):
    scene.halo.show(SEND, "Send")
    scene.halo.listens(1.0, "yes")
    assert scene.halo.text == "Send" and scene.step is None
    scene.halo.asks("Press “Send”?")
    scene.halo.listens(1.0, "yes")
    scene.halo.thinks()
    assert scene.halo.state == "ask" and scene.halo.text == "Press “Send”?" and scene.stage.place() == MIDDLE
    assert scene.halo.show(SEND, "Send") > 0 and scene.halo.state == "act"  # you said yes
    assert len(scene.flights) == 1


def test_a_warning_stays_while_you_talk_and_goes_when_you_order_something(scene):
    scene.halo.listens(1.0, "look")
    scene.halo.warns("This is not the post: the address is colis-suivi.top. Do not give your card.")
    assert scene.halo.state == "warn" and visible(scene) == {"glow", "card"}
    scene.halo.listens(1.0, "oh")
    assert scene.halo.state == "warn" and scene.halo.text.startswith("This is not the post")
    scene.halo.show(SEND, "Send")
    assert scene.halo.state == "act"
    scene.halo.warns("Do not pay.")
    scene.halo.leave()
    assert scene.halo.state == "fade"


def test_a_longer_question_in_a_menu_keeps_its_words_readable(scene):
    scene.halo.show((200, 0, 50, 24), "Close", "File")
    scene.halo.asks("Press “Close all the windows”?")
    corner, width = scene.stage.card.position(), scene.stage.card.bounds().size.width
    assert corner.x == 200 and scene.stage.place()[0] >= corner.x + width - 10


def test_it_thinks_where_it_is(scene):
    scene.halo.listens(0.5, "open it")
    scene.halo.thinks()
    assert visible(scene) == {"sweep", "card"} and scene.step
    scene.wait(scene.halo.show(SEND, "Send"))
    assert visible(scene) == {"card"} and scene.step is None
    scene.halo.pressed()
    scene.halo.thinks()
    assert visible(scene) == {"card"}  # first you see what was pressed
    scene.wait(0.6)
    assert visible(scene) == {"sweep"} and scene.stage.place() == MIDDLE
    scene.halo.done("Sent")
    assert abs(scene.stage.card.position().x - MIDDLE[0]) < 60


def test_after_thinking_at_a_button_it_leaves_from_there(scene):
    scene.wait(scene.halo.show(SEND, "Send"))
    scene.halo.pressed()
    scene.halo.thinks()
    scene.wait(1)
    assert scene.halo.state == "think"
    scene.pointer = (110.0, 110.0)  # your pointer is next to the next button, but the cursor is not
    seconds = scene.halo.show((90, 95, 40, 20), "Back")
    plan, drawn = scene.halo.aim, scene.flights[-1]
    assert plan.flight.start == drawn.start == MIDDLE and seconds > 0.2


@pytest.mark.parametrize("name, state", [("done", "done"), ("fails", "bad")])
def test_the_end_is_shown_where_it_is_for_a_moment(scene, name, state):
    scene.halo.show(SEND, "Send")
    getattr(scene.halo, name)()
    assert scene.halo.state == state and scene.halo.text == "Send" and scene.stage.place() == MIDDLE
    assert ("check" in visible(scene)) == (name == "done")
    scene.halo.leave()  # the message is not cut
    scene.wait(1.1)
    assert scene.stage.panel.shown
    scene.wait(1.5)
    assert not scene.stage.panel.shown
    getattr(scene.halo, name)("Nothing here")  # it points at nothing: beside your pointer
    assert scene.stage.place() == (1022, 818) and scene.halo.text == "Nothing here"


def test_less_motion(scene, monkeypatch):
    monkeypatch.setattr(overlay, "_calm", lambda: True)
    assert scene.halo.show(SEND, "Send") == pytest.approx(overlay.JUMPED)
    assert not scene.flights and scene.stage.place() == MIDDLE  # it appears there
    scene.halo.show((100, 100, 60, 24), "Back")
    assert scene.flights == [(MIDDLE, (130, 112))]  # it fades out here and in there
    scene.halo.pressed()
    (seen,) = scene.stage.touch.animationForKey_("press").animations()
    assert seen.keyPath() == "opacity"  # you still see the press, but nothing grows
    scene.halo.fails("no")
    assert not scene.stage.dart.animationKeys() and not scene.stage.ring.animationKeys()
    scene.halo.asks("Sure?")
    assert visible(scene) == {"glow", "card"}


def test_every_method_from_any_thread_before_anything_is_shown(scene, capsys):
    problems = []

    def owner():
        try:
            for call in (
                scene.halo.pressed,
                scene.halo.leave,
                scene.halo.hide,
                scene.halo.thinks,
                lambda: scene.halo.asks("Sure?"),
                scene.halo.hide,
                scene.halo.done,
                scene.halo.fails,
                lambda: scene.halo.listens(0.5),
                lambda: scene.halo.show(SEND),
            ):
                call()
        except Exception as e:
            problems.append(e)

    thread = threading.Thread(target=owner)
    thread.start()
    thread.join(10)
    assert not thread.is_alive() and not problems and capsys.readouterr().out == ""


def test_a_drawing_problem_is_printed_and_stops_nothing(scene, monkeypatch, capsys):
    monkeypatch.setattr(overlay, "_words", lambda *_: 1 / 0)
    assert scene.halo.show(SEND, "Send") > 0
    assert scene.halo.show(SEND, "Send", "Menu") == 0
    assert scene.halo.show("what", "Send") == scene.halo.show((1, None, 2, 3), "Send") == 0
    scene.halo.listens(None)
    assert capsys.readouterr().out.count("overlay:") >= 4


@pytest.mark.parametrize("part", ["look", "write", "press", "clear"])
def test_a_drawing_problem_never_leaves_it_on_the_screen(scene, monkeypatch, part):
    scene.wait(scene.halo.show(SEND, "Send"))
    monkeypatch.setattr(overlay.Stage, part, lambda *_: 1 / 0)
    scene.halo.pressed()
    scene.halo.asks("Sure?")
    scene.wait(overlay.STAYS["ask"] + 1)
    assert not scene.stage.panel.shown


def test_a_new_button_while_the_last_one_fades_out(scene, monkeypatch):
    """The thread that asks plans from the place of the cursor, so the cursor must not go in between."""
    scene.wait(scene.halo.show(SEND, "Send") + 0.5)
    scene.halo.leave()
    scene.wait(overlay.FADES)
    waiting = []
    monkeypatch.setattr(overlay.AppHelper, "callAfter", lambda f, *a: waiting.append((f, a)))
    scene.halo.show((100, 100, 60, 24), "Back")
    scene.wait(0.1)  # in this time it would have gone
    for f, a in waiting:
        f(*a)
    assert scene.stage.panel.shown and scene.flights[-1].start == scene.halo.aim.flight.start == MIDDLE


@pytest.mark.parametrize("ends", ["leave", "hide"])
def test_an_older_end_does_not_take_away_a_newer_button(scene, monkeypatch, ends):
    order, others = [], []

    def call_after(_draw, *args):
        if not others:  # just now, another thread shows the next button
            others.append(threading.Thread(target=scene.halo.show, args=(SEND, "Send")))
            others[0].start()
            others[0].join(0.1)
        order.append("show" if args else ends)

    monkeypatch.setattr(overlay.AppHelper, "callAfter", call_after)
    getattr(scene.halo, ends)()
    others[0].join(5)
    assert order == [ends, "show"] and scene.halo.asked


def test_the_words_never_leave_the_card_or_the_display(scene):
    for box in ((0, 0, 20, 20), (1580, 980, 20, 20), (0, 0, 1600, 1000), (700, 960, 90, 30)):
        scene.halo.show(box, "A very long name of a button that nobody can read in one short moment")
        corner, size = scene.stage.card.position(), scene.stage.card.bounds().size
        assert corner.x >= 8 and corner.x + size.width <= 1592 and corner.y >= 8 and corner.y + size.height <= 992
        assert size.width <= overlay.WIDEST + 32 and scene.stage.words.string().string().endswith("…")
        x, y = scene.stage.place()
        assert not (corner.x < x < corner.x + size.width and corner.y - 24 < y < corner.y + size.height)


def test_another_display(scene, monkeypatch):
    old, big = scene.stage.panel, overlay.Q.CGRectMake(0, 0, 1600, 1000)
    old.close = lambda: setattr(old, "closed", True)
    scene.halo.show(SEND, "Send")
    monkeypatch.setattr(overlay, "_displays", lambda: [(big, 2.0), (overlay.Q.CGRectMake(1600, 200, 800, 600), 1.0)])
    scene.halo.show((1700, 400, 60, 20), "There")
    assert old.closed and not old.shown and len(scene.halo.stages) == 2
    second = scene.halo.stages[1].sky.bounds()
    assert (second.origin.x, second.origin.y, second.size.width) == (1600, 200, 800)  # AppKit counts from the bottom
    assert [stage.place() for stage in scene.halo.stages] == [(1730, 410)] * 2


def test_a_display_goes_while_the_cursor_is_there(scene, monkeypatch):
    old = scene.stage.panel
    old.close = lambda: None
    scene.halo.listens(0.5, "open")
    monkeypatch.setattr(overlay, "_displays", lambda: [(overlay.Q.CGRectMake(0, 0, 800, 600), 1.0)])
    scene.displays_changed()
    assert not old.shown and scene.halo.state is None and scene.step is None
    assert len(scene.halo.stages) == 1 and scene.halo.stages[0].words.contentsScale() == 1


def test_macos_says_when_the_displays_change():
    calls = []
    overlay._when_displays_change(lambda: calls.append(1))
    name = overlay.NSApplicationDidChangeScreenParametersNotification
    overlay.NSNotificationCenter.defaultCenter().postNotificationName_object_(name, None)
    assert calls == [1]


@pytest.mark.parametrize("area", [(0, 0, 1600, 1000), (-1920, -163, 1920, 1080), (300, -800, 1000, 800)])
def test_down_is_down_on_every_display(area):
    """Also on a display on the left of the main one or above it, where the numbers are negative."""
    stage = overlay.Stage((area[:2], area[2:]), 2.0)
    panel = real_panel(overlay.Q.CGRectMake(0, 0, *area[2:]), stage.sky)  # never on the screen
    tip = (area[0] + 300, area[1] + 100)
    stage.put(tip)
    at = panel.contentView().layer().convertPoint_fromLayer_((0, 0), stage.dart)
    assert (at.x, area[3] - at.y) == (300, 100) and stage.place() == tip
    panel.close()


def test_the_panel_lets_everything_through():
    """A real one, that never comes on the screen."""
    sky = overlay._layer()
    panel = real_panel(overlay.Q.CGRectMake(0, 0, 300, 200), sky)
    assert not panel.isVisible() and panel.ignoresMouseEvents() and not panel.canBecomeKeyWindow()
    assert panel.level() > overlay.Q.CGWindowLevelForKey(overlay.Q.kCGPopUpMenuWindowLevelKey)
    assert panel.sharingType() == 0 and not panel.isOpaque()
    assert panel.isAccessibilityHidden() and panel.contentView().isAccessibilityHidden()
    assert not panel.isAccessibilityElement() and not panel.contentView().isAccessibilityElement()
    panel.close()


def test_the_demo_plays_every_state():
    halo, waits = MagicMock(), []
    halo.show.return_value = 0.3
    overlay._play(halo, 1, waits.append)
    played = {call[0] for call in halo.method_calls}
    assert played == {"show", "pressed", "asks", "done", "fails", "listens", "thinks", "hide"}
    assert halo.method_calls[-1][0] == "hide" and 7 < sum(waits) < 10


def test_the_pill_shows_a_text_once_and_goes(monkeypatch):
    window = MagicMock()
    monkeypatch.setattr(overlay, "_window", lambda *_: window)
    monkeypatch.setattr(overlay, "NSTextField", MagicMock())
    pill = overlay.Pill()
    pill.label = MagicMock()
    pill.show("watching you")
    pill.show("watching you")
    pill.show("")
    assert pill.text == "" and window.orderOut_.call_count == 1
