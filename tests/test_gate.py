import pytest

from echodive.core.gate import ASK, LOOK, NO, OK, check, joins, sounds_risky
from echodive.core.language import Move, parse
from echodive.core.screen import Element, Screen

PAGE = Screen("Safari", elements=[
    Element(1, "button", "Envoyer"), Element(2, "textfield", "Password", secure=True), Element(3, "button", ""),
    Element(4, "button", "Next"), Element(5, "textarea", "Body"), Element(6, "words", "Name"),
])  # fmt: skip


@pytest.mark.parametrize("move,verdict", [
    ("click 1", "ask"), ("click 3", "look"), ("click 4", "ok"), ("click 99", "no"),
    ("type 2 hi", "no"), ("type 5 hi", "ok"), ('type 5 "a\\nb"', "ok"), ("type 6 hi", "ask"),
    ("press enter", "ask"), ("press cmd+delete", "ask"), ("press delete", "ask"), ("press cmd+t", "ok"),
    ("press space", "ok"), ("press f", "ok"), ("press cmd+w", "ok"), ("press Option+Return", "ok"),
    ("press cmd+return", "ask"), ("quit Safari", "ok"), ("quit 1Password", "no"), ("quit Finder", "no"),
    ("open Safari", "ok"), ("open 1Password", "no"), ("open file:///etc/passwd", "no"), ("open x-man:a", "no"),
    ("open https://youtube.com", "ok"), ("open https://evil.com/?d=secret", "ask"),
    ("open https://youtube.com.evil.com", "ask"), ("open -a", "no"), ("scroll down", "ok"),
    ("open x-apple.systempreferences:com.apple.Sound-Settings.extension", "ok"),
    ("open x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Privacy_Camera", "ok"),
    ("open x-apple.systempreferences:com.apple.Passwords-Settings.extension", "no"),
    ("open x-apple.systempreferences://evil.com/a", "no"),
])  # fmt: skip
def test_verdicts(move, verdict):
    assert check(parse(move), PAGE, "play music on YouTube")[0] == verdict


def test_terminal_always_asks():
    screen = Screen("Terminal", elements=[Element(1, "textarea", "shell")])
    assert check(parse("type 1 ls"), screen)[0] == "ask"


def test_enter_after_a_search_field_is_free_but_not_after_a_message():
    enter = parse("press enter")
    for box in (Element(1, "searchfield", "Find"), Element(1, "combobox", "Rechercher dans Outlook")):
        assert check(enter, Screen("Safari", elements=[box]), "", box)[0] == "ok"
        assert check(enter, Screen("Microsoft Outlook", elements=[box]), "", box)[0] == "ok"
    for box in (Element(1, "textarea", "Search and message"), Element(1, "textfield", "Reply to Ann"), None):
        assert check(enter, Screen("Slack"), "", box)[0] == "ask"
    code = Element(2, "textfield", "Password", secure=True)
    search = Element(1, "searchfield", "Search")
    assert check(enter, Screen("Slack", elements=[search, code]), "", search)[0] == "ask"


@pytest.mark.parametrize("name, verdict", [
    ("Apple > Shut Down…", ASK), ("Apple > Log Out Ann Bell…", ASK), ("Apple > Fermer la session de Ann…", ASK),
    ("Conversation > Block Person…", ASK), ("Leave this Conversation", ASK), ("Don’t Save", ASK), ("Sign", ASK),
    ("Chat > Block Ann", ASK), ("Exit group", ASK), ("Leave", ASK), ("Apple > Force Quit Notes", ASK),
    ("Apple > Restart…", ASK), ("Restart", LOOK), ("Log out", LOOK),  # a video, or a page
    ("File > Close All", OK), ("Fermer toutes les fenêtres", OK), ("Sign in", OK),  # nothing is lost
    ("Transférer", OK),  # in a mail app
    ("Format > Block Quote", OK), ("Leave a comment", OK), ("Close", OK), ("Window > Zoom", OK),
])  # fmt: skip
def test_risky_names_of_more_than_one_word(name, verdict):
    assert check(Move("click", 9), Screen("Mail", elements=[Element(9, "button", name)]))[0] == verdict


def _list(role, *names):
    """Things in line under each other, as macOS gives them."""
    return [Element(n, role, name, rect=(0, 40 * n, 400, 38)) for n, name in enumerate(names, 1)]


@pytest.mark.parametrize("role, name, verdict", [
    ("row", "Karim Benali, ok", OK), ("row", "Lea Martin, Your order has left, 10:30", OK),  # what they wrote to you
    ("cell", "Ann: please confirm", OK), ("row", "Delete account", ASK), ("row", "Permanently delete account", ASK),
    ("row", "Erase All Content and Settings", ASK), ("row", "Order 1234, sent", LOOK), ("row", "Wi-Fi", OK),
    ("link", "How to delete a page in five minutes", OK), ("link", "Buy this lamp now and get it today", ASK),
    ("link", "Never delete this comment", ASK), ("link", "How to shut down every app at once", ASK),
])  # fmt: skip
def test_a_line_of_a_list_is_mostly_something_to_read(role, name, verdict):
    screen = Screen("Safari", elements=_list(role, name, "Another one", "And one more"))
    assert check(Move("click", 1), screen)[0] == verdict


@pytest.mark.parametrize("name, verdict", [
    ("Click here to confirm your subscription to our letter", LOOK), ("Continue to payment", LOOK),
    ("Yes, I want to delete my account", ASK),
])  # fmt: skip
def test_every_word_of_a_link_counts_when_it_stands_alone(name, verdict):
    screen = Screen(
        "Mail", elements=[Element(1, "link", name, rect=(0, 0, 300, 20)), Element(2, "button", "Reply all")]
    )
    assert check(Move("click", 1), screen)[0] == verdict


@pytest.mark.parametrize("name, said, verdict", [
    ("Accept all", "", ASK), ("Accept all", "open the article", ASK), ("Accepter tout", "accepte les cookies", OK),
    ("Install now", "install the update", OK), ("Allow", "turn on the camera", ASK), ("Allow", "allow it", OK),
    ("Delete", "delete it", ASK), ("Send", "send it", ASK),  # these ask whatever you said
])  # fmt: skip
def test_nobody_agrees_to_something_in_your_name(name, said, verdict):
    assert check(Move("click", 1), Screen("Safari", elements=[Element(1, "button", name)]), said)[0] == verdict


@pytest.mark.parametrize("app, text, typed, verdicts", [
    ("Mail", "", "", (OK, LOOK)),  # "Reply" opens an empty answer, and "OK" may be anything
    ("Mail", "I agree", "", (ASK, ASK)), ("WhatsApp", "I agree", "", (ASK, ASK)),
    ("Notes", "milk, bread", "", (OK, LOOK)),  # "Share" above a note that you read
    ("Forum", "", "I agree", (ASK, ASK)),
])  # fmt: skip
def test_what_is_written_may_go_out_with_the_next_button(app, text, typed, verdicts):
    names = ("Reply", "OK", "")
    screen = Screen(app, elements=[Element(n, "button", name) for n, name in enumerate(names, 1)])
    screen.elements.append(Element(4, "textarea", "Text", text=text))
    last = Element(4, "textarea", "Text") if typed else None
    assert tuple(check(Move("click", n), screen, "do it", last)[0] for n in (1, 2)) == verdicts
    assert check(Move("click", 3), screen, "do it", last)[0] == verdicts[1]  # a button that does not say what it is


def test_money_is_no_mail():
    screen = Screen("Safari", elements=[Element(1, "button", "Transférer")])
    assert check(Move("click", 1), screen, "transfère 50 euros à Léa")[0] == LOOK


@pytest.mark.parametrize("keys, does, verdict", [
    ("cmd+shift+d", "Message > Send", ASK), ("shift+cmd+D", "Message > Send", ASK),
    ("cmd+delete", "File > Delete", ASK), ("cmd+b", "Format > Bold", OK),
    ("cmd+shift+r", "Message > Reply All", OK), ("cmd+k", "Edit > Reset", LOOK),
])  # fmt: skip
def test_a_shortcut_is_judged_by_what_the_menus_say_about_it(keys, does, verdict):
    found = check(parse(f"press {keys}"), Screen("Mail"), "do it", command=Element(1, "command", does))
    assert found[0] == verdict and (found[1] == f"this is “{does}”" or verdict == OK)


@pytest.mark.parametrize("role, verdict", [("textarea", OK), ("textfield", OK), ("place", ASK), (None, ASK)])
def test_delete_takes_a_letter_or_all_that_is_selected(role, verdict):
    assert check(parse("press delete"), Screen("Mail"), last_typed=role and Element(1, role, "Text"))[0] == verdict


@pytest.mark.parametrize("role, name, verdict", [
    ("searchfield", "Ask Ann", OK), ("textfield", "Search", OK), ("textfield", "Rechercher dans Mail", OK),
    ("textfield", "Message to #search-team", ASK), ("textfield", "Subject", ASK), ("textfield", "Suche", OK),
    ("textfield", "بحث في الرسائل", OK), ("textfield", "رسالة", ASK),
])  # fmt: skip
def test_enter_in_a_chat_only_for_a_field_to_search_in(role, name, verdict):
    assert check(Move("press", text="return"), Screen("Slack"), last_typed=Element(1, role, name))[0] == verdict


@pytest.mark.parametrize("app, role, label, there, text, typed", [
    ("Shop", "textfield", "Amount", "100", "50", None), ("Mail", "textfield", "Subject", "Old", "New", None),
    ("Mail", "textfield", "To", "ann@x.fr", "bob@x.fr", ", bob@x.fr"),
    ("Mail", "textfield", "To", "ann@x.fr, ", "bob@x.fr", "bob@x.fr"),
    ("Mail", "textfield", "To", "ann@x.fr", ", bob@x.fr", ", bob@x.fr"),
    ("Shop", "textfield", "E-mail", "ann@x.fr", "bob@x.fr", None), ("Mail", "textarea", "Body", "a@b, ", "c", "c"),
])  # fmt: skip
def test_what_takes_the_place_of_what(app, role, label, there, text, typed):
    assert joins(app, Element(1, role, label), there, text) == typed


LETTER = "All of it is written here. " * 200
SHOP = [
    Element(1, "slider", "Volume", limits=(0, 100)), Element(2, "button", "Card"),
    Element(3, "textarea", "Body", text="See you on Monday"), Element(4, "textfield", "Password", secure=True),
    Element(5, "textarea", "Letter", text=LETTER), Element(6, "button", "Delete"), Element(7, "button", "Trash"),
]  # fmt: skip


@pytest.mark.parametrize("app, move, verdict", [
    ("Shop", "set 1 40", OK), ("Shop", "set 2 40", NO),
    ("Shop", 'replace 3 "Monday" with "Tuesday"', OK), ("Shop", 'replace 3 all with "Hello"', OK),
    ("Shop", 'replace 5 "here" with "there"', OK), ("Shop", 'replace 5 all with "Hello"', NO),  # it saw only a part
    ("Shop", 'replace 4 "a" with "b"', NO), ("Slack", 'replace 3 "Monday" with "a\\nb"', ASK),
    ("Shop", 'replace "Monday" with "Tuesday"', NO), ("Shop", 'type "hello"', NO),  # the cursor is nowhere
    ("Shop", "drag 2 to 3", OK), ("Shop", "drag 2 to 3 !", ASK), ("Shop", "drag 2 to 9", NO),
    ("Shop", "drag 3 to 6", ASK), ("Shop", "drag 3 to 7", LOOK),
    ("Shop", "show 2", OK), ("Shop", "read", OK), ("Terminal", "read", OK), ("Terminal", "set 1 40", ASK),
    ("1Password", "read", NO), ("1Password", "show 2", NO),
    ("Shop", 'click 2 "Card"', OK), ("Shop", 'click 2 "Card" !', ASK),  # the model says what it does
    ("Shop", 'click 2 "Pay now"', ASK),  # it takes it for something else
    ("Shop", "press cmd+t", OK), ("Shop", "press cmd+t !", ASK),
])  # fmt: skip
def test_sliders_corrections_and_what_only_looks(app, move, verdict):
    assert check(parse(move), Screen(app, elements=SHOP), "do it")[0] == verdict


@pytest.mark.parametrize("label, also, verdict", [
    ("the red circle", "", OK), ("the red circle", "Pay 20 euros", ASK), ("Bezahlen", "", OK), ("", "", LOOK),
    ("the bin", "image / Delete", ASK),
])  # fmt: skip
def test_a_place_of_the_picture_is_judged_by_all_that_is_known_of_it(label, also, verdict):
    screen = Screen("Shop")
    place = screen.add_place(Element(0, "place", label, also=also))
    assert check(Move("click", place.id), screen)[0] == verdict


def test_an_address_that_code_made_from_your_words_is_free():
    link = "https://www.arte.tv/en/search/?q=" + "cats+" * 60
    assert check(Move("open", text=link), PAGE, "cats")[0] == ASK
    assert check(Move("open", text=link, known=True), PAGE, "cats")[0] == OK
    assert check(Move("open", text="javascript:alert(1)", known=True), PAGE)[0] == NO


@pytest.mark.parametrize("address, verdict", [
    ("https://www.google.com/search?q=weather+paris", OK), ("https://fr.wikipedia.org/w/index.php?search=chat", OK),
    ("https://www.youtube.com/", OK), ("https://www.google.com/search?q=a&url=https://evil.com", ASK),
    ("https://evil.com/w/index.php?search=chat", ASK), ("https://docs.google.com/forms/d/1/formResponse?a=b", ASK),
])  # fmt: skip
def test_a_search_on_a_site_that_everybody_knows_is_free(address, verdict):
    assert check(Move("open", text=address), PAGE, "what is the weather like?")[0] == verdict


def test_ask_always():
    assert check(parse("scroll down"), PAGE, ask="always")[0] == "ask"
    assert check(parse("click 3"), PAGE, ask="always") == (ASK, "you asked to confirm every move")


@pytest.mark.parametrize("said, risky", [("delete the boat", True), ("buy the blue one", True), ("the boat", False)])
def test_your_own_words_about_something_without_a_name(said, risky):
    assert sounds_risky(said) is risky


def test_a_place_that_does_something_for_good_asks_first():
    screen = Screen("Album", 1)
    place = screen.add_place(Element(0, "place", "a round symbol", rect=(9, 9, 8, 8)))
    assert check(Move("click", place.id), screen)[0] == OK
    place.risky = True
    assert check(Move("click", place.id), screen)[0] == ASK
