import pytest

from echodive.core.instinct import exactly_named, is_stop, remembered
from echodive.core.language import Move, answer_so_far, grammar, lines, parse, shortcut
from echodive.core.screen import Element, Screen


def test_valid_moves():
    assert parse('type 3 "a \\"b\\""') == Move("type", 3, 'a "b"')
    assert parse("- click [12]") == Move("click", 12)
    assert parse("2. press Cmd+T") == Move("press", text="cmd+t")
    assert parse("wait 99") == Move("wait", text="5.0")
    assert parse("quit Google Chrome") == Move("quit", text="Google Chrome")


@pytest.mark.parametrize(
    "line", ["rm -rf /", "click", "click Send", "scroll sideways", "type 3", "I will click 3", "", "quit", "quit 12"]
)
def test_everything_else_is_refused(line):
    assert parse(line) is None


@pytest.mark.parametrize(
    "line, move",
    [
        ("press return !", Move("press", text="return", risky=True)),
        ("press cmd+return!", Move("press", text="cmd+return", risky=True)),
        ("press !", Move("press", text="!")),  # a key of its own
        ("press shift+!", Move("press", text="shift+!")),
        ("click 12!", Move("click", 12, risky=True)),
        ("drag 3 to 4 !", Move("drag", 3, "4", risky=True)),
        ('type 7 "hi" !', Move("type", 7, "hi", risky=True)),
        ("type 7 Bonjour !", Move("type", 7, "Bonjour !")),  # this belongs to the text
        ("open Yahoo!", Move("open", text="Yahoo!")),
        ('end "Fini !"', Move("end", text="Fini !")),
    ],
)
def test_the_mark_of_a_press_that_sends_something(line, move):
    assert parse(line) == move


@pytest.mark.parametrize(
    "line, move",
    [
        ('click @412,300 "the red circle"', Move("click", spot=(412, 300), proof="the red circle")),
        ("double (412, 300)", Move("double", spot=(412, 300))),
        ('click 12 "Senden" !', Move("click", 12, proof="Senden", risky=True)),  # it sends, in whatever language
        ("drag 3 to @50,60", Move("drag", 3, onto=(50, 60))),
        ('drag @1,2 "the card" to @50,60', Move("drag", spot=(1, 2), onto=(50, 60))),
        ("drag 3 to 4", Move("drag", 3, "4")),
        ("set 7 540", Move("set", 7, "540")),
        ("set [7] to 50%", Move("set", 7, "50%")),
        ("set 7 +30", Move("set", 7, "+30")),
        ('replace 5 "lundi" with "mardi"', Move("replace", 5, "mardi", old="lundi")),
        ('replace "lundi" by "mardi"', Move("replace", None, "mardi", old="lundi")),  # where the cursor is
        ('replace 5 all with "Bonjour"', Move("replace", 5, "Bonjour")),
        ('replace 5 "sauf \\"lui\\"" with ""', Move("replace", 5, "", old='sauf "lui"')),
        ('type "at the cursor"', Move("type", text="at the cursor")),
        ('type 5 top "Hello,\\n"', Move("type", 5, "Hello,\n", top=True)),
        ('type 5 "top of the list"', Move("type", 5, "top of the list")),
        ("read", Move("read")),
        ("read 5", Move("read")),  # always the whole window
        ("scroll 12 down", Move("scroll", 12, "down")),
        ("scroll up 12", Move("scroll", 12, "up")),
        ("show 4", Move("show", 4)),
    ],
)
def test_moves_for_sliders_texts_and_places(line, move):
    assert parse(line) == move
    again = parse(str(move))  # as it is written in the journal
    for part in ("verb", "id", "spot", "onto", "text", "old", "top"):
        assert getattr(again, part) == getattr(move, part)


@pytest.mark.parametrize(
    "line",
    [
        "set 7", "set 7 loud", 'replace 5 "lundi"', 'replace 5 with "mardi" please', "drag 3", "scroll 12",
        "click @412", "read the mail", 'click 12 and then "Send"', "nothing is left to do",
    ],
)  # fmt: skip
def test_half_a_move_is_no_move(line):
    assert parse(line) is None


def test_what_is_being_said_can_be_read_before_the_line_is_over():
    assert answer_so_far('click 3\nend "The Blender Found') == "The Blender Found"
    assert answer_so_far('end "He said \\"yes\\", and') == 'He said "yes", and'
    assert answer_so_far("click 3\ncli") == "" and answer_so_far('type 3 "end') == ""


def test_the_grammar_knows_sliders_and_written_texts():
    note = Element(3, "textarea", "Note", value="milk")
    note.text = "milk"
    sound = Element(4, "slider", "Volume", value="40", limits=(0, 100))
    rules = grammar(Screen("Notes", 1, elements=[Element(1, "button", "New"), Element(2, "textarea"), note, sound]))
    assert 'set ::= "set " ("4")' in rules and 'replace ::= "replace " ("3")' in rules
    assert 'click ::= "click " ("1" | "2" | "3")' in rules  # pressing a slider would mean its middle
    assert 'type ::= "type " ("2" | "3")' in rules


def test_lines_come_out_early_and_thinking_is_dropped():
    assert list(lines(["<thi", "nk>click 9\nclick 8</th", "ink>cli", "ck 1\ndo", "ne"])) == ["click 1", "done"]
    assert list(lines(["<think>click 1"])) == []


def test_new_elements_get_a_star():
    before = Screen("Mail", 1, elements=[Element(1, "button", "New")])
    after = Screen("Mail", 1, elements=[Element(1, "button", "New"), Element(2, "button", "Send")])
    assert '[2]* button "Send"' in after.render(before) and "[1] " in after.render(before)
    assert "*" not in after.render()


@pytest.mark.parametrize("keys, one", [
    ("shift+command+D", "cmd+shift+d"), ("cmd+shift+d", "cmd+shift+d"), ("Option+Return", "alt+enter"),
    ("esc", "escape"), ("cmd+backspace", "cmd+delete"), ("space", "space"),
])  # fmt: skip
def test_a_shortcut_has_one_spelling(keys, one):
    assert shortcut(keys) == one


def test_stop_words():
    assert is_stop("Arrête !") and is_stop("stop.") and not is_stop("stop the music")


def test_the_whole_name_of_one_button():
    """A page writes the key of a button behind its name. Nobody says that."""
    found = [Element(1, "button", "Pause (k)"), Element(2, "button", "Reply"), Element(3, "button", "Reply all")]
    menus = [Element(1001, "command", "View > Reply"), Element(1002, "command", "View > Zoom In")]
    page = Screen("Safari", elements=found, commands=menus)
    assert exactly_named("Pause.", page).id == 1 and exactly_named("pause k", page).id == 1
    assert exactly_named("reply", page).id == 2 and exactly_named("zoom in", page).id == 1002
    assert exactly_named("zoom in", page, menus=False) is None and exactly_named("reply to them", page) is None


def test_memory_needs_exactly_one_match():
    one = Screen("Mail", 1, elements=[Element(4, "button", "New")])
    two = Screen("Mail", 1, elements=[Element(4, "button", "New"), Element(5, "button", "New")])
    assert remembered('click "New"', one) == Move("click", 4)
    assert remembered('click "New"', two) is None and remembered('click ""', one) is None
    assert remembered('type "Body"', one) is None and str(remembered("press cmd+t", one)) == "press cmd+t"


def test_the_grammar_leaves_out_what_was_tried():
    two = Screen("Mail", 1, elements=[Element(1, "button", "New"), Element(2, "textfield", "To")])
    assert 'click ::= "click " ("1" | "2")' in grammar(two) and '"tab"' in grammar(two)
    after = grammar(two, {"click 1", "press tab"})
    assert 'click ::= "click " ("2")' in after and '"tab"' not in after
    assert grammar(two).startswith('root ::= move ("\\n" move)? ("\\n" move)? ("\\n" move)? "\\n"?')
    assert grammar(two, most=1).startswith('root ::= move "\\n"?')
    assert grammar(two, reached=True).startswith("root ::= done") and "click" not in grammar(two, reached=True)


@pytest.mark.parametrize("line", ["press 4", "press element[5]"])
def test_a_number_is_not_a_key(line):
    assert parse(line) is None
