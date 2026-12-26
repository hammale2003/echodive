"""Any server that speaks the OpenAI chat format, local or remote."""

import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import urlparse

from .. import system
from .base import BrainError, key_for
from .engine import ENGINE, EYES

PORTS = {8080: "llama.cpp", 1234: "LM Studio", 11434: "Ollama", 8000: "vLLM or Unsloth", 8888: "Unsloth"}
LOOPBACK = ("127.0.0.1", "localhost", "::1")
# Local servers are reached directly, never through a system proxy.
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@dataclass
class Server:
    name: str
    url: str
    models: list = field(default_factory=list)
    locked: bool = False  # it wants a key


def _call(url, body=None, key="", timeout=120):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, headers)
    local = urlparse(url).hostname in LOOPBACK
    return (_direct.open if local else urllib.request.urlopen)(request, timeout=timeout)


def models(url, key="", timeout=3):
    with _call(url.rstrip("/") + "/models", key=key, timeout=timeout) as r:
        rows = [m for m in json.load(r).get("data", []) if "id" in m]
    # Some servers also list models that are only on disk. Prefer the loaded ones.
    loaded = [m for m in rows if m.get("loaded")]
    return [m["id"] for m in loaded or rows]


def pick(names):
    """The model to use: a Qwen if there is one, never an embedding model."""
    usable = [n for n in names if not any(w in n.lower() for w in ("embed", "bge", "rerank"))]
    return next((n for n in usable if "qwen" in n.lower()), usable[0] if usable else None)


def scan(key="", ports=None):
    """Local model servers that answer right now."""
    found = []
    for port, name in (ports or PORTS).items():
        url = f"http://127.0.0.1:{port}/v1"
        for attempt in ("", key) if key else ("",):  # show the key only to servers that ask
            try:
                found.append(Server(name, url, models(url, attempt, 0.8)))
                break
            except urllib.error.HTTPError as e:
                if e.code not in (401, 403):
                    break
                if attempt == key:
                    found.append(Server(name, url, locked=True))
            except (OSError, ValueError, TypeError, AttributeError):
                break
    return found


# Answer now instead of a long reasoning phase, and no server-side tools.
ANSWER_NOW = {"chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none", "enable_tools": False}
TROUBLE = {
    401: "it refused the key. Save a new one: echodive key {name}",
    402: "there is no credit left on your account",
    403: "it refused the key. Save a new one: echodive key {name}",
    404: "it does not know the model {model}. Choose another: echodive use {name} MODEL",
    429: "you reached its limit for now. Wait a little, or choose another brain",
}


REFUSES = (400, 404, 413, 415, 422, 500, 501)  # what servers say to a picture when the model only reads text
BLIND = set()  # (address, model) of those that did. From then on they get only the map


@dataclass
class Answer:
    text: str = ""
    words: list = field(default_factory=list)  # each piece of the answer, with how likely it and others were


class Closing(BrainError):
    """The server is shutting down, or still starting."""


class OpenAIBrain:
    quick = True  # it can begin while you still talk, and be stopped

    def __init__(self, name, cfg, engine=None):
        self.name, self.key, self.engine = name, key_for(name, cfg), engine or ENGINE
        self.url, self.model = cfg.get("url", "auto"), cfg.get("model", "auto")
        self.file, self.extra = cfg.get("file", "auto"), cfg.get("extra", {})
        self.extras, self.wanted = None, (self.url, self.key, self.model)
        self.grammar, self.slots = False, 0
        self.looks, self.grid = cfg.get("sees", "auto"), cfg.get("grid", 0)
        self.vision = False  # the program that runs this model says that it can look at pictures
        self.beside, self.other = cfg.get("eyes", "auto"), None  # the file of another one that can, and that one

    @property
    def sees(self):
        """Can it look at pictures? Nobody lists that in the same way, so it gets one and may refuse it."""
        return self.looks is True or self.looks == "auto" and (self.url, self.model) not in BLIND

    def resolve(self):
        """Find the server and the model when they are set to auto."""
        if self.url == "auto":
            self._find()
        if self.model == "auto":
            self.model = pick(models(self.url, self.key))
            if not self.model:
                raise BrainError(f"{self.url} is running but has no model loaded.")
        if self.extras is None:
            self.extras = {**(ANSWER_NOW if self._local() else {}), **self.extra}
            about = self._about() if self._local() else {}
            self.slots = int(about.get("total_slots") or 1) if about else 0
            self.grammar = self.slots > 0
            self.vision = self.looks is not False and bool((about.get("modalities") or {}).get("vision"))

    def eyes(self):
        """The model on this Mac that looks at pictures: this one, or another one beside it. Raises a BrainError when
        there is none."""
        self.resolve()
        if self.vision and self.grammar:
            return self
        if not (self.beside and self._local()):
            raise BrainError(f"No model on this {system.HERE.computer} looks at pictures.")
        if self.other is None:
            self.other = OpenAIBrain("eyes", {"file": self.beside}, EYES)
        self.other.resolve()
        return self.other

    def _find(self):
        """A server that is already running, else Echodive starts your model itself."""
        if self.engine.looks:
            self.url, self.key, self.model = self.engine.start(self.file)
            return
        servers = [] if self.engine.running() or self.file != "auto" else scan(self.key)
        if ready := [s for s in servers if pick(s.models)]:
            ready.sort(key=lambda s: "qwen" not in pick(s.models).lower())
            self.url = ready[0].url
            return
        try:
            self.url, self.key, self.model = self.engine.start(self.file)
        except BrainError as e:
            if any(s.locked for s in servers):
                raise BrainError(f"Your model server wants a key. Run: echodive key {self.name}") from e
            raise BrainError(f"{e} Or load a model in LM Studio, Ollama or Unsloth.") from e

    def _local(self):
        return urlparse(self.url).hostname in LOOPBACK

    def _about(self):
        """What a llama.cpp server says about itself: how many questions it keeps ready, and whether its model sees.
        Empty for any other program: only llama.cpp has /props. It also understands our grammar."""
        try:
            with _call(self.url.rstrip("/").removesuffix("/v1") + "/props", key=self.key, timeout=1) as r:
                about = json.load(r)
                return about if "default_generation_settings" in about else {}
        except (OSError, ValueError, TypeError):
            return {}

    def ask(self, turns, grammar="", slot=None, chances=0, most=160):
        """One short answer to a conversation. `slot` keeps what comes first in the question ready for the next
        one (None: the last place, for long questions), `chances` tells how likely other words were, and `most=0`
        only reads the question ahead. Only the program that we start ourselves knows these three; without them, the
        answer is the same but slower."""
        for again in (True, False):
            try:
                self.resolve()
                if not most and not self.grammar:
                    return Answer()
                return self._answer(turns, grammar, slot, chances, most)
            except (OSError, ValueError, KeyError, IndexError) as e:
                if again and self._closed(e):
                    self.url, self.key, self.model = self.wanted
                    self.extras = None
                    continue
                raise self._explain(e) from e

    def _answer(self, turns, grammar, slot, chances, most):
        body = {"model": self.model, "temperature": 0, "max_tokens": most, "messages": turns, **self.extras}
        if self.grammar:
            body |= {"cache_prompt": True, "n_predict": most} | ({"grammar": grammar} if grammar else {})
            last = self.slots - 1
            body |= {"id_slot": last if slot is None else slot} if slot is None or slot < last else {}
            body |= {"logprobs": True, "top_logprobs": chances} if chances else {}
        with _call(self.url.rstrip("/") + "/chat/completions", body, self.key) as reply:
            choice = json.load(reply)["choices"][0]
        said = [
            (w["token"], {t["token"]: math.exp(t["logprob"]) for t in w.get("top_logprobs", [])})
            for w in (choice.get("logprobs") or {}).get("content") or []
        ]
        return Answer((choice["message"].get("content") or "").strip(), said)

    def think(self, system, prompt, grammar="", picture=None, like=()):
        wrote = False
        for again in (True, False):
            try:
                self.resolve()
                with self._post(system, prompt, grammar, picture if self.sees else None, like) as reply:
                    for text in self._read(reply):
                        wrote = wrote or bool(text)
                        yield text
                return
            except (OSError, ValueError, Closing) as e:
                if again and not wrote and self._closed(e):
                    self.url, self.key, self.model = self.wanted  # another program closed it: find or start one
                    self.extras = None
                    continue
                raise self._explain(e) from e

    def _closed(self, e):
        """Did a server that we found by ourselves go away?"""
        if self.wanted[0] != "auto":
            return False
        return e.code == 503 if isinstance(e, urllib.error.HTTPError) else not isinstance(e, ValueError)

    def _explain(self, e):
        if isinstance(e, urllib.error.HTTPError):
            why = TROUBLE.get(e.code, f"it answered with error {e.code}").format(name=self.name, model=self.model)
            return BrainError(f"{self.name} did not work: {why}.")
        return e if isinstance(e, BrainError) else BrainError(f"Cannot reach the model: {e}")

    def _post(self, system, prompt, grammar, picture=None, like=()):
        url = self.url.rstrip("/") + "/chat/completions"
        if picture:
            prompt = [{"type": "image_url", "image_url": {"url": picture.url}}, {"type": "text", "text": prompt}]
        body = {
            "model": self.model, "stream": True, "temperature": 0,
            "max_tokens": 800 if self._local() else 4000,  # some services think first, and that counts too
            "messages": [{"role": "system", "content": system}, *like, {"role": "user", "content": prompt}],
        }  # fmt: skip
        extras = {**self.extras, **({"grammar": grammar} if grammar and self.grammar else {})}
        if self.slots > 1:
            extras["id_slot"] = self.slots - 1  # the last place is for long questions, so the others stay ready
        try:
            return _call(url, body | extras, self.key)
        except urllib.error.HTTPError as e:
            if picture and e.code in REFUSES:
                reply = self._post(
                    system, prompt[1]["text"], grammar, like=like
                )  # when this works, the picture was the problem
                BLIND.add((self.url, self.model))
                return reply
            if e.code not in (400, 422) or not extras:
                raise
            self.extras, self.grammar, self.slots = {}, False, 0  # a strict server: plain requests from now on
            return _call(url, body, self.key)

    @staticmethod
    def _read(reply):
        for raw in reply:
            raw = raw.decode("utf-8", "replace").strip()
            if not raw.startswith("data:") or raw.endswith("[DONE]"):
                continue
            event = json.loads(raw[5:])
            if error := event.get("error"):
                closing = isinstance(error, dict) and error.get("code") == 503
                raise (Closing if closing else BrainError)(f"The model server said: {str(error)[:200]}")
            choices = event.get("choices") or [{}]
            yield (choices[0].get("delta") or {}).get("content") or ""  # empty while it thinks: a sign of life
