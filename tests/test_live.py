"""The microphone that stays on, with a pretend microphone and pretend words. Skipped without the voice install."""

import itertools
import threading
import time
import types

import pytest

np = pytest.importorskip("numpy")

from echodive.core.spoken import unfinished  # noqa: E402
from echodive.ui import live as v  # noqa: E402


@pytest.fixture(autouse=True)
def never_the_real_microphone(monkeypatch):
    def refuse():
        raise AssertionError("a test wanted the real microphone")

    monkeypatch.setattr(v, "Microphone", refuse)


NOISE = np.random.default_rng(0)


def room(seconds, level=0.001):
    return NOISE.normal(0, level, int(v.RATE * seconds)).astype("float32")


def voice(seconds, level=0.001):
    t = np.arange(int(v.RATE * seconds)) / v.RATE
    syllables = np.sin(2 * np.pi * 3 * t) > -0.7
    return (0.3 * np.sin(2 * np.pi * 180 * t) * syllables).astype("float32") + room(seconds, level)[: len(t)]


def test_a_sentence_starts_and_ends_with_the_voice():
    ear = v.Ear()
    ear.feed(room(1))
    assert not ear.talking
    ear.feed(voice(1))
    assert ear.talking and ear.quiet < 0.2 and 0.9 < ear.length / v.RATE < 1.4  # with a little of what came before
    ear.feed(room(0.6))
    assert 0.5 < ear.quiet < 0.8 and len(ear.sound()) == ear.length
    ear.forget()
    ear.feed(room(1))
    assert not ear.talking


def test_a_fan_does_not_keep_a_sentence_open():
    ear = v.Ear()
    ear.feed(room(4, 0.03))
    ear.forget()
    ear.feed(room(3, 0.03))
    assert not ear.talking
    ear.feed(voice(1, 0.03))
    ear.feed(room(1, 0.03))
    assert ear.talking and ear.quiet > 0.7


def test_the_level_is_that_of_your_voice():
    ear = v.Ear()
    ear.feed(np.concatenate([room(2), 0.05 * voice(0.2)]))
    soft = ear.level
    ear.feed(voice(0.2))
    assert 0.3 < soft < 0.9 and ear.level == 1
    ear.feed(room(0.3))
    assert 0 < ear.level < 0.2  # a pause, and perhaps you go on
    ear.feed(np.concatenate([np.zeros(v.RATE * 3, "float32"), 0.05 * voice(0.2)]))
    assert ear.level < 0.9  # the silence of a microphone that cuts out noise is not a very quiet room


def test_the_closest_voice_is_yours_when_a_video_talks():
    ear, video = v.Ear(), 0.1 * voice(8)
    ear.loud = True
    ear.feed(video[: 4 * v.RATE])
    assert not ear.talking  # the video alone
    ear.feed(video[4 * v.RATE : 5 * v.RATE] + voice(1))
    assert ear.talking and ear.length / v.RATE < 1.5
    ear.feed(video[5 * v.RATE : 6 * v.RATE])
    assert ear.quiet > 0.7  # the video goes on, and your sentence is over


def test_it_notices_that_you_talk_over_its_own_voice():
    ear, own = v.Ear(), 0.1 * voice(8)
    ear.feed(room(1))
    ear.echodive_talks(True)
    ear.feed(own[: 4 * v.RATE])
    assert ear.talking and not ear.interrupted  # its words are read, and known
    ear.feed(own[4 * v.RATE : 5 * v.RATE] + voice(1))
    assert ear.interrupted
    ear.echodive_talks(False)  # it waits, so you need not be louder than it any more
    ear.feed(0.05 * voice(1))
    assert ear.quiet < 0.2 and not ear.interrupted
    ear.feed(room(1))
    assert ear.quiet > 0.7


class Mic:
    """Gives its sound faster than real time, in small parts."""

    def __init__(self, sound):
        self.sound, self.at, self.closed = np.concatenate(sound).astype("float32"), 0, False
        self.program = types.SimpleNamespace(pid=42)

    def take(self):
        part = self.sound[self.at : self.at + 1600]
        self.at += 1600
        return part.tobytes()

    def close(self):
        self.closed = True


class Talk:
    given, loud = 0, False

    def __init__(self, heard):
        self.heard = heard

    def partial(self, words, paused):
        self.heard.append(words)

    def final(self, words):
        self.heard.append(f"END {words}")
        return ""


def wait(until, seconds=5):
    end = time.monotonic() + seconds
    while not until() and time.monotonic() < end:
        time.sleep(0.005)
    return until()


def run(mic, words=("open", "open Safari"), until=lambda ended: ended):
    heard, ended, script = [], [], iter(words)
    last = [""]

    def reader():
        def read(audio):
            last[0] = next(script, last[0])
            return last[0]

        return read

    pretend = types.SimpleNamespace(reader=reader)
    live = v.Live(
        pretend, lambda: Talk(heard), heard.append, lambda *a: ended.append(a), microphone=lambda: mic
    ).start()
    wait(lambda: until(ended))
    return live, heard, ended


def test_words_come_while_you_talk_and_the_end_comes_by_itself():
    mic = Mic([room(0.5), voice(1.5), room(1)])
    live, heard, ended = run(mic)
    assert heard[0] == "open" and heard[-1] == "END open Safari" and ended == [("open Safari", "")]
    assert live.on and live.process == (42,)
    live.stop()
    live.program.join(2)
    assert mic.closed and not live.on and ended[-1] == ("", "")


def test_echodive_lets_you_talk():
    told, own = [], types.SimpleNamespace(loud=True)

    def pause():
        own.loud = False
        told.append("pause")

    own.pause, own.go_on = pause, lambda: told.append("go on")
    pretend = types.SimpleNamespace(reader=lambda: lambda sound: "open Safari")
    live = v.Live(
        pretend,
        lambda: Talk(told),
        lambda words: None,
        lambda *a: None,
        microphone=lambda: Mic([room(0.5), 0.1 * voice(3), voice(1.5), room(1)]),
        own=own,
    ).start()
    assert wait(lambda: "go on" in told)
    assert told.count("pause") == 1 and told[-2:] == ["END open Safari", "go on"]
    live.stop()


def test_a_sentence_that_stops_in_the_middle_gets_more_time():
    live, heard, ended = run(Mic([room(0.5), voice(1), room(1), voice(1), room(2)]), ["open Chrome and"] * 3)
    assert len(ended) == 1
    live.stop()
    live, heard, ended = run(
        Mic([room(0.5), voice(1), room(1), voice(1), room(1)]), ["open Chrome"] * 3, until=lambda e: len(e) == 2
    )
    assert len(ended) == 2
    live.stop()


def test_a_microphone_that_dies_says_so():
    def broken():
        raise RuntimeError("The microphone did not start: no device")

    mic = Mic([room(1)])
    mic.take = broken
    live, _, ended = run(mic)
    assert ended == [("", "Voice problem: The microphone did not start: no device")] and mic.closed and not live.on


def test_a_blocked_microphone_and_an_unplugged_one_go_off(monkeypatch):
    clock = itertools.count(0, 0.3)
    monkeypatch.setattr(v, "time", types.SimpleNamespace(monotonic=lambda: next(clock)))
    _, _, ended = run(Mic([np.zeros(10)]))
    assert "Privacy & Security > Microphone" in ended[0][1]
    _, _, ended = run(Mic([room(1)]))  # then nothing comes any more, not even silence
    assert ended[0][1] == v.UNPLUGGED


class Slow:
    """A voice whose readings wait until you `go`, and a list of everything that happens, in order."""

    def __init__(self, sound, on_level=None, talk=Talk):
        self.events, self.reads, self.going, self.sentences = [], [], threading.Event(), 0
        self.mic, self.talk = Mic(sound), talk
        self.live = v.Live(
            self, self.begin, self.heard, self.ended, microphone=lambda: self.mic, on_level=on_level
        ).start()

    def begin(self):
        self.sentences += 1
        self.events.append(f"BEGIN {self.sentences}")
        return self.talk(self.events)

    def reader(self):
        number = self.sentences

        def read(sound):
            self.reads.append(len(sound) / v.RATE)
            self.going.wait(5)
            return f"order {number}, reading {len(self.reads)}"

        return read

    def heard(self, words):
        self.events.append(f"SHOW {words}")

    def ended(self, words, answer):
        self.events.append(("ENDED", words, answer))

    def finish(self):
        self.live.stop()
        self.going.set()
        self.live.program.join(5)
        return self.events


def test_the_microphone_never_waits_for_a_slow_reader():
    slow = Slow([room(0.5), voice(4), room(1)])
    assert wait(lambda: slow.mic.at > 5.5 * v.RATE)  # everything was taken, and the first reading still goes on
    assert len(slow.reads) == 1 and slow.events == ["BEGIN 1"]
    slow.going.set()
    assert wait(lambda: ("ENDED", "order 1, reading 2", "") in slow.events)
    assert slow.reads[1] > 4  # the newest sound took the place of all that came in between
    slow.finish()


def test_the_jobs_are_done_in_order(monkeypatch):
    monkeypatch.setattr(v, "LONGEST", 2)  # so three sentences are over before the first reading is
    slow = Slow([room(0.5), voice(6), room(1)])
    assert wait(lambda: slow.mic.at > 7.5 * v.RATE)
    slow.going.set()
    assert wait(lambda: any("order 3" in e[1] for e in slow.events if e[0] == "ENDED"))
    events, at = slow.finish(), 0
    for number in (1, 2, 3):
        mine = [f"BEGIN {number}"]
        readings = [e for e in events if e[:12] == f"SHOW order {number}"]
        for words in (e.removeprefix("SHOW ") for e in readings):
            mine += [f"SHOW {words}", words]
        mine += [f"END {words}", ("ENDED", words, "")]
        assert readings and events[at : at + len(mine)] == mine
        at += len(mine)


def test_the_end_of_a_sentence_does_not_read_it_again():
    slow = Slow([room(0.5), voice(1), room(1)])
    slow.going.set()
    assert wait(lambda: slow.events and slow.events[-1][0] == "ENDED")
    assert slow.reads == sorted(set(slow.reads))  # each reading had more of your voice than the one before
    assert slow.reads[-1] < 1.4 + v.OVER / 2  # and the last was made in the first breath after it
    slow.finish()


def over(words, quiet, **talk):
    """Is a sentence over, `quiet` seconds after your voice, when these words were read?"""
    ear, sentence = v.Ear(), v.Sentence()
    ear.feed(np.concatenate([room(1), voice(1), room(quiet)]))
    sentence.known, sentence.talk = (words, ear.length), types.SimpleNamespace(**talk)
    return v.Live(None, None, None, None)._is_over(sentence, ear)


def test_a_sentence_is_over_sooner_only_when_the_talk_is_ready():
    asked = []

    def ready(words):
        asked.append(words)
        return words == "open Safari"

    assert over("open Safari", 0.4, ready=ready) and not over("open Saf", 0.4, ready=ready)
    assert not over("open Safari", 0.25, ready=ready) and asked == ["open Safari", "open Saf"]  # not asked too soon
    assert not over("open Safari", 0.4) and over("open Safari", 0.6)  # a talk that never knows
    assert not over("open Safari and", 1.2, ready=lambda words: True) and over("open Safari and", 2)


def test_words_that_do_not_cover_all_of_your_voice_end_nothing():
    ear, sentence = v.Ear(), v.Sentence()
    ear.feed(np.concatenate([room(1), voice(1)]))
    sentence.known, sentence.talk = ("open Safari", ear.length), types.SimpleNamespace(ready=lambda words: True)
    ear.feed(np.concatenate([voice(0.3), room(1)]))
    assert not v.Live(None, None, None, None)._is_over(sentence, ear)
    ear.feed(room(1))
    assert v.Live(None, None, None, None)._is_over(sentence, ear)  # nobody pauses that long inside a sentence


def test_two_sentences_stay_two_when_whisper_is_slow():
    slow = Slow([room(0.5), voice(1), room(2.5), voice(1), room(2.5)])
    assert wait(lambda: slow.mic.at > 7.5 * v.RATE) and len(slow.reads) == 1  # all was said during the first reading
    slow.going.set()
    assert wait(lambda: sum(e[0] == "ENDED" for e in slow.events) == 2)
    assert [e[1] for e in slow.finish() if e[0] == "ENDED"] == ["order 1, reading 1", "order 2, reading 2", ""]


def test_your_level_is_shown_while_you_talk():
    levels, threads = [], set()

    def show(level):
        levels.append((time.monotonic(), level))
        threads.add(threading.current_thread())

    slow = Slow([room(0.5), voice(3), room(1)], show)
    assert wait(lambda: slow.mic.at > 4.5 * v.RATE) and len(levels) > 5  # also while a reading goes on
    slow.going.set()
    assert wait(lambda: slow.events[-1][0] == "ENDED")
    times, shown = zip(*levels, strict=True)
    assert max(shown) > 0.8 and shown[-1] == 0 and shown.count(0) == 1 and threads == {slow.live.program}
    assert all(b - a > 0.9 * v.SHOW_EVERY for a, b in itertools.pairwise(times[:-1]))
    slow.finish()
    assert len(levels) == len(shown)


def test_the_level_is_0_before_the_answer_comes():
    """Else a cursor that already thinks would go back to listening."""
    slow = Slow([room(0.5), voice(1), room(1)], lambda level: level or slow.events.append("QUIET"))
    slow.going.set()
    assert wait(lambda: slow.events and slow.events[-1][0] == "ENDED")
    assert slow.finish()[-4:-1] == ["QUIET", "END order 1, reading 1", ("ENDED", "order 1, reading 1", "")]


def test_nothing_comes_after_stop():
    levels = []
    slow = Slow([room(0.5), voice(30)], levels.append)
    assert wait(lambda: slow.reads and levels)
    slow.live.stop()
    assert not slow.live.on and wait(lambda: slow.mic.closed)  # at once, while the reading goes on
    assert slow.events == ["BEGIN 1"]
    assert slow.finish() == ["BEGIN 1", ("ENDED", "", "")] and levels[-1] == 0


def test_stop_during_the_answer_of_the_talk():
    class Stops(Talk):
        def final(self, words):
            super().final(words)
            slow.live.stop()
            return "too late"

    slow = Slow([room(0.5), voice(1), room(1), voice(1), room(1)], talk=Stops)
    slow.going.set()
    slow.live.program.join(5)
    assert slow.events[-1] == ("ENDED", "", "") and sum(e[0] == "ENDED" for e in slow.events) == 1
    assert slow.sentences == 1


def test_a_problem_with_the_words_is_told_once():
    class Broken(Talk):
        def partial(self, words, paused):
            raise ValueError("no words today")

    slow = Slow([room(0.5), voice(1), room(9)], talk=Broken)
    slow.going.set()
    slow.live.program.join(5)
    assert slow.events[-1] == ("ENDED", "", "Voice problem: no words today") and slow.mic.closed
    assert sum(e[0] == "ENDED" for e in slow.events) == 1 and not slow.live.on


def broken(*_):
    raise ValueError("broken")


@pytest.mark.parametrize("what", ["the microphone", "its end", "the level", "the reader", "the talk", "ready"])
def test_whatever_breaks_is_told_and_nothing_goes_on(what):
    mic, ended = Mic([room(0.5), voice(1), room(9)]), []
    if what == "its end":
        mic.close = broken
    live = v.Live(
        types.SimpleNamespace(reader=broken if what == "the reader" else lambda: lambda sound: "open Safari"),
        broken
        if what == "the talk"
        else lambda: types.SimpleNamespace(
            partial=lambda words, paused: None,
            final=lambda words: "",
            ready=broken if what == "ready" else lambda words: True,
        ),
        lambda words: None,
        lambda *a: ended.append(a),
        microphone=broken if what == "the microphone" else lambda: mic,
        on_level=broken if what == "the level" else None,
    ).start()
    if what == "its end":
        assert wait(lambda: ended)
        live.stop()
    live.program.join(5)
    assert ended[-1] == ("", "Voice problem: broken") and sum(not words for words, _ in ended) == 1
    assert not live.on and not live.program.is_alive() and not live.worker.is_alive()


def test_what_you_said_before_the_microphone_failed_is_done():
    class Thinks(Talk):
        def final(self, words):
            slow.mic.take = None  # it breaks while the Talk thinks
            wait(lambda: slow.mic.closed)
            return super().final(words)

    slow = Slow([room(0.5), voice(1), room(1)], talk=Thinks)
    slow.going.set()
    slow.live.program.join(5)
    ends = [e for e in slow.events if e[0] == "ENDED"]
    assert len(ends) == 2 and ends[0][1].startswith("order 1") and ends[1][2].startswith("Voice problem")


@pytest.mark.parametrize("words", ["open Chrome and", "Search for", "Ouvre Notes, puis", "Write...", "Cherche des"])
def test_unfinished(words):
    assert unfinished(words)


def test_finished():
    assert not any(map(unfinished, ["Open Chrome.", "Ouvre YouTube", "Stop.", ""]))
