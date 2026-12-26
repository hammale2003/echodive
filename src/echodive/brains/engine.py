"""Starts your own models, so no other app has to be open.

When no model server answers, Echodive looks for a model file (.gguf) and for the
llama-server program on this Mac, and runs them on a private address with a fresh key.
It stops the model when it quits. Nothing is downloaded.

One model understands your words (ENGINE). When it only reads text, and another one here can look at pictures, that
one is started beside it as soon as there is something to look at (EYES). That second one is only a guest: it comes when
enough memory is free, and goes when your other programs need it.
"""

import atexit
import ctypes
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from .. import system
from ..config import HOME
from .base import BrainError, NoRoom, unseen

PROGRAMS = (
    "~/.unsloth/llama.cpp/llama-server", "/opt/homebrew/bin/llama-server", "/usr/local/bin/llama-server",
    "~/.unsloth/llama.cpp/llama-server.exe", "~/AppData/Local/Microsoft/WinGet/Links/llama-server.exe",
)  # fmt: skip
FOLDERS = (
    "~/.echodive/models", "~/models", "~/.cache/huggingface/hub", "~/.lmstudio/models",
    "~/.cache/lm-studio/models", "~/.unsloth/studio/exports", "~/.unsloth/studio/outputs", "~/Library/Caches/llama.cpp",
    "~/AppData/Local/llama.cpp",
)  # fmt: skip
SEES = "mmproj"  # what everybody calls the file with which a model looks at pictures
NOT_CHAT = ("embed", "bge", "rerank", SEES, "vocab", "whisper", "tts")
HOW_SMALL = re.compile(r"[-_.](ud-)?(i?q\d|b?f(16|32)).*$")  # the end of a name: how much a model was made smaller
SMALLEST = 300_000_000  # anything smaller is a part or a helper file, not a chat model
PART = re.compile(r"-(\d{5})-of-(\d{5})$")
CONTEXT = 26880  # a full map of a busy window is about 8000 tokens, and the rules of all the questions are 18300
# Several questions stay half read: the window, the menus and the small ones (see AT_WINDOW in prompts.py), and one
# place is left for everything else. So your words are all that is left to read when you stop talking. They share the
# CONTEXT, which is kept in 8 bits: half the memory, and the same answers. They are read in parts of 384: from 20 for
# each place on, so with 448, the program sets 2.4 GB more aside. An older llama.cpp that does not know this starts the
# simple way.
READY = [
    "--parallel", "24", "--kv-unified", "--no-cache-idle-slots", "--cache-ram", "1024", "--batch-size", "512",
    "--ubatch-size", "384", "--flash-attn", "on", "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
]  # fmt: skip
SIMPLE = ["--parallel", "1", "--ctx-size", str(CONTEXT)]
# A picture of a window is about 1300 tokens, and what is asked about it comes after it. So it is read only once, and in
# parts of 512: the questions about names, in the other program, then wait 1.0 s for it instead of 1.3 s.
A_PICTURE = 4096
LOOKING = [
    "--parallel", "1", "--ctx-size", str(A_PICTURE), "--cache-ram", "0", "--batch-size", "2048",
    "--ubatch-size", "512", "--flash-attn", "on",
]  # fmt: skip
BESIDE = 1_700_000_000  # the memory that it needs next to its files
# In percent of the memory, what macOS can still give to your other programs:
KEPT = 20  # after it has started, or it does not start
TOO_LITTLE = 10  # when it is less, it goes. Far below, because the start itself costs a little more than its files
CRITICAL = 4  # so does macOS call the worst of three states. The middle one is usual when much is open
PATIENCE = 4  # looks, one every 3 seconds: when it starts, macOS needs a moment to put the memory of idle programs away
AWAY = 600  # seconds before it comes back after that
_direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))


@dataclass
class ModelFile:
    name: str
    path: Path
    size: int

    def __str__(self):
        return f"{self.name}  ({self.size / 1e9:.1f} GB{', sees pictures' if self.eyes else ''})"

    @cached_property
    def eyes(self):
        """A model that can look at pictures has a second, small file for that beside it. With several models in one
        folder, its name says whose it is."""
        files = [p for p in self.path.parent.glob("*.gguf") if p.exists()]
        eyes = sorted((p for p in files if SEES in p.name.lower()), key=lambda p: p.stat().st_size)
        if len({_family(p) for p in files if p not in eyes}) > 1:
            mine = _family(self.path)
            eyes = [p for p in eyes if (its := _family(p)) and (its.startswith(mine) or mine.startswith(its))]
        return eyes[0] if eyes else None


def _family(path):
    """The part of its name that a model has in all its sizes, and its eyes as well."""
    return re.sub(rf"[^a-z0-9]|{SEES}", "", HOW_SMALL.sub("", path.stem.lower()))


def memory():
    return _from_windows()[0] or os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")


def _from_windows():
    """(the memory of this PC, what is free of it), or zeros on another computer."""
    if sys.platform != "win32":
        return 0, 0
    from ..win import computer

    return computer.memory()


def can_give():
    """How much of the memory macOS can still give to a program, in percent. It counts what idle programs hold as well,
    because it can make that smaller. Memory that is really free is rare on a Mac, also when all is well."""
    whole, free = _from_windows()
    if whole:
        return 100 * free // whole
    percent = _from_macos("kern.memorystatus_level")
    return 100 if percent is None else percent


def is_short():
    return can_give() < TOO_LITTLE or _from_macos("kern.memorystatus_vm_pressure_level") == CRITICAL


def _from_macos(name):
    """A number that macOS keeps about itself, or None when it does not have it."""
    number, size = ctypes.c_int64(0), ctypes.c_size_t(8)  # most only fill the first 4 bytes
    ask = None if sys.platform == "win32" else getattr(ctypes.CDLL(None), "sysctlbyname", None)
    failed = ask is None or ask(name.encode(), ctypes.byref(number), ctypes.byref(size), None, ctypes.c_size_t(0))
    return None if failed else number.value


def program():
    """The llama-server program, or None."""
    places = [shutil.which("llama-server"), *(os.path.expanduser(p) for p in PROGRAMS)]
    return next((p for p in places if p and os.access(p, os.X_OK)), None)


def _whole(path):
    """(name, size) of a model, or None when it is a later part or a part is missing."""
    part = PART.search(path.stem)
    if not part:
        return path.stem, path.stat().st_size
    if int(part[1]) != 1:
        return None
    name = path.stem[: part.start()]
    parts = [path.with_name(f"{name}-{n:05}-of-{part[2]}.gguf") for n in range(1, int(part[2]) + 1)]
    return (name, sum(p.stat().st_size for p in parts)) if all(p.exists() for p in parts) else None


def files(folders=None, room=None):
    """Chat models on this Mac that fit in its memory, a Qwen first, then the best size. Of two with nearly the same
    size, the one that only reads text goes first: it is the better one with words."""
    room = room or memory()
    if folders is None:
        folders = [Path(f).expanduser() for f in FOLDERS] + sorted(Path.home().glob(".*/models"))
    found = {}
    for folder in folders:
        for path in Path(folder).rglob("*.gguf"):
            try:
                whole = None if any(w in path.name.lower() for w in NOT_CHAT) else _whole(path)
            except OSError:
                continue  # a broken link or a file that just went away
            if whole and SMALLEST <= whole[1] <= room * 0.6:
                found.setdefault(path.resolve(), ModelFile(whole[0], path, whole[1]))

    # Bigger is wiser, but above a third of the memory it slows the whole Mac down.
    def order(m):
        return "qwen" not in m.name.lower(), m.size > room / 3, -m.size

    models = sorted(found.values(), key=order)
    same = [m for m in models if order(m)[:2] == order(models[0])[:2] and m.size > 0.9 * models[0].size]
    first = [m for m in same if not m.eyes][:1]
    return first + [m for m in models if m not in first]


def with_eyes(room=None):
    """Those that look at pictures, and are small enough to run beside another one."""
    return [m for m in files() if m.eyes and m.size <= (room or memory()) / 4]


def choose(models, wanted="auto"):
    if wanted == "auto":
        return models[0] if models else None
    path = Path(wanted).expanduser()
    if path.is_file():
        return ModelFile(path.stem, path, path.stat().st_size)
    return next((m for m in models if wanted.lower() in m.name.lower()), None)


class Engine:
    def __init__(self, home=HOME, looks=False):
        """`looks`: it is only there to look at pictures."""
        self.home, self.looks, self.process, self.lock = home, looks, None, threading.Lock()
        self.url = self.key = self.model = ""
        self.back = 0.0  # when it may start again, after it made room for your other programs

    @property
    def note(self):
        return self.home / ("eyes.json" if self.looks else "engine.json")

    def running(self):
        return self.process is not None and self.process.poll() is None

    def start(self, wanted="auto", patience=120):
        """Returns (address, key, model name). Quick when the model is already loaded."""
        with self.lock:
            if self.running() and (wanted == "auto" or wanted.lower() in self.model.lower()):
                return self.url, self.key, self.model
            if not self.running() and (shared := self._shared(wanted)):
                return shared
            models = with_eyes() if self.looks else files()
            model, exe = choose(models, wanted), program()
            if model is None or self.looks and not model.eyes:
                known = "You have: " + ", ".join(m.name for m in models) + "." if models else ""
                here = f"on this {system.HERE.computer}"
                what = f"No model file was found {here}." if wanted == "auto" else f"There is no model {wanted!r}."
                what = f"No model {here} looks at pictures." if self.looks else what
                raise BrainError(f"{what} {known}".strip())
            if exe is None:
                raise BrainError(f"{model.name} is here, but the program to run it is not: {system.HERE.llama}")
            if self.looks:
                self._find_room(model)
            self._stop()
            self._launch(exe, model, patience)
            return self.url, self.key, self.model

    def _launch(self, exe, model, patience):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        url, key = f"http://127.0.0.1:{port}/v1", secrets.token_urlsafe(24)
        command = [
            exe, "--model", str(model.path), "--alias", model.name, "--host", "127.0.0.1", "--port", str(port),
            "--jinja", "--offline", "--no-webui",
        ]  # fmt: skip
        self.home.mkdir(parents=True, exist_ok=True)
        log = self.note.with_suffix(".log")
        end = time.monotonic() + patience
        if not any(self._run([*command, *more], log, url, key, end) for more in self._ways(model)):
            raise BrainError(f"{model.name} did not start. The reason is in {log}")
        self.url, self.key, self.model = url, key, model.name
        note = {"url": url, "key": key, "model": model.name, "pid": self.process.pid, "owner": os.getpid()}
        with open(os.open(self.note, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(note, f)
        if self.looks:
            threading.Thread(target=self._make_room, args=(self.process,), daemon=True).start()

    def _find_room(self, model):
        """A Mac whose memory is full stands still. So nothing is started there that Echodive can do without."""
        needs = model.size + model.eyes.stat().st_size + BESIDE
        if time.monotonic() < self.back or can_give() - 100 * needs / memory() < KEPT:
            raise NoRoom(f"{model.name} needs {needs / 1e9:.0f} GB of memory, and too little is free now.")

    def _make_room(self, process, every=3):
        """It goes when memory gets short, and not for a moment only."""
        times = 0
        while self.process is process and process.poll() is None:
            times = times + 1 if is_short() else 0
            if times == PATIENCE:
                self.back = time.monotonic() + AWAY
                print("eyes: memory gets short, so the model that looks at pictures was stopped", flush=True)
                self.stop()
                return
            time.sleep(every)

    def _ways(self, model):
        """How to start it, the best way first. A program that is older does not know them all."""
        eyes = ["--mmproj", str(model.eyes)] if model.eyes else []
        if self.looks:
            return [[*LOOKING, *eyes, "--image-min-tokens", "1024"], [*LOOKING, *eyes]]
        words = [*READY, "--ctx-size", str(CONTEXT)]
        # The only model here may do both. When its eyes do not fit it, it still reads text.
        return [[*READY, "--ctx-size", str(CONTEXT + A_PICTURE), *eyes], words, SIMPLE] if eyes else [words, SIMPLE]

    def _run(self, command, log, url, key, end):
        """Start the program and wait until it answers. False when it stops or takes too long."""
        with open(log, "wb") as out:
            self.process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                env={**os.environ, "LLAMA_API_KEY": key},  # not on the command line, where anyone can read it
                **unseen(),
            )  # fmt: skip
        if sys.platform == "win32":
            from ..win import computer

            computer.end_with_us(self.process)
        while not _answers(url, key):
            if self.process.poll() is not None or time.monotonic() > end:
                self._stop()
                return False
            time.sleep(0.1)
        return True

    def _shared(self, wanted):
        """The model of another Echodive that is running, such as the menu bar app."""
        try:
            known = json.loads(self.note.read_text(encoding="utf-8"))
            url, key, model = known["url"], known["key"], known["model"]
            owner, pid = int(known["owner"]), int(known["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        if not _alive(owner):
            # It crashed and left its model behind. Only ours knows this key, so it is safe to stop.
            if _answers(url, key):
                os.kill(pid, signal.SIGTERM)
            return None
        if wanted != "auto" and wanted.lower() not in model.lower():
            return None
        return (url, key, model) if _answers(url, key) else None

    def stop(self):
        with self.lock:
            self._stop()

    def _stop(self):
        process, self.process = self.process, None
        if process is None:
            return
        self.note.unlink(missing_ok=True)
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def _alive(pid):
    if sys.platform == "win32":  # there, os.kill() would end it
        from ..win import computer

        return computer.alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    return True


def _answers(url, key):
    request = urllib.request.Request(url + "/models", headers={"Authorization": f"Bearer {key}"})
    try:
        with _direct.open(request, timeout=1) as r:
            return r.status == 200
    except (OSError, ValueError):
        return False


ENGINE, EYES = Engine(), Engine(looks=True)


def stop():
    """Both of them."""
    EYES.stop()
    ENGINE.stop()


atexit.register(stop)
