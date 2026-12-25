"""Which button does what you said? With a pretend model: `echodive bench --tasks` tries the real one."""

import pytest

from echodive.brains.openai import Answer
from echodive.core.choose import Chooser, says_its_name
from echodive.core.layout import Layout
from echodive.core.prompts import AIM, CHECK, KINDS, MENUS
from echodive.core.screen import Element, Screen


def chat():
    """Three chats at the left, two messages and a call button at the right, and a field."""
    chats = [("Karim, see you", ""), ("Sara, a photo", "selected"), ("Agence, hello", "")]
    found = [Element(1, "button", "Call", rect=(900, 10, 40, 30))]
    found += [Element(2, "button", "Search", rect=(860, 10, 40, 30))]
    found += [Element(n, "row", name, value, rect=(0, 60 * n, 300, 60), group="Chats", home=1)
              for n, (name, value) in enumerate(chats, 3)]  # fmt: skip
    found += [Element(6, "textfield", "Message", rect=(310, 570, 600, 30))]
    found += [Element(7, "menu", "File", rect=(0, 0, 40, 20))]
    screen = Screen("Talk", 1, "Sara", found, bounds=(0, 0, 1000, 600))
    screen.commands = [Element(1001, "command", "View > Next Chat"), Element(1002, "command", "Window > Zoom")]
    return screen


class Model:
    def __init__(self, line="nothing", menu="nothing", check="N", words=(), which="-", name="-"):
        self.answers = {AIM: f"do it | {which} | {name} | {line}", MENUS: f"do it | {menu}"}
        self.answers |= {CHECK: check, KINDS: "A chat"}
        self.asked, self.words = [], list(words)

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        self.asked.append((turns[0]["content"], turns[-1]["content"], grammar, slot, most))
        return Answer(self.answers[turns[0]["content"]], self.words)


def ask(said, screen=None, **answers):
    model = Model(**answers)
    return Chooser(model).choose(said, screen or chat()), model


def test_the_window_is_a_list_of_lines_with_a_letter_and_a_number():
    layout = chat().layout
    assert [e.label for e in layout.lists[0]] == ["Karim, see you", "Sara, a photo", "Agence, hello"]
    text = layout.text(["chat"])
    assert "A: chat, 3 rows of Chats, left" in text and "A2 Sara, a photo = selected" in text
    assert "A3 Agence, hello (last)" in text and "textfield Message" in text and "File" not in text


def test_the_code_counts_not_the_model():
    choice, _ = ask("the first chat", line="A2", which="1")  # the model points at the wrong line
    assert choice.sure and choice.element.label == "Karim, see you"
    assert ask("the last one", line="A3", which="last")[0].element.label == "Agence, hello"
    assert ask("the one below Karim", line="A1", which="+1", name="Karim")[0].element.label == "Sara, a photo"
    assert ask("the one before Karim", line="A1", which="-1", name="Karim")[0].element is None


def test_a_name_that_you_said_is_looked_at_once_more():
    choice, model = ask("open the chat with Karim", line="A1", name="Karim", check="A")
    assert choice.sure and choice.element.id == 3
    assert [q[0] for q in model.asked] == [KINDS, AIM, CHECK]  # the menus are not needed
    choice, _ = ask("tell Karim that I am late", line="A1", name="Karim", check="N")
    assert not choice.sure and [e.id for e in choice.others] == [3]  # a press on Karim is not all of it


def test_the_first_one_about_something_is_not_simply_the_first_one():
    choice, _ = ask("open the first about cats", line="A1", which="1", name="cats", check="N")
    assert not choice.sure and choice.element is None  # it says so, and what you want is looked for
    choice, _ = ask("open the first of Sara", line="A1", which="1", name="Sara")
    assert choice.sure and choice.named and "Sara" in choice.element.label


def test_only_the_name_needs_no_second_question():
    choice, model = ask("Karim, see you", line="A1", name="Karim")
    assert choice.sure and [q[0] for q in model.asked] == [KINDS, AIM]


def test_the_right_words_and_the_wrong_line_get_a_second_look():
    """The small model wants the basket, and points at a chat."""
    screen = chat()
    screen.elements.append(Element(8, "link", "0 items in basket", rect=(700, 10, 90, 20)))
    more = [Element(n, "button", "Add to basket", rect=(400, 60 * n, 90, 20)) for n in (9, 10)]
    screen.elements += more  # which one of them? They say nothing
    model = Model(line="A1", check="N")
    real = model.ask

    def ask_it(turns, grammar="", *more, **keys):
        question = turns[-1]["content"]
        answer = real(turns, grammar, *more, **keys)
        return Answer("A", []) if turns[0]["content"] == CHECK and "0 items in basket" in question else answer

    model.ask = ask_it
    choice = Chooser(model).choose("open my basket", screen)
    assert choice.sure and choice.element.id == 8 and [e.id for e in choice.others] == [3]
    checks = [asked[1] for asked in model.asked if asked[0] == CHECK]
    assert len(checks) == 2 and "Add to basket" not in checks[1]


def test_a_place():
    assert ask("the button at the top right", line="Z1", which="top right", check="B")[0].element.label == "Call"
    layout = chat().layout
    assert layout.nearest("top right", layout.elements).label == "Call"
    assert layout.nearest("bottom", layout.elements).label == "Message"


def test_a_menu_command_only_when_the_window_has_nothing_and_after_a_check():
    choice, model = ask("enlarge the window", menu="Window > Zoom", check="A")
    assert choice.sure and choice.element.id == 1002
    assert [asked[0] for asked in model.asked] == [KINDS, AIM, MENUS, CHECK]
    choice, _ = ask("open the first", menu="View > Next Chat", check="N")
    assert choice.element is None and not choice.sure and [e.id for e in choice.others] == [1001]


def test_a_command_goes_before_the_button_that_closes_the_whole_window():
    screen = chat()
    screen.elements.append(Element(8, "button", "close window", rect=(10, 10, 14, 14)))
    screen.commands.append(Element(1003, "command", "File > Close Tab"))
    code = next(code for code, e in screen.layout.codes.items() if e.id == 8)
    choice, model = ask("close this tab", screen, line=code, name="close", menu="File > Close Tab", check="A")
    assert choice.sure and choice.element.label == "File > Close Tab"
    assert "close window" not in model.asked[-1][1]
    choice, _ = ask("close the window", screen, line=code, name="close", check="A")
    assert choice.sure and choice.element.id == 8


def test_a_weak_check_is_not_sure():
    choice, _ = ask("ring them", line="Z2", check="A", words=[("A", {"A": 0.5, "N": 0.4})])
    assert choice.element is not None and not choice.sure


def test_a_press_would_move_a_slider_to_its_middle():
    screen = chat()
    screen.elements.append(Element(8, "slider", "Volume", "0.3", rect=(400, 300, 100, 20)))
    assert ask("louder", screen, line="Z4")[0].element is None


def test_only_lines_that_exist_can_be_answered():
    _, model = ask("open Sara", line="A2")
    grammar = model.asked[1][2]
    assert '"A3"' in grammar and '"A4"' not in grammar and '"open Sara"' in grammar and '"Karim"' not in grammar


def test_the_window_is_read_before_you_speak():
    model = Model()
    Chooser(model).prepare(chat())
    assert [(slot, most) for _, _, _, slot, most in model.asked[1:]] == [(0, 0), (1, 0)]
    before = model.asked[1][1].removesuffix('""').rstrip()
    model.asked.clear()
    Chooser(model).choose("open Sara", chat())
    assert model.asked[1][1].startswith(before.removesuffix("They say:"))  # so only your words are new


def films():
    """Three films in a column at the right, each with its own small button "More"."""
    names = ("Cats at night", "The blue sea", "How bread is made")
    found = [Element(n, "link", name, rect=(700, 100 * n, 200, 40), home=1, url=f"https://tube.example/watch?v={n}")
             for n, name in enumerate(names, 1)]  # fmt: skip
    found += [Element(n + 3, "button", "More", rect=(940, 100 * n, 30, 30), home=1) for n in (1, 2, 3)]
    return Screen("Safari", 1, "Tube", found, bounds=(0, 0, 1000, 600), page="https://tube.example/")


def test_a_film_is_meant_and_not_the_small_button_that_each_of_them_has():
    choice, model = ask("play the second film", films(), line="B2", which="2", check="A")
    assert choice.sure and choice.element.label == "The blue sea"
    assert (
        "A: chat The blue sea (number 2" in model.asked[-1][1] and "B: button More (of The blue" in model.asked[-1][1]
    )
    choice, _ = ask("what can I do with the second film", films(), line="B2", which="2", check="B")
    assert choice.sure and choice.element.id == 5
    choice, model = ask("more of the second film", films(), line="B2", which="2", check="A")
    assert choice.element.id == 5 and [q[0] for q in model.asked] == [KINDS, AIM]  # you named it


def test_the_first_film_on_the_right_when_all_of_them_are_there():
    assert ask("the first film on the right", films(), line="A1", name="right")[0].element.label == "Cats at night"


def test_six_buttons_with_one_name_belong_to_their_own_line():
    rows = [Element(n, "row", f"Song {n}", rect=(0, 50 * n, 400, 50), home=1) for n in range(1, 4)]
    more = [Element(10 + n, "button", "More", rect=(420, 50 * n + 10, 30, 30), home=1) for n in range(1, 4)]
    layout = Layout([*rows, *more], (0, 0, 600, 400))
    assert [layout.tell(e) for e in more] == ["More (of Song 1)", "More (of Song 2)", "More (of Song 3)"]


def test_a_row_and_its_only_cell_are_one_thing():
    row = Element(1, "row", "Karim", rect=(0, 0, 300, 50))
    layout = Layout([row, Element(2, "cell", "Karim", rect=(2, 1, 290, 48))], (0, 0, 300, 300))
    assert layout.elements == [row]


@pytest.mark.parametrize(
    ("said", "label", "is_it"),
    [
        ("video call", "Video call", True),
        ("this habit changed my life I swear", "10 Morning Habits That Changed My Life", False),
    ],
)
def test_a_sentence_that_is_only_a_name(said, label, is_it):
    assert says_its_name(said, Element(1, "button", label)) is is_it


def test_nothing_on_the_screen():
    assert ask("open it", Screen("Desktop"))[0].element is None
