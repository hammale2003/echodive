"""What did you mean? The model on this Mac says it, also when a brain in the cloud does the work."""

import pytest

from echodive.brains import BrainError
from echodive.brains.openai import Answer
from echodive.core.meaning import DO_IT, NO, ONLY_YES, OTHER, Meaning
from echodive.core.prompts import HANDS, RULES
from echodive.core.question import Question
from echodive.core.talk import HOW_TO_ALLOW, NOT_AN_ORDER, SAY_IT, Talk
from echodive.sim import PretendDesk

SEND = {"what": "Click “Send”", "app": "Outlook", "why": "the button says “Send”"}


class Says:
    def __init__(self, answer):
        self.answer, self.asked = answer, []

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        self.asked.append(turns[-1]["content"])
        return Answer(self.answer)


def cloud(diver):
    """Codex drives, and the model on this Mac listens."""
    d = diver([['done "x"']], PretendDesk(), driver="codex")
    d.helper, d.told = "local", []
    d.on_result = d.told.append
    return d


@pytest.mark.parametrize(
    "said, model, meaning",
    [
        ("Click on it.", "do it", DO_IT),
        ("Send.", "do it", ONLY_YES),  # one word is too little
        ("Envoie-le", "do it", DO_IT),
        ("Yes.", "only yes", ONLY_YES),
        ("Wait.", "no", NO),
        ("Nice day.", "other", OTHER),
        ("Click on it.", "do it, surely", OTHER),  # not one of the four answers: nothing is allowed
        ("Click on it.", "", OTHER),
    ],
)
def test_only_a_clear_answer_counts(said, model, meaning):
    assert Meaning(Says(model)).answer("Click “Send”, in Outlook", said) == meaning


def test_the_ear_hears_which_button_it_is_about():
    q, brain = Question("confirm", "long text", SEND), Says("no")
    Meaning(brain).answer(q.short, "Not now.")
    assert "Click “Send”, in Outlook. HEARD: Not now." in brain.asked[0]
    assert Question("confirm", "Close\nit?").short == "Close it?"


ASKED = "Would you mind opening Mail and starting a new message, please?"


@pytest.mark.parametrize(
    "model, steps",
    [
        ("APP Mail\nDO starting a new message", [("APP", "Mail"), ("DO", "starting a new message")]),
        ("APP Mail\nDO delete everything", [("APP", "Mail")]),  # these are not your words
        ("FIND a new message", [("FIND", "a new message")]),
        ("DO Would you mind opening Mail and starting a new message", [("DO", ASKED)]),
        ("DO", [("DO", ASKED)]), ("", [("DO", ASKED)]),
    ],
)  # fmt: skip
def test_a_plan_has_your_own_words(model, steps):
    assert Meaning(Says(model)).plan(ASKED, ["Mail", "Notes"], "Finder") == steps


def test_a_model_can_only_plan_with_your_words_and_the_names_of_this_mac():
    class Grammar(Says):
        def ask(self, turns, grammar="", slot=None, chances=0, most=160):
            self.asked.append(grammar)
            return Answer("DO")

    brain = Grammar("")
    Meaning(brain).plan("ouvre “Mail”, puis écris", ["Mail", "Notes"], "Finder")
    grammar = brain.asked[-1]
    assert 'name ::= "Mail" | "Notes"' in grammar and '"écris"' in grammar and "“Mail”" in grammar
    assert Meaning(brain).plan("word " * 61, [], "Finder") == [("DO", "word " * 61)]  # a letter that you dictate
    assert Meaning(brain).plan("...", [], "Finder") == [("DO", "...")]


def test_yes_and_no_with_how_sure_it_is():
    class Unsure(Says):
        def ask(self, turns, grammar="", slot=None, chances=0, most=160):
            self.asked.append(turns[-1]["content"])
            return Answer("no", [("no", {"no": 0.7, "yes": 0.3})])

    m = Meaning(brain := Unsure(""))
    assert m.is_order("Embiggen")  # a weak yes is enough for an order
    assert not m.corrects("the other one", "click on Send") and not m.comes_later("skip it")
    assert brain.asked[1].startswith("THE MAC DID: click on Send. HEARD: the other one. =>")


@pytest.mark.parametrize(
    "said, means, answer, told",
    [
        ("Click on it.", "do it", True, ""),
        ("Send the email.", "do it", True, ""),
        ("Yes.", "only yes", None, HOW_TO_ALLOW),
        ("Not that address.", "no", False, ""),
        ("He sends it on Friday.", "other", None, SAY_IT),
        ("No, never.", "do it", False, ""),  # the model may be wrong, and a no stays a no
    ],
)
def test_your_own_words_answer_the_window(diver, said, means, answer, told):
    d = cloud(diver)
    d.brain.means[said] = means
    d.question = Question("confirm", "Click “Send”", SEND)
    assert Talk(d, live=True).final(said) == told
    assert d.question.answer is answer


def test_without_a_model_on_this_mac_simple_words_still_work(diver):
    d = cloud(diver)
    for broken in (False, True):
        if broken:
            d.make_brain = lambda *_: Broken()
        else:
            d.helper = ""
        for said, answer in (("Yes, do it.", True), ("No.", False), ("The weather is nice.", None)):
            d.question = Question("confirm", "Click “Send”", SEND)
            Talk(d, live=True).final(said)
            assert d.question.answer is answer
        d.helper, d.question = "local", None


class Broken:
    def ask(self, *_, **__):
        raise BrainError("no model")


def test_a_cloud_brain_never_gets_your_conversation(diver):
    d = cloud(diver)
    asked = []
    local, make = d.brain, d.make_brain
    d.make_brain = lambda cfg, name: asked.append(name) or make(cfg, name)
    assert Talk(d, live=True).final("The weather is nice today.") == ""
    while d.todo is not None or d.busy.locked():
        pass
    assert set(asked) == {"local"} and local.prompts == []
    assert d.told == [NOT_AN_ORDER] and d.hands.did == []


def test_big_models_are_told_not_to_send_by_themselves():
    assert "Never send" in HANDS and "Never send" not in RULES


@pytest.mark.parametrize("answer, risky", [
    ("sends", True), ("publishes", True), ("buys", True), ("deletes", True), ("opens", False), ("selects", False),
    ("Changes the colour.", False), ("It sends the letter.", True), ("", True),  # not clear: you are asked
])  # fmt: skip
def test_what_a_click_without_a_name_does(answer, risky):
    brain = Says(answer)
    assert Meaning(brain).cannot_be_undone("click on the paper plane", "a paper plane") is risky
    assert brain.asked[0].endswith("The click: a paper plane")


def test_a_search_and_a_thing_that_you_name():
    assert Meaning(Says("yes")).searches("search for grey shoes")
    assert not Meaning(Says("no")).searches("the grey shoes")
