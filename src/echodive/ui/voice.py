"""Hold to talk. Speech becomes text on this Mac with Whisper."""

import contextlib
import importlib
import re
import threading
import time
import unicodedata

import mlx.core as mx
import mlx_whisper
import numpy as np
from Foundation import NSString
from huggingface_hub import snapshot_download
from mlx_whisper import audio as sound
from mlx_whisper.tokenizer import get_tokenizer

from .microphone import RATE, Microphone

SURE = 0.8  # how certain Whisper must be of a language that is not one of yours
ENOUGH = 1.3  # seconds of sound. From less, Whisper invents words, often those of STYLE below
CLEAR = 3  # seconds of sound after which the language is known for the rest of the sentence. 1.5 is too soon
SHORT = 12  # seconds. For less than this, Whisper needs only half of the 30 seconds that it can take in
CIRCLES = 2.4  # "open Mail, open Mail, open Mail" is easy to compress: a noise made it go round in circles
GUESS = -1.0  # average log probability of the words. Below this, Whisper guesses
CLEAR_ENOUGH = -0.7  # the same for a second reading after such a circle. Below this, it was only a noise
COPIED = -8.0  # log probability of a piece of a word without the example. Below this, the sound does not hold it
NAMES = 40  # as many names from the screen as Whisper gets. More of them push each other out
# Whisper goes on in the style of what came before. After one such order it hears "Mail", not "My",
# and "Echodive", not "ExhaDive", keeps the commas between the steps, and hears "write", not "right", "pause it",
# not "for this", and "quit WhatsApp", not "with WhatsApp".
# It also copies: "open Ilyas", said with an accent, became "Open Mail". So `_in_the_sound()` has the last word.
STYLE = {
    "en": "Echodive, open Notes, create a new note, write hello, pause it, quit Mail, "
    "then open Safari, Calendar, Slack and Teams.",
    "fr": "Echodive, ouvre Mail, puis Notes, mets en pause, quitte Safari, ouvre Calendrier, Slack et Teams.",
}
MUTED = (
    "The microphone gives no sound at all. Allow your terminal in System Settings > Privacy & Security > "
    "Microphone, quit the terminal with Cmd+Q, and start Echodive again."
)


class Voice:
    def __init__(self, model, languages):
        self.model, self.languages = model, languages
        self.microphone = self.path = self.read = None
        self.names = lambda: []  # what the owner may name now: people, files, buttons, apps. The first ones matter most
        self.quick = True  # until mlx_whisper turns out to be different inside
        self.one_at_a_time = threading.Lock()

    def warm_up(self):
        """Load the model now, so your first words do not wait for it."""
        with self.one_at_a_time:
            self._read(np.zeros(RATE, "float32"))

    def start(self, on_partial):
        """Record. on_partial gets the words so far, again and again until you let go."""
        if self.microphone is not None:
            return
        self.microphone, self.read = Microphone(), self.reader()
        threading.Thread(target=self._listen_along, args=(self.microphone, self.read, on_partial), daemon=True).start()

    def finish(self):
        """Everything you said, or an empty string for silence."""
        if self.microphone is None:
            return ""
        microphone, read, self.microphone = self.microphone, self.read, None  # you may start again at once
        audio = np.frombuffer(microphone.stop(), "float32")
        if len(audio) > RATE and not audio.any():  # a real microphone is never perfectly silent
            raise RuntimeError(MUTED)
        return read(audio)

    def _listen_along(self, microphone, read, on_partial):
        while self.microphone is microphone:
            time.sleep(0.3)
            if self.microphone is not microphone:
                return
            try:
                audio = np.frombuffer(microphone.sound(), "float32")
                words = read(audio) if len(audio) > ENOUGH * RATE else ""
                if words and self.microphone is microphone:  # else you let go, and finish() has it all
                    on_partial(words)
            except Exception as e:
                print("voice:", e)
                return

    def reader(self):
        """For one sentence that is read again and again while it grows. Its language stays the same as
        soon as there is enough speech to be certain of it."""
        known = self.languages[:] if len(self.languages) == 1 else []

        def words(audio):
            if not spoken(audio):
                return ""
            with self.one_at_a_time:
                language, said = self._read(audio, *known)
                if len(audio) > CLEAR * RATE:
                    known[:] = [language]
                return said

        return words

    def _read(self, audio, language=None):
        """(the language, the words). No words when it was a noise, or when nobody could understand them."""
        self._where()  # not in the `try`: no internet does not mean that mlx_whisper has changed
        if self.quick and len(audio) <= sound.N_SAMPLES:
            try:
                return self._hear(audio, language)
            except Exception as e:
                print(f"voice: slower from now on, because mlx_whisper has changed: {e!r}", flush=True)
                self.quick = False
        language = language or self._language(audio)
        return language, self._read_slowly(audio, language)

    def _hear(self, audio, language):
        """The language and the words from one encoding of the sound, because that is most of the work. When the
        example did harm, the same encoding is read once more without it. What Whisper only guesses is thrown away:
        of 492 such sentences that were read again, slowly and with care, not one became right."""
        model, most = self._loaded(), _most(audio)
        frames = sound.N_FRAMES // 2 if len(audio) < SHORT * RATE else sound.N_FRAMES
        with _smaller(model, frames // 2):
            features = model.embed_audio(_picture(model, audio, frames)[None])[0]
            language = language or self._likely(model.detect_language(features)[1])
            how = {"language": language, "sample_len": most, "without_timestamps": True}
            heard = model.decode(features, prompt=self._example(language), **how)
            if heard.avg_logprob < GUESS:
                return language, ""
            circles = not _looks_good(heard, most)
            if circles or not _in_the_sound(model, features, heard):
                heard = model.decode(features, **how)
                if not _looks_good(heard, most) or circles and heard.avg_logprob < CLEAR_ENOUGH:
                    return language, ""
            return language, heard.text.strip()

    def _example(self, language):
        """What Whisper reads before it listens: the names that are on the screen, which it cannot know how to
        write, and then the style. When this is too long, Whisper drops the beginning, so the best names come last."""
        try:
            names = [_short(name, latin=language in STYLE) for name in self.names()[:NAMES]]
        except Exception as e:  # they only help
            print("voice: no names:", e)
            names = []
        names = [name for name in dict.fromkeys(names) if name]
        return " ".join([", ".join(reversed(names)) + "."] * bool(names) + [STYLE.get(language, "")]).strip()

    def _read_slowly(self, audio, language):
        """Without an example: it did not help, and here nothing would notice a word that was copied from it."""
        heard = mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self._where(),
            language=language,
            temperature=(0.0, 0.4),
            sample_len=_most(audio),
        )
        if any(part["compression_ratio"] > CIRCLES for part in heard["segments"]):
            return ""
        return heard["text"].strip()

    def _loaded(self):
        return importlib.import_module("mlx_whisper.transcribe").ModelHolder.get_model(self._where(), mx.float16)

    def _where(self):
        """The model on this disk, without asking the internet each time. Downloaded once if missing."""
        if self.path is None:
            try:
                self.path = snapshot_download(self.model, local_files_only=True)
            except Exception:
                print(f"Downloading the speech model once: {self.model}", flush=True)
                self.path = snapshot_download(self.model)
        return self.path

    def _language(self, audio):
        model = self._loaded()
        return self._likely(model.detect_language(_picture(model, audio, sound.N_FRAMES))[1])

    def _likely(self, chances):
        """Whisper guesses badly on two or three words, so prefer the languages this Mac is set to."""
        best = max(chances, key=chances.get)
        if best in self.languages or chances[best] >= SURE:
            return best
        return max(self.languages, key=lambda code: chances.get(code, 0))


def _picture(model, audio, frames):
    """The sound as Whisper wants it, with silence at the end. The silence comes first, because the graphics
    chip keeps memory for every new size it is given, and a sentence grows several times a second."""
    whole = sound.pad_or_trim(mx.array(audio), frames * sound.HOP_LENGTH)
    return sound.log_mel_spectrogram(whole, n_mels=model.dims.n_mels).astype(mx.float16)


@contextlib.contextmanager
def _smaller(model, size):
    """Whisper wants 30 seconds of sound, and refuses less. After a short order that is mostly silence, and
    half of it gives the same words in half the time, so for a moment it is made for that size."""
    encoder, dims = model.encoder, model.dims
    places, whole = encoder._positional_embedding, dims.n_audio_ctx
    try:
        encoder._positional_embedding, dims.n_audio_ctx = places[:size], size
        yield
    finally:
        encoder._positional_embedding, dims.n_audio_ctx = places, whole


def _most(audio):
    """Nobody says more words than this in that time (counted in Whisper's pieces of words)."""
    return min(224, int(12 + 8 * len(audio) / RATE))


def _looks_good(heard, most):
    """A short "Stop! Stop! Stop! St" is not easy to compress, but it goes on until it has no words left."""
    return heard.compression_ratio <= CIRCLES and len(heard.tokens) < most and heard.avg_logprob >= GUESS


def _in_the_sound(model, features, heard):
    """Could Whisper write this without the example? All words are judged in one step, which takes 3 ms. A word may be
    unlikely then ("write", when "right" is as good), but one that is nearly impossible was copied. Only its own name
    at the start needs no proof: nothing is done because of it."""
    if not (said := heard.tokens):
        return True
    known = get_tokenizer(True, num_languages=model.num_languages, language=heard.language, task="transcribe")
    start, name = list(known.sot_sequence_including_notimestamps), known.encode(" Echodive")
    guesses = model.decoder(mx.array([start + said]), features[None])[0][0, len(start) - 1 : -1].astype(mx.float32)
    chances = guesses - mx.logsumexp(guesses, axis=-1, keepdims=True)
    pieces = chances[mx.arange(len(said)), mx.array(said)].tolist()
    return min(pieces[len(name) :] if said[: len(name)] == name else pieces, default=0) >= COPIED


def _short(name, latin=True):
    """A name as somebody would say it: no pictures, nothing after a comma ("Karim, 3 unread"), at most four words.
    In an English or French sentence Whisper writes Latin letters, so a name in Arabic helps it only as "Abty"."""
    name = re.split(r"[,\n]", unicodedata.normalize("NFC", name))[0]  # the Finder gives loose accents
    if latin and not all(unicodedata.name(c, "").startswith("LATIN") for c in name if c.isalpha()):
        to = "Any-Latin; Latin-ASCII; [^[:ASCII:]] Remove"
        name = str(NSString.stringWithString_(name).stringByApplyingTransform_reverse_(to, False)).title()
    clear = "".join(c if unicodedata.category(c)[0] in "LMN" or c in ".@'’&+-_" else " " for c in name)
    return " ".join([word for word in clear.split() if any(c.isalnum() for c in word)][:4])


def spoken(audio):
    """Is somebody talking? Whisper turns the sound of a fan into "Thank you", so it never gets one.
    A voice rises well above the quietest moments of the recording, and a steady noise does not."""
    step = RATE * 30 // 1000
    if len(audio) < RATE * 0.4:
        return False
    windows = audio[: len(audio) // step * step].reshape(-1, step)
    loud = 20 * np.log10(np.sqrt((windows**2).mean(axis=1)) + 1e-6)
    return int((loud > max(-45.0, np.percentile(loud, 10) + 10)).sum()) >= 4
