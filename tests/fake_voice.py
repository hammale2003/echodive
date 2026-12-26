"""A pretend voice of macOS. No test ever makes a sound."""

import types


class Synthesizer:
    """Remembers its sentences, and talks until you say that it is done."""

    last = None

    @classmethod
    def alloc(cls):
        return cls()

    def init(self):
        self.said, self.talks = [], False
        Synthesizer.last = self
        return self

    def speakUtterance_(self, one):
        self.said.append((one.text, one.voice.code if one.voice else None))
        self.talks = True

    def isSpeaking(self):
        return self.talks

    def stopSpeakingAtBoundary_(self, boundary):
        self.talks = False
        self.said.append(("STOP", None))

    def pauseSpeakingAtBoundary_(self, boundary):
        self.said.append(("PAUSE", None))

    def continueSpeaking(self):
        self.said.append(("GO ON", None))


class Utterance:
    @classmethod
    def speechUtteranceWithString_(cls, text):
        one = cls()
        one.text, one.voice = text, None
        return one

    def setVoice_(self, voice):
        self.voice = voice

    def setVolume_(self, volume):
        pass


def _voice(name, code, quality=1, traits=0):
    return types.SimpleNamespace(
        code=code, name=lambda: name, language=lambda: code, quality=lambda: quality, voiceTraits=lambda: traits
    )


class Voices:
    known = [_voice("Thomas", "fr-FR"), _voice("Samantha", "en-US"), _voice("Zarvox", "en-US", 3, 1)]

    @classmethod
    def voiceWithLanguage_(cls, code):
        return next((v for v in cls.known if v.language().startswith(code)), None)

    @classmethod
    def speechVoices(cls):
        return cls.known


class Recognizer:
    """Knows French by its small words, and is not sure about names."""

    @classmethod
    def alloc(cls):
        return cls()

    def init(self):
        return self

    def processString_(self, text):
        self.words = set(text.lower().replace(".", " ").replace("?", " ").split())

    def languageHypothesesWithMaximum_(self, most):
        for code, small in (("fr", {"le", "la", "est", "qui", "une", "de"}), ("en", {"the", "is", "who", "a", "it"})):
            if self.words & small:
                return {code: 0.95}
        return {"en": 0.4}


def language_name(text):
    reader = Recognizer()
    reader.processString_(text)
    ((code, chance),) = reader.languageHypothesesWithMaximum_(1).items()
    return {"fr": "French", "en": "English"}[code] if chance > 0.8 else ""


CLASSES = {
    "AVSpeechSynthesizer": Synthesizer,
    "AVSpeechUtterance": Utterance,
    "AVSpeechSynthesisVoice": Voices,
    "NLLanguageRecognizer": Recognizer,
}


def classes(framework, *names):
    return [CLASSES[name] for name in names]
