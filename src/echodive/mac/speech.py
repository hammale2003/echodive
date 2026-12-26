"""Echodive's own voice. It is one of macOS, so what it says never leaves this Mac.

It talks in the language of the text, with the best voice that this Mac has for it.
"""

import functools
import re
import threading
import time

import objc
from Foundation import NSLocale

NOW = 0  # AVSpeechBoundaryImmediate
NOVELTY = 1  # a voice trait: a frog, a bell, a robot
SURE = 0.8  # how likely a language must be. "Blender Foundation" could be in any
FADES = 1.5  # seconds. A microphone still hears the last word when the voice is done
PATIENCE = 4  # seconds. After a longer break nobody knows any more what the sentence was about
SENTENCE = re.compile(r"(?<=[.!?…؟])\s+|\n+")


@functools.cache
def _classes(framework, *names):
    objc.loadBundle(framework, {}, f"/System/Library/Frameworks/{framework}.framework", scan_classes=False)
    return [objc.lookUpClass(name) for name in names]


def language_name(text):
    """ "French" for a French sentence, or an empty string when it is too short to tell. macOS knows it by itself."""
    code = language(text)
    return str(NSLocale.localeWithLocaleIdentifier_("en").localizedStringForLanguageCode_(code)) if code else ""


def yours():
    """The first language of this Mac: "French"."""
    code = next(iter(NSLocale.preferredLanguages()), "en").split("-")[0]
    return str(NSLocale.localeWithLocaleIdentifier_("en").localizedStringForLanguageCode_(code) or "")


def language(*texts):
    """The language of the first text that is long enough to tell, such as "fr", or an empty string."""
    (recognizer,) = _classes("NaturalLanguage", "NLLanguageRecognizer")
    for text in texts:
        reader = recognizer.alloc().init()
        reader.processString_(text)
        for code, chance in (reader.languageHypothesesWithMaximum_(1) or {}).items():
            if chance >= SURE:
                return str(code)
    return ""


def voice(code):
    """The voice for a language: a better one that you downloaded, or the one that macOS takes."""
    (voices,) = _classes("AVFoundation", "AVSpeechSynthesisVoice")
    mine = [c for c in NSLocale.preferredLanguages() if c.split("-")[0] == code] if code else []
    usual = next((v for c in [*mine, code] if c and (v := voices.voiceWithLanguage_(c))), None)
    same = [v for v in voices.speechVoices() if usual and v.language() == usual.language() and v.quality() > 1]
    good = [v for v in same if not v.voiceTraits() & NOVELTY]
    return max(good, key=lambda v: v.quality(), default=usual)


def aloud(text):
    """The text as somebody would read it to you: no address letter by letter, and no signs of a layout."""
    text = re.sub(r"https?://(?:www\.)?([^\s/]+)\S*", r"\1", text)
    return re.sub(r"[*_`#“”\"|]+", "", text)


class Speaker:
    def __init__(self, volume=1.0):
        self.volume, self.lock = volume, threading.RLock()
        self.synthesizer = self.voice = None
        self.text = self.given = ""  # all that is being said, and how much of it the voice has already
        self.ended, self.waits = -99.0, 0.0  # waits: since when it lets you talk

    @property
    def busy(self):
        """Is it talking? Asked a few times a second, so this is also where the end is noticed."""
        with self.lock:
            if self.text and self.synthesizer.isSpeaking():
                self.ended = time.monotonic()
                return True
            return False

    @property
    def loud(self):
        """Does the microphone hear it now?"""
        return self.busy and not self.waits

    def pause(self):
        """You begin to talk, so it is quiet for a moment, like anybody."""
        with self.lock:
            if self.loud:
                self.waits = time.monotonic()
                self.synthesizer.pauseSpeakingAtBoundary_(NOW)

    def go_on(self):
        """That was not for it."""
        with self.lock:
            if self.waits and time.monotonic() - self.waits > PATIENCE:
                self.stop()
            elif self.waits:
                self.waits = 0.0
                self.synthesizer.continueSpeaking()

    def recent(self):
        """What it says now or said a moment ago: the microphone may hear it."""
        return self.text if self.busy or time.monotonic() - self.ended < FADES else ""

    def say(self, text, like=""):
        """Say this now, instead of anything else. `like`: your own words, for the language of a short answer."""
        self.stop()
        self.follow(text, like)

    def follow(self, text, like="", over=True):
        """An answer that may still be written: each sentence is said as soon as it is complete. When this is
        another text than before, it takes the place of the old one."""
        with self.lock:
            if not text.startswith(self.given) or not self.given:
                self.stop()
            rest = text[len(self.given) :]
            ends = [m.end() for m in SENTENCE.finditer(rest)]
            part = rest if over else rest[: ends[-1]] if ends else ""
            if not aloud(part).strip():
                return
            synthesizer, words = _classes("AVFoundation", "AVSpeechSynthesizer", "AVSpeechUtterance")
            self.synthesizer = self.synthesizer or synthesizer.alloc().init()
            if not self.given:
                self.voice = voice(language(aloud(text), like))
            self.given += part
            self.text, self.ended = aloud(self.given), time.monotonic()
            for sentence in filter(str.strip, SENTENCE.split(aloud(part))):
                one = words.speechUtteranceWithString_(sentence)
                one.setVolume_(self.volume)
                if self.voice:
                    one.setVoice_(self.voice)
                self.synthesizer.speakUtterance_(one)

    def stop(self):
        with self.lock:
            if self.synthesizer and self.given:  # it says "not speaking" for a moment after it was asked to
                self.synthesizer.stopSpeakingAtBoundary_(NOW)
            self.waits = 0.0
            self.given = ""  # the text stays: the microphone still has it
