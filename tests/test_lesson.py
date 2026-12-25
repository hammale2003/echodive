import pytest

from echodive.core.instinct import remembered
from echodive.core.language import Move, grammar, parse, words_only
from echodive.core.lesson import Lesson, fill, match, parts, without_words
from echodive.core.screen import Element, Screen


def mail(*fields):
    lesson = Lesson()
    lesson.click("Mail", "New")
    for label, text in fields:
        lesson.click("Mail", label, field=True)
        lesson.type("Mail", label, text)
    lesson.press("Mail", "cmd+s")
    return lesson


def test_your_words_become_blanks():
    lesson = mail(("To", "Sam"), ("Subject", "Dinner"), ("Message body", "Hi Sam, I am late"))
    goal, steps, fixed = lesson.learn("Write to sam about dinner.")
    assert goal == "Write to {to} about {subject}"
    assert steps == [
        "open Mail", 'click "New"', 'type "To" = "{to}"', 'type "Subject" = "{subject}"',
        'type "Message body" = "Hi {to}, I am late"', "press cmd+s",
    ]  # fmt: skip
    assert fixed == ["Hi Sam, I am late"]
    assert without_words(steps)[4] == 'type "Message body"'
    words = match(goal, "write to Marie Curie about  the trip!")
    assert words == {"to": "Marie Curie", "subject": "the trip"}
    assert fill(steps, words)[4] == 'type "Message body" = "Hi Marie Curie, I am late"'


def test_only_whole_words_are_blanks():
    goal, _, _ = mail(("To", "Sam")).learn("same thing for the team")
    assert goal == "same thing for the team"


def test_a_lesson_never_matches_everything():
    goal, _, _ = mail(("To", "write to Sam")).learn("write to Sam")
    assert "{" not in goal and match(goal, "delete my files") is None


def test_quotes_and_braces_survive():
    lesson = mail(("Body", 'say "hi" {now}'))
    _, steps, _ = lesson.learn("greet everybody")
    screen = Screen("Mail", 1, elements=[Element(1, "textarea", "Body")])
    assert remembered(fill(steps, {})[2], screen) == Move("type", 1, 'say "hi" (now)')


def test_two_fields_with_one_name_are_left_to_the_model():
    twins = Screen("Mail", 1, elements=[Element(1, "textfield", "Name"), Element(2, "textfield", "Name")])
    assert remembered('type "Name" = "x"', twins) is None


@pytest.mark.parametrize(
    "answer,words", [(['"See ', 'you"'], "See you"), (["<think>x</think>\n", "Hello"], "Hello"), ([], "")]
)
def test_words_only(answer, words):
    assert words_only(answer) == words


def test_done_with_proof():
    move = parse('done "All \\"set\\"" seen "Message sent"')
    assert move.text == 'All "set"' and move.proof == "Message sent"
    assert parse('done "ok"').proof == "" and '" seen "' in grammar(Screen("Mail"))


def test_a_lesson_is_shown_in_your_own_words():
    shown = parts("write to {to} that {body}", "Write to Sam that I am late.")
    assert shown == [["write to ", False], ["Sam", True], [" that ", False], ["I am late", True]]
