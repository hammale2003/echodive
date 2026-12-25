"""The microphone side of voice, and what is asked of Whisper. Skipped without the voice install."""

import dataclasses
import threading
import time
import types

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("mlx_whisper")

from echodive.ui import voice as v  # noqa: E402


@pytest.fixture
def voice(monkeypatch):
    made = []

    class Pretend:
        said = b""

        def __init__(self):
            made.append(self)

        def hear(self, audio):
            self.said += audio.astype("float32").tobytes()

        def sound(self):
            return self.said

        stop = sound

    def hear(self, audio, language):
        self.asked.append(language)
        return language or "fr", f"{len(audio)} {language or 'fr'}"

    monkeypatch.setattr(v, "Microphone", Pretend)
    monkeypatch.setattr(v.Voice, "_hear", hear)
    monkeypatch.setattr(v.Voice, "_language", lambda self, audio: "en")
    monkeypatch.setattr(v.Voice, "_read_slowly", lambda self, audio, language: f"slowly {language}")
    a = v.Voice("model", ["en", "fr"])
    a.made, a.asked, a.path = made, [], "a folder"
    return a


def reading(text, compression=1.0, sure=-0.2, pieces=5):
    return types.SimpleNamespace(text=text, compression_ratio=compression, avg_logprob=sure, tokens=[1] * pieces)


def talk(seconds, loud=0.3):
    t = np.arange(int(v.RATE * seconds)) / v.RATE
    rhythm = np.sin(2 * np.pi * 2 * t) > 0  # syllables, with gaps between them
    return (loud * np.sin(2 * np.pi * 180 * t) * rhythm).astype("float32")


def test_a_fan_is_not_a_voice():
    noise = np.random.default_rng(0)
    assert v.spoken(talk(1) + noise.normal(0, 0.003, v.RATE))
    assert not any(v.spoken(noise.normal(0, level, v.RATE * 2)) for level in (0.0001, 0.02, 0.1))
    assert not v.spoken(np.zeros(v.RATE)) and not v.spoken(talk(0.2)) and not v.spoken(np.zeros(0))


def test_hold_to_talk(voice):
    assert voice.finish() == ""
    voice.start(lambda words: True)
    voice.start(lambda words: True)
    assert len(voice.made) == 1
    voice.made[0].hear(talk(1))
    assert voice.finish() == f"{v.RATE} fr"


def test_you_may_talk_again_while_the_last_words_are_on_their_way(voice):
    """Else the new sentence is read in the language of the old one."""
    voice.start(lambda words: True)
    voice.made[0].hear(talk(4))
    voice.made[0].stop = lambda: voice.start(lambda words: True) or voice.made[0].said
    assert voice.finish() == "64000 fr" and len(voice.made) == 2
    voice.made[1].hear(talk(1))
    voice.asked.clear()
    assert voice.finish() == "16000 fr" and voice.asked == [None]


def test_two_sentences_are_never_read_at_the_same_time(voice, monkeypatch):
    """You may hold the keys while the hands-free microphone is on, and Whisper changes its size for a moment."""
    inside, most = [], []

    def hear(self, audio, language):
        inside.append(1)
        most.append(len(inside))
        time.sleep(0.01)
        inside.pop()
        return "fr", "Ouvre Mail."

    monkeypatch.setattr(v.Voice, "_hear", hear)
    threads = [threading.Thread(target=voice.reader(), args=(talk(1),)) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert most == [1] * 6


def test_a_blocked_microphone_is_explained(voice):
    voice.start(lambda words: False)
    voice.made[0].hear(np.zeros(v.RATE * 2))
    with pytest.raises(RuntimeError, match="Privacy & Security > Microphone"):
        voice.finish()


def test_the_language_stays_once_it_is_clear(voice):
    read = voice.reader()
    assert [read(talk(seconds)) for seconds in (1, 2, 4, 5)] == ["16000 fr", "32000 fr", "64000 fr", "80000 fr"]
    assert voice.asked == [None, None, None, "fr"]  # two seconds are not enough to be certain
    voice.languages, voice.asked = ["en"], []
    assert voice.reader()(talk(1)) == "16000 en" and voice.asked == ["en"]  # nothing to find out


def test_more_sound_than_whisper_takes_in_at_once_is_read_in_parts(voice):
    assert voice.reader()(talk(31)) == "slowly en" and voice.asked == []


def test_another_mlx_whisper_is_slower_and_still_works(voice, monkeypatch, capsys):
    def changed(self, audio, language):
        self.asked.append(language)
        raise AttributeError("_positional_embedding")

    monkeypatch.setattr(v.Voice, "_hear", changed)
    read = voice.reader()
    assert read(talk(1)) == read(talk(1)) == "slowly en"
    assert len(voice.asked) == 1 and capsys.readouterr().out.count("mlx_whisper has changed") == 1


def test_the_slow_reading_gets_no_example_and_words_in_circles_are_noise(monkeypatch):
    voice, asked = v.Voice("model", ["en"]), []
    monkeypatch.setattr(v.Voice, "_where", lambda self: "a folder")
    for text, compression, words in ((" Open Mail.", 1, "Open Mail."), ("Mail, " * 9, 3, "")):
        said = {"text": text, "segments": [{"compression_ratio": compression}]}
        monkeypatch.setattr(v.mlx_whisper, "transcribe", lambda audio, said=said, **how: asked.append(how) or said)
        assert voice._read_slowly(talk(1), "en") == words
    assert not any("initial_prompt" in how for how in asked)


def test_the_names_on_the_screen_come_before_the_style():
    """Whisper drops the beginning of what is too long, so the best names stand at the end."""
    voice = v.Voice("model", ["en"])
    assert voice.names() == [] and voice._example("en") == v.STYLE["en"] and voice._example("es") == ""
    voice.names = lambda: ["Chloé", "Karim, 3 unread", "❤️", "Karim", "أبتي", "Famille ❤️"]
    assert voice._example("en") == "Famille, Abty, Karim, Chloé. " + v.STYLE["en"]  # as Whisper writes in English
    assert voice._example("ar") == "Famille, أبتي, Karim, Chloé."
    voice.names = lambda: [f"Name{n}" for n in range(100)]
    assert voice._example("fr").startswith("Name39, ") and "Name0. " in voice._example("fr")


def test_without_the_names_whisper_still_works(voice, capsys):
    def broken():
        raise RuntimeError("the window is gone")

    voice.names = broken
    assert voice._example("fr") == v.STYLE["fr"] and "the window is gone" in capsys.readouterr().out


@pytest.mark.parametrize("name, said", [
    ("re\u0301sume\u0301 du mois.pdf", "résumé du mois.pdf"),  # as the Finder gives it
    ("\u200eAbti\u200f", "Abti"), ("New chat (⌘N)", "New chat N"), ("sam@example.com", "sam@example.com"),
    ("Thank you all so very much", "Thank you all so"), ("…", ""), ("", ""),
    ("ياسر", "Yasr"), ("عبد الله", "Bd Allh"), ("Юлия", "Ulia"), ("Équipe 山田", "Equipe Shan Tian"),
])  # fmt: skip
def test_a_name_as_somebody_would_say_it(name, said):
    assert v._short(name) == said


def test_letters_stay_as_they_are_in_their_own_language():
    assert v._short("محمّد", latin=False) == "محمّد"  # with its vowel signs


@pytest.fixture(scope="module")
def whisper():
    """A real Whisper that is very small and knows nothing."""
    from mlx_whisper.whisper import ModelDimensions, Whisper

    sound, words = (80, 1500, 8, 1, 1), (51865, 448, 8, 1, 1)
    model = Whisper(ModelDimensions(*sound, *words))
    model.set_dtype(v.mx.float16)
    return model


def pieces(text):
    return v.get_tokenizer(True, num_languages=100, language="en", task="transcribe").encode(" " + text)


@pytest.mark.parametrize("text, impossible, good", [
    ("Open Mail.", None, True),
    ("Open Mail.", "Mail", False),  # copied from the example
    ("Open Abdelilah.", "Abdelilah", False),  # one piece of a word is enough
    ("Echodive, open Mail.", "Echodive", True),  # nobody else is called like that, and it presses nothing
    ("Echodive, open Mail.", "Mail", False),
    ("Write to Echodive.", "Echodive", False),
    ("Echodive", "Echodive", True),
    ("", None, True),
])  # fmt: skip
def test_a_word_must_be_possible_without_the_example(text, impossible, good):
    tokens, asked = pieces(text) if text else [], []

    def decoder(given, features):
        """After each piece it is sure of the next one of this text, but not when that one is impossible."""
        asked.append(given.tolist()[0])
        guesses = np.zeros((1, given.shape[1], 51866), "float32")
        for n, piece in enumerate(tokens):
            guesses[0, given.shape[1] - 1 - len(tokens) + n, piece] = 9
            if impossible and piece == pieces(impossible)[-1]:
                guesses[0, given.shape[1] - 1 - len(tokens) + n, [piece, 0]] = 0, 9
        return v.mx.array(guesses).astype(v.mx.float16), None, None

    model = types.SimpleNamespace(num_languages=100, decoder=decoder)
    heard = types.SimpleNamespace(tokens=tokens, language="en")
    assert v._in_the_sound(model, v.mx.zeros((750, 8)), heard) is good
    assert not text or len(asked) == 1 and asked[0][4:] == tokens  # one step, and nothing of the example in it


CIRCLES = reading("Mail, Mail, Mail, Mail", compression=3.0)
CUT = reading("Stop! Stop! Stop! St", pieces=20)  # all that is allowed for one second


@pytest.mark.parametrize("first, in_the_sound, second, times, words", [
    (reading("Open Mail."), True, None, 1, "Open Mail."),
    (reading("Open Mail."), False, reading("Open Ilyas."), 2, "Open Ilyas."),  # copied from the example
    (reading("Open Mail."), False, reading("Open Ilyas.", sure=-0.9), 2, "Open Ilyas."),
    (CIRCLES, True, reading("Open Ilyas."), 2, "Open Ilyas."),
    (CUT, True, reading("Stop!"), 2, "Stop!"),
    (CIRCLES, True, reading("you", sure=-0.8), 2, ""),  # a noise
    (CIRCLES, True, CIRCLES, 2, ""),
    (reading("Open Mail."), False, reading("Many call.", sure=-1.2), 2, ""),
    (reading("you", sure=-1.2), True, None, 1, ""),  # only a guess: nobody could understand it
])  # fmt: skip
def test_the_example_is_left_out_when_it_does_harm(whisper, monkeypatch, first, in_the_sound, second, times, words):
    """The sound is still encoded once, and a good reading costs nothing more."""
    prompts, encoded, embed = [], [], whisper.embed_audio
    monkeypatch.setattr(whisper, "embed_audio", lambda mel: encoded.append(1) or embed(mel))
    monkeypatch.setattr(type(whisper), "decode", lambda self, features, prompt=None, **how: (
        prompts.append(prompt) or (first if prompt else second)))  # fmt: skip
    monkeypatch.setattr(v, "_in_the_sound", lambda model, features, heard: in_the_sound)
    monkeypatch.setattr(v.Voice, "_loaded", lambda self: whisper)
    voice = v.Voice("model", ["en"])
    voice.names = lambda: ["Ilyas"]
    assert voice._hear(talk(1), "en") == ("en", words)
    assert prompts == ["Ilyas. " + v.STYLE["en"], None][:times] and len(encoded) == 1


@pytest.mark.parametrize("seconds, size", [(1, 750), (v.SHORT + 1, 1500)])
def test_the_sound_is_encoded_once(whisper, monkeypatch, seconds, size):
    """The language and the words come from the same encoding, and a short sound gets a small one."""
    encoded, embed = [], whisper.embed_audio
    monkeypatch.setattr(whisper, "embed_audio", lambda mel: encoded.append(embed(mel)) or encoded[-1])
    monkeypatch.setattr(type(whisper.encoder), "__call__", counted := Counted(type(whisper.encoder).__call__))
    monkeypatch.setattr(v.Voice, "_loaded", lambda self: whisper)
    language, said = v.Voice("model", ["en", "fr"])._hear(talk(seconds), None)
    assert language in ("en", "fr") and isinstance(said, str)
    assert counted.times == 1 and encoded[0].shape == (1, size, 8)
    assert whisper.dims.n_audio_ctx == len(whisper.encoder._positional_embedding) == 1500  # as before


def test_the_picture_of_the_sound_is_that_of_mlx_whisper(whisper, monkeypatch):
    made, stft = set(), v.sound.stft
    monkeypatch.setattr(v.sound, "stft", lambda x, *a, **how: made.add(x.shape) or stft(x, *a, **how))
    for seconds in (1, 3.3, 11):
        mine = v._picture(whisper, talk(seconds), 1500)
        theirs = v.sound.log_mel_spectrogram(talk(seconds), n_mels=80, padding=v.sound.N_SAMPLES)[:1500]
        assert mine.shape == (1500, 80) and np.allclose(mine, theirs, atol=1e-3)
    assert (15 * v.RATE,) in made and len(made) == 4  # one size for all of mine, and three of theirs
    assert v._picture(whisper, talk(31), 3000).shape == (3000, 80)


def test_whisper_gets_its_size_back_whatever_happens(whisper):
    places = whisper.encoder._positional_embedding
    with pytest.raises(ValueError), v._smaller(whisper, 750):
        assert whisper.dims.n_audio_ctx == len(whisper.encoder._positional_embedding) == 750
        raise ValueError
    assert whisper.dims.n_audio_ctx == 1500 and whisper.encoder._positional_embedding is places
    fixed = dataclasses.make_dataclass("Fixed", ["n_audio_ctx"], frozen=True)(1500)  # as another version may have it
    other = types.SimpleNamespace(encoder=whisper.encoder, dims=fixed)
    with pytest.raises(dataclasses.FrozenInstanceError), v._smaller(other, 750):
        pass
    assert whisper.encoder._positional_embedding is places  # else transcribe() would fail for ever


class Counted:
    def __init__(self, function):
        self.function, self.times = function, 0

    def __get__(self, owner, kind=None):
        def call(*args):
            self.times += 1
            return self.function(owner, *args)

        return call
