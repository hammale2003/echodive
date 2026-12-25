"""When are you asked first? Only for what sends, pays, publishes or deletes, in whatever language it is written."""

import pytest

from echodive.brains import BrainError
from echodive.core.screen import Element, Screen
from echodive.sim import PretendMac


class Window(PretendMac):
    """One window with these buttons, and a field where a text may stand."""

    def __init__(self, *names, app="Shop", role="button", text="", menus=(), cursor=None):
        super().__init__()
        self.app, self.names, self.role, self.text = app, names, role, text
        self.menus, self.where = dict(menus), cursor

    def look(self):
        found = [Element(n, self.role, name) for n, name in enumerate(self.names, 1)]
        found.append(Element(9, "textarea", "Text", self.text, text=self.text))
        return Screen(self.app, 1, "A window", found)

    def commands(self, screen):
        return [Element(200 + n, "command", name) for n, name in enumerate(self.menus.values())]

    def keys_of(self, el):
        return next((keys for keys, name in self.menus.items() if name == el.label), "")

    def cursor(self, screen):
        return next((e for e in screen.elements if e.label == self.where), None)


@pytest.fixture
def does(diver):
    """What happens with one move, after these words? The model on this Mac says what a name means."""

    def do(said, move, mac, means=None, **settings):
        d = diver([[f"{move}\nend"], ["end"]], mac, driver="codex", **settings)
        d.helper, d.brain.does = "local", means or {}
        d.dive(said)
        return d

    return do


@pytest.mark.parametrize("name, kind, asks", [
    ("Senden", "sends", True), ("Comprar ahora", "buys", True), ("حذف", "deletes", True), ("公開", "publishes", True),
    ("Weiter", "moves", False), ("Descargar", "changes", False), ("Senden", "", False),
])  # fmt: skip
def test_a_button_in_a_language_that_no_list_knows(does, name, kind, asks):
    d = does("the next one please", "click 1", Window(name), {name: kind} if kind else {})
    assert bool(d.hands.asked) is asks and ("click", name) in d.hands.did
    assert not asks or f"the button says “{name}”" in d.hands.asked[0]


@pytest.mark.parametrize("said, asks", [("rename it to Invoices", False), ("get rid of these files", True)])
def test_ok_is_judged_by_what_you_said(does, said, asks):
    d = does(said, "click 1", Window("OK"), {"get rid of these files": "deletes"})
    assert bool(d.hands.asked) is asks and d.hands.did == [("click", "OK")]


@pytest.mark.parametrize("said, asks", [("get rid of these files", True), ("rename it", False)])
def test_so_is_ok_in_another_language(does, said, asks):
    d = does(said, "click 1", Window("Aceptar"), {"Aceptar": "confirms", "get rid of these files": "deletes"})
    assert bool(d.hands.asked) is asks


@pytest.mark.parametrize("said, asks", [("lies den Artikel", True), ("akzeptiere die Cookies", False)])
def test_nothing_is_agreed_to_in_your_name(does, said, asks):
    assert bool(does(said, "click 1", Window("Alle akzeptieren"), {"Alle akzeptieren": "agrees"}).hands.asked) is asks


@pytest.mark.parametrize("name, asks", [("Abmelden", False), ("Apple > Ausschalten…", True)])
def test_a_page_opens_again_and_the_mac_is_another_thing(does, name, asks):
    assert bool(does("I am done", "click 1", Window(name, role="command"), {name: "ends"}).hands.asked) is asks


def test_a_long_order_does_not_make_every_step_look_like_its_end(does):
    said = "find the mail from Lea and send her the invoice"
    d = does(said, "click 1", Window("Lea Martin", "Attach"), {said: "sends"})
    assert not d.hands.asked  # her name sends nothing, whatever comes after it


@pytest.mark.parametrize("name, asks", [("Senden", False), ("Send", True), ("OK", True), ("Allow", True), ("", True)])
def test_without_a_model_the_words_of_the_list_count(diver, name, asks):
    d = diver([["click 1\nend"], ["end"]], Window(name), driver="codex")
    d.helper = None
    d.dive("the next one please")
    assert bool(d.hands.asked) is asks


@pytest.mark.parametrize("name, asks", [("Senden", False), ("OK", True)])
def test_a_model_that_does_not_answer_changes_nothing(diver, name, asks):
    def broken(*_):
        raise BrainError("gone")

    d = diver([["click 1\nend"], ["end"]], Window(name), driver="codex")
    d.helper = "local"
    d.model.does = d.model.cannot_be_undone = broken
    d.dive("rename it to Invoices")
    assert bool(d.hands.asked) is asks and d.hands.did == [("click", name)]


@pytest.mark.parametrize("app, keys", [("WhatsApp", "enter"), ("Mail", "cmd+enter")])
def test_the_question_says_that_a_message_goes_out(diver, app, keys):
    """So "send it" is a yes, and nobody has to know what Enter does."""
    d = diver([[f'type 9 "I am late"\npress {keys}\nend'], ["end"]], Window(app=app), driver="codex")
    d.dive("tell Sam that I am late")
    assert d.hands.asked[0].startswith(f"Send the message\n\nIn: {app}") and "“I am late”" in d.hands.asked[0]


@pytest.mark.parametrize("keys, asks", [
    ("cmd+shift+d", True), ("shift+command+D", True), ("cmd+b", False), ("cmd+w", False), ("space", False),
    ("cmd+k", True),  # in a language that no list knows
])  # fmt: skip
def test_a_shortcut_does_what_the_menus_say(does, keys, asks):
    menus = {"cmd+shift+d": "Message > Send", "cmd+b": "Format > Bold", "cmd+k": "Ablage > Alles löschen"}
    d = does("do it", f"press {keys}", Window(app="Mail", menus=menus), {"Ablage > Alles löschen": "deletes"})
    assert bool(d.hands.asked) is asks and d.hands.did[0][0] == "press"


@pytest.mark.parametrize("cursor, asks", [("Text", False), (None, True), ("Ann, see you on Monday", True)])
def test_delete_takes_a_letter_or_a_whole_mail(does, cursor, asks):
    d = does("take that away", "press delete", Window("Ann, see you on Monday", app="Mail", role="row", cursor=cursor))
    assert bool(d.hands.asked) is asks


@pytest.mark.parametrize("app, asked", [("WhatsApp", 1), ("Safari", 0)])
def test_forward_opens_a_list_and_then_it_sends(diver, monkeypatch, app, asked):
    d = diver([["end"]], Window("Forward", "Karim Benali", app=app))
    for line in ("click 1", "click 2", "click 1"):
        d.act(line)
    assert len(d.hands.asked) == asked and d.hands.did.count(("click", "Forward")) == 2
    d.act("click 1")  # it was sent, so this is another message
    assert len(d.hands.asked) == asked
    monkeypatch.setattr("echodive.core.diver.PASSES_ON", 0)
    d.act("click 1")
    assert len(d.hands.asked) == asked


@pytest.mark.parametrize("keys, asks", [("cmd+z", False), ("cmd+delete", True)])
def test_to_undo_a_deletion_deletes_nothing(does, keys, asks):
    d = does("take that back", "click 200", Window(menus={keys: "Edit > Undo Delete"}))
    assert bool(d.hands.asked) is asks and d.hands.did == [("click", "Edit > Undo Delete")]


@pytest.mark.parametrize(
    "app, ask, asks", [("Shop", "risky", False), ("Shop", "always", True), ("Terminal", "risky", True)]
)
def test_always_and_in_a_terminal_you_are_asked_about_everything(does, app, ask, asks):
    d = does("take that back", "click 200", Window(app=app, menus={"cmd+z": "Edit > Undo Delete"}), ask=ask)
    assert bool(d.hands.asked) is asks


def test_a_right_click_only_opens_a_menu(does):
    assert not does("what can I do with it?", "right 1", Window("Delete")).hands.asked


@pytest.mark.parametrize("role, label", [
    ("checkbox", "Senden"), ("tab", "Senden"), ("menu", "Senden"),
    ("row", "Wie man eine Nachricht an alle Freunde senden kann"),
])  # fmt: skip
def test_what_only_shows_something_is_not_even_read(does, role, label):
    d = does("that one", "click 1", Window(label, role=role), {label: "sends"})
    assert not d.hands.asked and d.hands.did == [("click", label)]


def test_a_name_is_read_once(does):
    mac = Window("Weiter")
    d, read = does("wait", "wait 0", mac), []
    d.model.does = lambda name: read.append(name) or "moves"
    d.act("click 1")
    d.act("click 1")
    assert read == ["Weiter"] and mac.did == [("click", "Weiter")] * 2 and mac.pointed == ["Weiter"]
