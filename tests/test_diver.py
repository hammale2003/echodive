import time

import pytest

from echodive.brains import BrainError
from echodive.core.choose import NOT_AN_ORDER, Perhaps
from echodive.core.prompts import JUDGE
from echodive.core.screen import Element, Screen
from echodive.core.talk import Talk
from echodive.sim import PretendDesk, PretendMac, ScriptedBrain, demo


def test_a_whole_dive(diver, tmp_path):
    d = diver([["click 1\n"], ['type 3 "secret words"\nclick 4\n'], ['done "sent" seen "Message sent"']])
    assert d.dive("send mail to Sam") == "sent"
    assert d.hands.did == [("click", "New Message"), ("type", "Body", "secret words"), ("click", "Send")]
    assert len(d.hands.asked) == 1 and "Click “Send”" in d.hands.asked[0] and "secret words" in d.hands.asked[0]
    saved = (tmp_path / "routes.jsonl").read_text() + (tmp_path / "journal.jsonl").read_text()
    assert "secret words" not in saved
    assert "SIMILAR DIVE" in d.log.context("send mail to Sam", "Mail")
    assert d.log.history()[-1]["first_move"] is not None


def test_done_before_seeing_the_result_does_not_count(diver):
    d = diver([['click 1\ndone "finished" seen "Body"\n'], ['done "really finished" seen "Body"']])
    assert d.dive("write something") == "really finished"


def test_no_means_no(diver):
    mac = PretendMac(yes=False)
    mac.writing = True
    d = diver([["click 4\nclick 1\n"]], mac)
    assert "you said no" in d.dive("send it now please") and mac.did == []


def test_the_first_move_runs_before_the_model_finishes(diver):
    mac, seen = PretendMac(), []

    class Slow:
        turn = 0

        def think(self, *a):
            self.turn += 1
            if self.turn == 1:
                yield 'type 3 "hello"\n'
                end = time.monotonic() + 3
                while not mac.did and time.monotonic() < end:
                    time.sleep(0.01)
                seen.append(list(mac.did))
            else:
                yield "done"

    mac.writing = True
    diver(Slow(), mac).dive("write something")
    assert seen == [[("type", "Body", "hello")]]


def test_after_a_button_it_looks_before_going_on(diver):
    # "click 1" was written for the first screen. On the next one it could be anything.
    d = diver([["click 1\nclick 1\n"], ['done "x" seen "Body"']])
    d.dive("write something")
    assert d.hands.did == [("click", "New Message")] and len(d.brain.prompts) == 2


def test_it_does_not_go_round_in_circles(diver):
    mac = PretendMac()
    mac.writing = True
    d = diver([['type 3 "hello"\n'], ['type 3 "hello"\n'], ["click 1\n"]], mac)
    assert "stuck" in d.dive("write something")
    assert mac.did == [("type", "Body", "hello"), ("click", "New Message")]
    told = "\n".join(d.brain.prompts)
    assert "already in this field" in told and "Last steps: Write Body, New Message" in d.last_result


def test_the_model_is_told_what_its_move_changed(diver):
    d = diver([["click 1\n"], ['done "x" seen "Body"']])
    d.dive("write something")
    assert 'click 1 "New Message": done. Now on the map: textarea “Body”, button “Send”' in d.brain.prompts[1]


def test_stop_in_the_middle_of_an_answer(diver):
    class Brain:
        def think(self, *a):
            yield "scroll down\n"
            while not d.hands.did:
                time.sleep(0.01)
            d.stop()
            yield "scroll down\n"

    d = diver(Brain())
    assert d.dive("write something") == "Stopped." and len(d.hands.did) == 1


def test_a_note_reaches_the_running_dive(diver):
    prompts = []

    class Brain:
        def think(self, system, prompt, grammar=""):
            prompts.append(prompt)
            if len(prompts) == 1:
                assert d.tell("make it short") == "Noted."
                yield "click 1\nclick 1\n"
            else:
                yield "done"

    d = diver(Brain())
    d.dive("write something")
    assert len(d.hands.did) == 1 and "make it short" in prompts[1]


def test_practice_touches_nothing(diver):
    d = diver([["click 1\n"]], mode="practice")
    assert "would do" in d.dive("write something") and d.hands.did == []


def test_off_means_off(diver):
    d = diver([["click 1\n"]])
    d.switch(False)
    assert "off" in d.dive("write something") and "off" in d.act("click 1") and "off" in d.look()


def test_a_stuck_driver_gets_advice_once(diver):
    deep = ScriptedBrain([["Press New Message."]])
    d = diver([["click 99\n"]], deep=deep)
    d.cfg["deep"] = "claude"
    assert "stuck" in d.dive("write something") and len(deep.prompts) == 1
    assert "Press New Message" in d.brain.prompts[-1]


def test_a_screen_that_changed_is_not_clicked(diver):
    mac = PretendMac()
    mac.still_there = lambda el: False
    diver([["click 1\n"]], mac).dive("write something")
    assert mac.did == []


def test_demo(tmp_path):
    assert demo(tmp_path)


def test_the_app_opens_before_the_model_is_asked(diver):
    d = diver([['done "ok"']])
    d.dive("open Safari and find a flight")
    assert d.hands.did == [("open", "Safari")] and "APP Safari" in d.brain.prompts[0]


def test_the_second_time_comes_from_memory(diver):
    d = diver([["click 1\n"], ['done "ready" seen "Body"']], driver="local")
    d.dive("start a new mail")
    d.hands.__init__()
    d.brain.prompts.clear()
    assert d.dive("Start a new mail!") == "ready"
    assert d.hands.did == [("click", "New Message")] and len(d.brain.prompts) == 1


def test_memory_still_asks_before_sending(diver):
    mac = PretendMac(yes=False)
    mac.writing = True
    d = diver([["done"]], mac)
    d.log.teach("send the mail", ['click "Send"'])
    assert "you said no" in d.dive("send the mail") and mac.did == [] and not d.brain.prompts


def test_memory_that_no_longer_fits_hands_over_to_the_brain(diver):
    d = diver([['done "looked" seen "Inbox"']])
    d.log.learn("send the mail", ['click "Gone"'])
    assert d.dive("send the mail") == "looked" and d.hands.did == []


def test_saying_stop_stops(diver):
    class Brain:
        def think(self, *a):
            d.tell("arrête")
            yield "click 1\n"

    d = diver(Brain())
    assert d.dive("write something") == "Stopped." and d.hands.did == []


def test_opening_something_that_is_not_an_app_goes_to_the_brain(diver):
    class NoSuchApp(PretendMac):
        def open(self, target):
            raise RuntimeError("cannot open")

    assert diver([['done "found it" seen "inbox"']], NoSuchApp()).dive("open the last mail") == "found it"


def test_a_claim_without_proof_is_not_believed(diver, tmp_path):
    # "New Message" was on screen from the start, so it shows nothing.
    d = diver([["click 1\n"], ['done "ready" seen "New Message"']])
    assert d.dive("start a new mail").startswith("Probably done, but I could not prove it")
    assert "not new on the screen" in d.brain.prompts[-1]
    assert d.last_proof == "" and not d.log.goals()


def test_proof_is_kept(diver):
    d = diver([["click 1\n"], ['done "ready" seen "body"']])
    assert d.dive("start a new mail") == "ready" and d.last_proof == "body"
    assert d.log.history()[-1]["proof"] == "body"


def test_a_yes_does_not_cover_a_changed_text(diver):
    class Busy(PretendMac):
        def ask(self, question, stopping):
            super().ask(question, stopping)
            self.body = "something else"

    mac = Busy()
    mac.writing = True
    d = diver([["click 4\n"], ["done"]], mac)
    d.dive("send it now")
    assert ("click", "Send") not in mac.did and "while the owner was deciding" in d.brain.prompts[1]


def test_a_second_send_says_it_is_the_second(diver):
    mac = PretendMac()
    mac.writing = True

    d = diver([["click 4\n"], ["click 1\n"], ["click 4\n"], ["done"]], mac)
    d.dive("send it twice")
    assert "already allowed" not in mac.asked[0] and "already allowed" in mac.asked[1]


def test_an_unconfirmed_click_is_followed_by_a_look(diver):
    class Slow(PretendMac):
        def click(self, screen, el):
            super().click(screen, el)
            return "unsure"

    d = diver([["click 1\nclick 1\n"], ['done "x" seen "Body"']], Slow())
    d.dive("start a new mail")
    assert len(d.hands.did) == 1 and "did not confirm" in d.brain.prompts[1]


def teach(d, sentence, text="Weekly report", keep=True):
    """The owner shows how to write and send a mail, then describes it."""
    d.start_lesson()
    lesson = d.lesson
    lesson.click("Mail", "New Message")
    lesson.type("Mail", "Body", text)
    lesson.click("Mail", "Send")
    d.hands.ask = lambda q, stopping: q.put(sentence if q.kind == "text" else keep)
    said = d.finish_lesson()
    del d.hands.ask
    return said


def test_a_lesson_works_again_with_other_words_and_no_model(diver):
    class NoModel:
        def think(self, *a):
            raise BrainError("no model")
            yield

    d = diver(NoModel())
    assert "you can change “I am late”" in teach(d, "Tell Sam that I am late.", "I am late")
    assert "every step you taught me" in d.dive("tell Sam that the train is stuck")
    assert d.hands.did == [
        ("open", "Mail"), ("click", "New Message"), ("type", "Body", "the train is stuck"), ("click", "Send"),
    ]  # fmt: skip
    assert "Send" in d.hands.asked[-1]


def test_the_model_only_writes_the_words_you_did_not_keep(diver, tmp_path):
    d = diver([['"Fresh words"'], ['done "sent" seen "Message sent"']])
    teach(d, "send the weekly mail", "Old words", keep=False)
    assert "Old words" not in (tmp_path / "lessons.jsonl").read_text()
    assert d.dive("send the weekly mail") == "sent"
    assert ("type", "Body", "Fresh words") in d.hands.did and len(d.brain.prompts) == 2


def test_an_order_ends_a_lesson_that_showed_nothing(diver):
    """ "Teach by showing" was pressed by mistake, and all orders after it were lost."""
    d = diver([["click 1\nend"]])
    d.start_lesson()
    assert d.dive("open Notes") and d.hands.did == [("open", "Notes")]
    assert d.lesson is None and not d.busy.locked() and d.status == "ready"


def test_escape_forgets_a_lesson(diver):
    d = diver([["done"]])
    d.start_lesson()
    d.lesson.click("Mail", "New Message")
    assert "say “stop”" in d.dive("write something") and d.lesson and d.busy.locked() and d.hands.did == []
    Talk(d, live=True).final("Stop.")
    assert d.lesson is None and not d.busy.locked()
    d.start_lesson()
    d.stop()
    assert d.lesson is None and not d.busy.locked() and "No lesson" in d.finish_lesson()
    assert "did not see" in (d.start_lesson() and d.finish_lesson())


def test_a_checkbox_that_changed_is_proof(diver):
    box = Element(1, "checkbox", "Dark mode", "off")
    before, after = Screen("Settings", 1, elements=[box]), Screen("Settings", 1)
    after.elements = [Element(1, "checkbox", "Dark mode", "on")]
    assert before.facts() != after.facts()


def test_the_big_model_may_ask_you_something(diver):
    d = diver([['ask "Which Sam?"\nclick 1\n'], ["click 1\n"], ['done "x" seen "Body"']])
    d.hands.ask = lambda question, stopping: d.hands.asked.append(question.text) or question.put("The tall one")
    d.dive("write something to Sam")
    assert d.hands.asked == ["Which Sam?"] and d.hands.did == [("click", "New Message")]
    assert "asked 'Which Sam?', the owner said 'The tall one'" in d.brain.prompts[1]
    d = diver([['ask "Which Sam?"\n']])
    d.hands.ask = lambda question, stopping: question.put(None)
    assert d.dive("write something to Sam") == "Stopped: no answer to: Which Sam?"
    d = diver([['ask "Which Sam?"\n']], mode="practice")
    assert "would ask you: Which Sam?" in d.dive("write something to Sam") and not d.hands.asked


def test_a_big_model_does_not_make_up_an_address(diver):
    def writes(*turns):
        mac = PretendMac()
        mac.writing = True
        return diver([[turn] for turn in turns], mac)

    wrong, right = 'type 3 "to sam.old@example.com"\n', 'done "x" seen "Body"'
    d = writes(wrong, right)
    d.dive("write something to Sam")
    assert not d.hands.did and "nobody gave you the address sam.old@example.com" in d.brain.prompts[1]
    d = writes(wrong, wrong, right)
    d.dive("write something to Sam")
    assert len(d.hands.did) == 1  # it insists: perhaps it reads it in the picture
    d = writes(wrong, right)
    d.dive("write to sam dot old at example dot com")
    assert len(d.hands.did) == 1  # you said it


@pytest.mark.parametrize("move, what", [
    ('replace 3 "Monday" with "Tuesday"', "Put “Tuesday” in the place of “Monday” in Body"),
    ('replace 3 all with "Hello"', "Put “Hello” in the place of all the text in Body"),
    ("set 5 40", "Move the slider “Volume” to 40"),
    ("press cmd+n", "Press cmd+n"),
])  # fmt: skip
def test_you_are_told_in_full_what_you_allow(diver, move, what):
    mac = PretendMac()
    mac.writing, mac.body, look = True, "See you on Monday", mac.look
    mac.look = lambda: (s := look()).elements.append(Element(5, "slider", "Volume", "10", limits=(0, 100))) or s
    d = diver([[move + "\n"], ["done"]], mac, ask="always")
    d.dive("change something")
    assert mac.asked and mac.asked[0].startswith(what + "\n\nIn: Mail")


def test_the_air_runs_out(diver):
    d = diver([["click 1\n"], ["scroll down\n"], ["scroll up\n"], ["scroll left\n"]], max_steps=2)
    assert "step limit reached" in d.dive("write something")
    d = diver([["click 1\n"], ["scroll down\n"]], max_seconds=-1)
    assert "time limit reached" in d.dive("write something")


class SignedOut:
    """A cloud brain that makes some moves and then fails."""

    def __init__(self, *moves):
        self.moves = list(moves)

    def think(self, *a):
        if not self.moves:
            raise BrainError("claude is signed out")
        yield self.moves.pop(0)


def test_your_local_model_takes_over_from_a_cloud_brain(diver):
    d = diver([['done "ready" seen "Body"']], deep=SignedOut("click 1\n"))
    d.cfg["brain"] = "claude"
    said = d.dive("start a new mail")
    assert said.startswith("ready") and "because claude is signed out" in said
    assert d.hands.did == [("click", "New Message")] and d.log.history()[-1]["brain"] == "local"


def test_a_cloud_brain_never_takes_over_by_itself(diver):
    asked = []

    class Cloud:
        def think(self, *a):
            asked.append(a)
            yield "done"

    d = diver(SignedOut(), deep=Cloud(), driver="local")
    assert "failed" in d.dive("start a new mail") and not asked
    d.cfg["brains"]["local"]["url"] = "https://example.com/v1"  # "local" is only a name: this one is not
    d.cfg["brain"] = "codex"
    assert "failed" in d.dive("start a new mail") and not asked


def test_open_understands_the_words_around_a_name(diver):
    for goal in ("open the Calendar app", "Open Calendar.", "ouvre l'application Calendar", "lance Calendar"):
        d = diver([["done"]])
        d.dive(goal)
        assert d.hands.did == [("open", "Calendar")], goal


class Judge:
    """Clicks, and says whether the goal is reached."""

    def __init__(self, verdict, *answers):
        self.verdict, self.answers, self.questions = verdict, list(answers), []
        self.ask = ScriptedBrain([[""]]).ask  # no button is chosen for these

    def think(self, system, prompt, grammar=""):
        if system == JUDGE:
            self.questions.append(prompt)
            yield self.verdict
        else:
            yield self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def test_it_stops_when_the_goal_looks_reached(diver):
    mac = PretendMac()
    mac.writing = True
    brain = Judge("yes", "click 4\n", 'done "It is sent."')  # no proof: the change on screen is the proof
    d = diver(brain, mac, driver="local")
    assert d.dive("send it now") == "It is sent." and d.last_proof == "the text “Message sent”"
    assert mac.did == [("click", "Send")] and "Message sent" in brain.questions[0]


def test_a_yes_alone_is_not_enough(diver):
    class Frozen(PretendMac):
        def click(self, screen, el):
            self._note("click", el.label)  # and nothing happens on the screen

    brain = Judge("yes", "click 1\n", 'done "Finished."')
    d = diver(brain, Frozen(), driver="local")
    assert "could not prove it" in d.dive("write something") and not brain.questions


def test_a_cloud_brain_is_not_asked_twice(diver):
    brain = Judge("yes", "click 1\n", 'done "x" seen "Body"')
    d = diver([["done"]], deep=brain)
    d.cfg["brain"] = "claude"
    assert d.dive("start a new mail") == "x" and not brain.questions


def test_a_local_model_makes_one_move_and_looks(diver):
    mac = PretendMac()
    mac.writing = True
    d = diver([['type 3 "hello"\nclick 4\n'], ['done "x" seen "hello"']], mac, driver="local")
    assert d.dive("say hello to everybody") == "x" and mac.did == [("type", "Body", "hello")]


# several steps in one request, and talking
def desk(diver, turns, app="Finder", **settings):
    mac = PretendDesk(app)
    return diver(turns, mac, driver="local", **settings), mac


def test_a_request_with_steps_is_done_one_by_one(diver):
    d, mac = desk(diver, [["click 1"], ['type 5 "acheter du pain"'], ['done "made"']])
    d.brain.verdict = "yes"
    asked = "ouvre note, crée une nouvelle note et écris acheter du pain"
    d.brain.plans = {asked: "APP Notes\nDO crée une nouvelle note\nDO écris acheter du pain"}
    said = d.hear("Euh, ouvre note, crée une nouvelle note et écris acheter du pain, s'il te plaît.")
    assert mac.did == [("open", "Notes"), ("click", "New Note"), ("type", "Note text", "acheter du pain")]
    assert d.dives == 1 and d.last_result == said


def test_named_things_need_no_model(diver):
    d, mac = desk(diver, [], app="Notes")
    d.brain.plans = {"ouvre la note course, puis ouvre Safari": "DO ouvre la note course\nAPP Safari"}
    assert d.dive("ouvre la note course, puis ouvre Safari") == "Done, all 2 steps. Opened: Safari"
    assert mac.did == [("click", "Courses"), ("open", "Safari")]


def test_a_failed_step_ends_the_request(diver):
    d, mac = desk(diver, [[""]])
    d.brain.plans = {"active le mode sombre, puis ouvre Safari": "DO active le mode sombre\nAPP Safari"}
    result = d.dive("ouvre Notes, active le mode sombre, puis ouvre Safari")
    assert result.startswith("Step 2 of 3, “active le mode sombre”: I got stuck") and mac.app == "Notes"


@pytest.mark.parametrize("answer, app", [(True, "Mail"), (False, "Safari")])
def test_in_doubt_the_owner_decides_about_the_next_step(diver, answer, app):
    d, mac = desk(diver, [["click 3"], [""]], app="Safari")
    d.brain.plans = {"ajoute les chaussures au panier, puis ouvre Mail": "DO ajoute les chaussures au panier\nAPP Mail"}
    mac.yes = answer
    result = d.dive("ajoute les chaussures au panier, puis ouvre Mail")
    assert mac.app == app and "“Cart: 0 items” became “Cart: 1 items”" in mac.asked[0]
    assert result.startswith("Done, all 2 steps" if answer else "I got stuck")


def test_a_button_that_did_its_work_is_not_pressed_again(diver):
    d, mac = desk(diver, [["click 3"]], app="Safari")
    d.dive("ajoute les chaussures au panier")
    assert len(mac.cart) == 1
    d, mac = desk(diver, [["click 3"], ["click 3"], [""]], app="Safari")
    d.dive("ajoute deux chaussures au panier")
    assert len(mac.cart) == 2


def test_practice_shows_the_steps(diver):
    d, mac = desk(diver, [], mode="practice")
    result = d.dive("ouvre Notes et crée une nouvelle note")
    assert not mac.did and "has 2 steps" in result and "2. crée une nouvelle note" in result


def test_only_your_voice_can_answer_a_question(diver):
    d = diver([["click 1\n"], ['type 3 "hi"\nclick 4\n'], ['done "sent" seen "Message sent"']])
    d.hands.ask = lambda question, stopping: (
        d.tell("yes"),  # another program, such as an MCP client
        said.append((question.done, d.hear("ouvre Safari"), question.done)),
        d.hear("Oui, vas-y."),
    )
    said = []
    assert d.dive("write to Sam") == "sent" and d.hands.sent
    assert said == [(False, "Say yes or no.", False)]


def test_a_spoken_no_and_a_spoken_stop(diver):
    for words, result in (("Non.", "Stopped: you said no"), ("Stop.", "Stopped")):
        d = diver([["click 1\n"], ['type 3 "hi"\nclick 4\n']])
        d.hands.ask = lambda question, stopping, words=words, d=d: d.hear(words)
        assert d.dive("write to Sam").startswith(result) and not d.hands.sent


def test_a_nickname_does_not_open_a_password_app(diver):
    d = diver([])
    d.hands.app_name = lambda text, exact=False: "1Password" if "pass" in text else None
    d.dive("open one pass")
    assert not d.hands.did
    assert "refused" in d.dive("open one pass") and not d.hands.did


def test_the_app_named_at_the_end_opens_first(diver):
    d, mac = desk(diver, [["click 4"], ["click 6"], ['done "Dark mode is on" seen "on"']])
    d.brain.plans = {"turn on dark mode in System Settings": "APP System Settings\nDO turn on dark mode"}
    assert d.dive("turn on dark mode in System Settings").endswith("Dark mode is on")
    assert mac.did == [("open", "System Settings"), ("click", "Appearance"), ("click", "Dark mode")]


def test_a_filled_in_line_is_not_offered_again(diver):
    d, mac = desk(diver, [["click 1"], ['type 3 "sam@example.com"'], ['type 5 "I am late"'], [""]], app="Mail")
    offered = []
    think = d.brain.think
    d.brain.think = lambda system, prompt, grammar="": offered.append(grammar) or think(system, prompt, grammar)
    d.dive("write to sam@example.com that I am late, and send it")
    last = next(line for line in offered[-1].splitlines() if line.startswith("type ::="))
    assert '"3"' not in last and '"4"' in last


def test_the_second_time_also_sees_that_it_is_done(diver):
    for again in range(2):  # the logbook stays, the desk is new
        d, mac = desk(diver, [["click 1"], ['done "made"']] if not again else [['done "made"']], app="Notes")
        d.brain.verdict = "yes"
        assert d.dive("crée une nouvelle note") == "made" and mac.did == [("click", "New Note")]


def test_a_site_is_opened_by_its_name(diver):
    d, mac = desk(diver, [])
    d.hear("Can you open Chrome and then open YouTube please?")
    assert mac.did == [("open", "Google Chrome"), ("open", "https://www.youtube.com")] and not mac.asked
    d, mac = desk(diver, [])
    d.hear("Ouvre YouTube dans Chrome.")
    assert mac.did == [("open", "Google Chrome"), ("open", "https://www.youtube.com")] and not mac.asked


def test_a_typed_request_may_be_polite_too(diver):
    d, mac = desk(diver, [])
    d.tell("Can you open Chrome and then open YouTube please?")
    assert mac.did == [("open", "Google Chrome"), ("open", "https://www.youtube.com")]


def test_an_app_wins_over_a_site_with_the_same_name(diver):
    d, mac = desk(diver, [])
    mac.app_name = lambda text, exact=False: "Spotify" if text == "Spotify" else None
    mac.open = lambda target: mac.did.append(("open", target))
    d.dive("open Spotify")
    d.dive("open Notion")
    assert mac.did == [("open", "Spotify"), ("open", "https://www.notion.so")]


def test_the_first_video_about_something(diver):
    """Word for word what was said to a real Mac, where a small model clicked History, Back and Home."""
    d, mac = desk(diver, [])
    rest = "search for YouTube and pick the first video that talks about agent."
    d.brain.plans = {rest: "FIND YouTube\nFIND agent\nDO pick the first video"}
    d.brain.picks = {"pick the first video": "Video 1"}
    d.hear(
        "Please, can you just open Chrome and then search for YouTube and pick the first video that talks about agent."
    )
    assert mac.did == [
        ("open", "Google Chrome"), ("open", "https://www.youtube.com"),
        ("open", "https://www.youtube.com/results?search_query=agent"), ("click", "Video 1 about agent"),
    ]  # fmt: skip
    assert d.last_result == "Done, all 4 steps. Done: Video 1 about agent" and not mac.asked


def test_a_later_order_stays_on_the_page_in_front(diver):
    d, mac = desk(diver, [])
    d.hear("ouvre YouTube")
    d.hear("cherche des chats")
    d.brain.picks = {"ouvre la deuxième vidéo": "Video 2"}
    d.hear("ouvre la deuxième vidéo")
    assert mac.did[1:] == [
        ("open", "https://www.youtube.com/results?search_query=des+chats"),
        ("click", "Video 2 about des chats"),
    ]


def test_a_slow_page_is_waited_for(diver):
    d, mac = desk(diver, [], app="Safari")
    mac.page, look, looks = "https://www.youtube.com", mac.look, []

    def slow():
        looks.append(1)
        page = look()
        page.elements = [e for e in page.elements if not e.url or len(looks) > 6]
        return page

    mac.look = slow
    d.brain.picks = {"the first video": "Video 1"}
    d.brain.turns = [[""]]
    d.dive("open YouTube and open the first video")
    assert mac.did[1:] == [("click", "Video 1 that is popular")]
    mac.page, mac._youtube = "https://www.youtube.com", lambda page: page  # nothing ever comes
    assert "stuck" in d.dive("open YouTube and open the first video") and len(mac.did) == 3


def test_a_menu_command_does_what_no_list_knows(diver):
    d, mac = desk(diver, ScriptedBrain([[""]], {"xpand": "Window > Zoom", "Ferme": "File > Close Window"}), app="Notes")
    assert d.dive("Expand the window.") == "I pressed “Window > Zoom”. I see no change in the window."
    assert mac.window == "filled"
    assert "File > Close Window" in d.dive("Ouvre Safari, puis Ferme la fenêtre")
    assert mac.did == [("click", "Window > Zoom"), ("open", "Safari"), ("click", "File > Close Window")]
    assert d.brain.prompts == []  # the long question was never asked


def test_a_risky_command_still_asks_you(diver):
    d, mac = desk(diver, ScriptedBrain([[""]], {"clean": "Finder > Empty Trash…"}))
    mac.commands = lambda screen: [Element(200, "command", "Finder > Empty Trash…")]
    mac.yes = False
    assert d.dive("clean up").startswith("Stopped: you said no") and not mac.did
    assert "Empty Trash" in mac.asked[0]


def test_a_button_that_comes_later_is_waited_for(diver, monkeypatch):
    d, mac = desk(diver, ScriptedBrain([[""]], {"kip the ads": "Skip"}), app="Google Chrome")
    d.brain.means = {"skip the ads.": "yes"}  # it may come by itself, says the model
    mac.page = "https://www.youtube.com/watch?v=1 A film"
    assert d.dive("skip the ads") == "Done: Skip" and mac.did == [("click", "Skip")]
    monkeypatch.setattr("echodive.core.diver.APPEARS", 0.05)
    assert "no button for that" in d.dive("skip the ads")  # it is gone
    monkeypatch.setattr("echodive.core.diver.APPEARS", 60)
    mac.settle = lambda: d.add(["open Notes"])  # a new sentence ends the waiting
    assert "no button for that" in d.dive("skip the ads")


def test_what_people_say_to_each_other_is_not_written_down(diver, tmp_path):
    d, mac = desk(diver, [[""]])
    assert d.dive("x") and "x" in (journal := next(tmp_path.glob("journal*"))).read_text()
    before = journal.read_text()
    assert d._alone(lambda: d._one_by_one([Perhaps("My password is on the fridge")])) == NOT_AN_ORDER
    assert journal.read_text() == before and not mac.did


def test_double_click_right_click_and_drag_by_name(diver):
    d, mac = desk(diver, [[""]])
    assert "Invoice May" in d.dive("Double-click on Invoice May.pdf")
    d.dive("clic droit sur Invoice March.pdf")
    d.dive("drag Invoice May.pdf onto Invoice March.pdf")
    assert mac.did == [("double", "Invoice May.pdf"), ("right", "Invoice March.pdf"),
                       ("drag", "Invoice May.pdf", "Invoice March.pdf")]  # fmt: skip
    assert not mac.asked  # a file can be moved back
    assert d.act("drag 1 to 99").startswith("refused") and d.act("drag 1") == "Not a valid move."
