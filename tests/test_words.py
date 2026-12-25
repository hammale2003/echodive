"""Which words of a text are meant, and which value of a slider."""

import pytest

from echodive.core.words import clock, correction, counts_seconds, nearest, number, only_place, same_words, value_of

MAIL = "Hello Karim,\n\nCan we meet on Monday at 10? I bring “the plan”.\n\nThanks,\nSara"


def corrected(before, after):
    """What the text is once the correction is made."""
    old, new = correction(before, after)
    start, length = only_place(before, old) if old else (0, len(before))
    return before[:start] + new + before[start + length :]


@pytest.mark.parametrize(
    "asked, now, limits, value",
    [
        ("540", 12, (0, 634), 540),
        ("9:00", 12, (0, 634), 540),  # a moment of a video
        ("1:02:03", 0, (0, 7200), 3723),
        ("50%", 12, (0, 634), 317),
        ("50%", 0, (20, 40), 30),  # half of its range, and not half of its highest value
        ("+30", 12, (0, 634), 42),
        ("+1:30", 12, (0, 634), 102),
        ("-30", 12, (0, 634), 0),  # to the beginning, and not an error
        ("+10%", 100, (0, 200), 120),
        ("0,5", 0, (0, 1), 0.5),
        ("-10", 0, (-50, 50), -10),  # a value of its range, and not a step
    ],
)
def test_the_value_of_a_slider(asked, now, limits, value):
    assert value_of(asked, now, limits) == value


@pytest.mark.parametrize("asked, now, limits", [("900", 0, (0, 634)), ("50%", 3, None), ("+5", None, (0, 9))])
def test_a_value_that_makes_no_sense(asked, now, limits):
    with pytest.raises(RuntimeError):
        value_of(asked, now, limits)


def test_a_slider_that_counts_seconds():
    """Proven by what it says itself, in whatever language."""
    assert counts_seconds(431, (0, 634), "7 Minutes 11 Seconds of 10 Minutes 34 Seconds")
    assert counts_seconds(431, (0, 634), "7 minutes et 11 secondes sur 10 minutes et 34 secondes")
    assert counts_seconds(3, (0, 634), "0:03 / 10:34") and counts_seconds(3723, (0, 7200), "1:02:03 of 2:00:00")
    for told in ("40 %", "40 of 100", "", "volume 40"):
        assert not counts_seconds(40, (0, 100), told)


def test_how_a_number_and_a_time_are_written():
    assert [number(n) for n in (0, 42.254, 36000, -0.5)] == ["0", "42.25", "36000", "-0.5"]
    assert [clock(n) for n in (42, 545, 5042)] == ["0:42", "9:05", "1:24:02"]


def test_words_that_stand_in_a_text_once():
    assert only_place(MAIL, "Monday") == (MAIL.index("Monday"), 6) and only_place(MAIL, "monday")[1] == 6
    start, length = only_place(MAIL, 'I bring "the plan".')  # a model writes plain quotes
    assert MAIL[start : start + length] == "I bring “the plan”."
    start, length = only_place(MAIL, "Thanks, Sara")  # and a space for a new line
    assert MAIL[start : start + length] == "Thanks,\nSara"
    assert only_place("I am the same", "am") == (2, 2)  # a word, and not a part of another one


def test_words_that_are_not_clear_are_not_touched():
    with pytest.raises(RuntimeError, match="2 times"):
        only_place("Monday or Monday", "Monday")
    with pytest.raises(RuntimeError, match="not in that text"):
        only_place(MAIL, "Tuesday")
    with pytest.raises(RuntimeError):
        only_place(MAIL, " ")


def test_the_same_text_with_other_quotes():
    assert same_words("I’ll “go”\u00a0there", 'I\'ll "go" there') and not same_words("Monday", "Tuesday")


@pytest.mark.parametrize(
    "before, after, old, new",
    [
        (MAIL, MAIL.replace("Monday", "Tuesday"), "Monday", "Tuesday"),
        ("one two one two", "one two one ten", "two one two", "two one ten"),  # "two" and "one two" are there twice
        ("Hello", "Hello Tom", "Hello", "Hello Tom"),
    ],
)
def test_a_text_that_a_model_wrote_again_is_a_small_correction(before, after, old, new):
    assert correction(before, after) == (old, new) and corrected(before, after) == after


@pytest.mark.parametrize(
    "after",
    [
        MAIL.replace("Monday at 10", "Friday at noon"),
        MAIL.replace("Hello Karim", "Dear Mr Karim"),
        MAIL + "\nPS: call me",
        MAIL.replace("\n\nThanks,\nSara", ""),
        "Something else",
    ],
)
def test_every_correction_gives_the_new_text(after):
    assert corrected(MAIL, after) == after


def test_an_empty_line_that_the_model_lost_stays():
    before = "Hi Ann,\n\nI am late.\n\n--\nTom"
    assert correction(before, "Hi Ann,\nI am late. Lea comes too.\n--\nTom") == ("late.", "late. Lea comes too.")
    assert corrected(before, "Hi Ann,\n\nI am late.\nLea comes too.\n\n--\nTom").count("\n") == 6  # a new one
    assert corrected(before, "Hi Ann,\nI am ill.\n--\nTom") == "Hi Ann,\n\nI am ill.\n\n--\nTom"
    assert corrected(before + "\n\nPS", "Hi Ann,\nI am late.\nPS") == "Hi Ann,\n\nI am late.\n\nPS"
    assert corrected("bread\neggs", "milk\nbread\neggs") == "milk\nbread\neggs"


def test_nothing_to_correct():
    assert correction(MAIL, MAIL) is None and correction(MAIL, MAIL.replace("“the plan”", '"the plan"')) is None
    assert correction("a line  \nb", "a line\nb") is None  # a space that nobody sees


def test_the_nearest_of_several():
    text = "Ann, Bob, Ann, Bob"
    assert nearest(text, "Ann", 9) == 10 and nearest(text, "Ann", 1) == 0 and nearest(text, "Tom", 1) is None
