"""Where a press lands on the screen, against a pretend macOS."""

import pytest
from fake_macos import node
from test_mac import forget, hands, world  # noqa: F401  (fixtures)


def show(world, *children, box=(0, 0, 800, 600)):  # noqa: F811
    world.app["AXFocusedWindow"] = node("AXWindow", "Talk", box, children)
    world.app.pop("AXMenuBar", None)


def labels(screen):
    return [e.label for e in screen.elements]


def test_a_half_hidden_row_is_pressed_where_you_see_it(world, hands):  # noqa: F811
    row = node("AXRow", "Karim, see you", (0, 480, 300, 100))
    gone = node("AXRow", "Agence", (0, 640, 300, 100))
    message = node("AXTextField", "Message", (0, 500, 300, 60))
    show(world, node("AXScrollArea", "", (0, 100, 300, 400), [row, gone]), message)
    screen = hands.look()
    assert labels(screen) == ["Message", "Karim, see you"]
    assert screen.elements[1].rect == (0, 480, 300, 20) and screen.elements[1].frame == (0, 100, 300, 400)
    hands.click(screen, screen.elements[1], "double")
    assert world.events[0]["at"] == (150, 490)  # not (150, 530), which is in the message field


def test_a_click_avoids_what_covers_the_middle(world, hands, monkeypatch):  # noqa: F811
    row, menu = node("AXRow", "Karim", (0, 100, 400, 50)), node("AXButton", "Reply", (150, 90, 100, 70))
    show(world, row, menu)
    ax = hands.look() and __import__("ApplicationServices")
    monkeypatch.setattr(
        ax, "AXUIElementCopyElementAtPosition", lambda s, x, y, _: (0, menu if 150 <= x <= 250 else row)
    )
    screen = hands.look()
    hands.click(screen, screen.elements[0], "double")
    assert world.events[0]["at"] == (100, 125)
    monkeypatch.setattr(ax, "AXUIElementCopyElementAtPosition", lambda s, x, y, _: (0, menu))
    with pytest.raises(RuntimeError, match="covers"):
        hands.click(screen, screen.elements[0], "double")


def test_a_part_of_the_row_under_the_mouse_is_the_row(world, hands):  # noqa: F811
    row = node("AXRow", "Karim", (0, 100, 400, 50))
    show(world, row)
    world.under = node("AXStaticText", "", (10, 110, 390, 20), AXValue="Karim", AXParent=node("AXCell", AXParent=row))
    screen = hands.look()
    hands.click(screen, screen.elements[0], "double")
    assert world.events[0]["at"] == (200, 125)


def test_rows_made_of_plain_groups_are_on_the_map(world, hands):  # noqa: F811
    def chat(name, y, **more):
        text = node("AXStaticText", "", (10, y, 200, 20), AXValue=name)
        return node("AXGroup", "", (0, y, 300, 60), [text], **more)

    chats = [chat(n, 60 * i, actions=["AXPress"]) for i, n in enumerate(("Karim", "Sara", "Mum"), 1)]
    show(world, node("AXList", "Chats", (0, 60, 300, 400), [*chats, chat("Today", 300)]))
    screen = hands.look()
    assert labels(screen) == ["Karim", "Sara", "Mum"]
    assert {(e.role, e.group) for e in screen.elements} == {("item", "Chats")}
    assert "Today" in screen.texts
    assert "A2 Sara" in screen.layout.text()
    assert hands.click(screen, screen.elements[1]) is True and not world.events


def test_an_open_context_menu_comes_first(world, hands):  # noqa: F811
    show(world, node("AXButton", "Send", (10, 10, 50, 20)))
    archive = node("AXMenuItem", "Archive", (200, 200, 100, 20))
    world.app["AXChildren"] = [node("AXMenu", "", (200, 200, 100, 60), [archive])]
    assert labels(hands.look()) == ["Archive", "Send"]


def test_marks_that_nobody_sees_are_left_out(world, hands):  # noqa: F811
    show(world, node("AXButton", "\u200eChats", (10, 10, 50, 20)))
    screen = hands.look()
    assert labels(screen) == ["Chats"] and hands.still_there(screen.elements[0])


def test_nothing_waits_for_your_mouse_when_the_app_can_press_it(world, hands):  # noqa: F811
    import threading
    import time

    button = node("AXButton", "Send", (10, 10, 50, 20), actions=["AXPress"])
    show(world, button, node("AXTextField", "To", (10, 50, 50, 20)))
    send, to = hands.look().elements
    hands.activity(time.monotonic())
    stopping, began = threading.Event(), time.monotonic()
    hands.wait_for_owner(stopping, send)
    assert time.monotonic() - began < 0.1
    threading.Timer(0.1, stopping.set).start()
    hands.wait_for_owner(stopping, to)
    assert time.monotonic() - began >= 0.1


def test_it_waits_for_your_mouse_when_the_app_does_not_press_it(world, hands, monkeypatch):  # noqa: F811
    import threading
    import time

    show(world, node("AXButton", "Send", (10, 10, 50, 20), actions=["AXPress"]))
    screen, stopping = hands.look(), threading.Event()
    monkeypatch.setattr("echodive.mac.ax.press", lambda *_: False)
    hands.wait_for_owner(stopping, screen.elements[0])
    hands.activity(time.monotonic())  # you hold your mouse now
    stopping.set()
    with pytest.raises(RuntimeError, match="stopped"):
        hands.click(screen, screen.elements[0])
    assert not world.events


def test_a_look_is_good_as_long_as_the_window_stays(world, hands):  # noqa: F811
    show(world)
    screen = hands.look()
    assert hands.same_window(screen)
    world.app["AXFocusedWindow"]["AXTitle"] = "Another chat"
    assert not hands.same_window(screen)


def test_a_password_app_gives_no_sign(world, hands):  # noqa: F811
    show(world)
    assert "Talk" in hands.signs()
    world.name = "1Password"
    assert hands.signs() == (7,)


def test_waiting_ends_when_the_window_answers(world, hands, monkeypatch):  # noqa: F811
    naps = []
    monkeypatch.setattr("time.sleep", naps.append)
    show(world, node("AXButton", "Next", (10, 10, 50, 20), actions=["AXPress"]))
    screen = hands.look()
    hands.click(screen, screen.elements[0])
    world.app["AXFocusedWindow"]["AXTitle"] = "Page 2"
    naps.clear()
    hands.settle()
    assert len(naps) == 2 and sum(naps) <= 0.1
