"""Claude Code, Codex or your own agent, used as a pure thinker.

They run in an empty folder. Claude Code gets no tools and Codex a read-only sandbox,
so the only way they can touch your computer is by answering with moves, which go
through the gate. Your own command has whatever rights you give it.
"""

import atexit
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from .base import BrainError, unseen

TIMEOUT = 120  # seconds
PATH = os.pathsep.join([
    os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin",
    os.path.expanduser("~/.local/bin"), os.path.expanduser("~/.bun/bin"),
    *([os.path.join(os.environ["APPDATA"], "npm")] if "APPDATA" in os.environ else []),
])  # fmt: skip
STARTS = re.compile(r'"%(?:~dp0|dp0%)\\?([^"]+)"\s+%\*')  # the last line of a .cmd file that npm made


LOGIN = {"claude": "claude auth login", "codex": "codex login"}
SIGNED_OUT = re.compile(r"authenticat|oauth|unauthorized|not logged in|please run /login|\b401\b", re.I)
LIMIT = re.compile(r"\b429\b|too many requests|rate limit|(usage|session|weekly) limit", re.I)


def explain(name, kind, output):
    """One plain sentence. Only the last lines count: Codex also prints the whole request."""
    last = " ".join([x.strip() for x in output.splitlines() if x.strip()][-2:])[-300:]
    if kind in LOGIN and SIGNED_OUT.search(last):
        return f"{name} is signed out. In a Terminal window, run: {LOGIN[kind]}"
    if LIMIT.search(last):
        return f"{name} reached its limit for now. Wait a little, or choose another brain."
    return f"{name} failed: {last or 'it gave no reason'}"


def find(tool):
    return shutil.which(tool, path=PATH)


def full(command):
    """The same command with the whole path of its program. On a PC, npm makes a small .cmd file for each tool. Windows
    cuts an argument at its first new line when it runs such a file, so what the file starts is started instead."""
    exe = find(command[0])
    if not exe:
        raise BrainError(f"{command[0]} is not installed.")
    file = Path(exe)
    starts = STARTS.search(file.read_text("utf-8", "replace")) if file.suffix.lower() == ".cmd" else None
    script = file.parent / starts[1] if starts else None
    if script is None or not script.exists():
        return [exe, *command[1:]]
    node = file.with_name("node.exe")
    runs = [] if script.suffix.lower() == ".exe" else [str(node) if node.exists() else find("node") or "node"]
    return [*runs, str(script), *command[1:]]


def _folder():
    """An empty one, so there is nothing to read. A PC keeps it while a program is still in it."""
    return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)


def _environment():
    return {k: v for k, v in os.environ.items() if k != "CLAUDECODE"} | {"PATH": PATH}


class Ready:
    """A few Claude Codes that have started, each waiting for its only question. Each answer comes from a
    new one, so nothing of an earlier screen stays in its memory. Two, because the first may be needed for
    words that you then change."""

    def __init__(self, spare=2):
        self.lock, self.command, self.programs, self.folder, self.spare = threading.RLock(), None, [], None, spare

    def prepare(self, command):
        with self.lock:
            if self.command != command:
                self._forget()
                self.command = command
            self._fill()

    def refill(self, command):
        """After a question. One with other rules, such as "what should be written here", does not throw away
        those that wait for your next order."""
        with self.lock:
            self.command = self.command or command
            self._fill()

    def _fill(self):
        self.programs = [p for p in self.programs if p.poll() is None]
        while len(self.programs) < self.spare:
            self.programs.append(self._start(self.command))

    def take(self, command):
        with self.lock:
            while self.command == command and self.programs:
                program = self.programs.pop(0)
                if program.poll() is None:
                    return program
        return self._start(command)

    def _start(self, command):
        command = full(command)
        with self.lock:  # or two that start at once make two folders, and the first one is gone at once
            self.folder = self.folder or _folder()
        pipe = subprocess.PIPE
        return subprocess.Popen(
            command, stdin=pipe, stdout=pipe, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace",
            cwd=self.folder.name, env=_environment(), **unseen(),
        )  # fmt: skip

    def _forget(self):
        for program in self.programs:
            program.kill()
        self.command, self.programs = None, []

    def stop(self):
        with self.lock:
            self._forget()


READY = Ready()
atexit.register(READY.stop)


class CommandBrain:
    def __init__(self, name, cfg):
        self.name, self.kind, self.model = name, cfg["kind"], cfg.get("model", "")
        self.own, self.effort = cfg.get("command") or [], cfg.get("effort", "")
        self.quick = self.kind == "claude"  # it can begin while you still talk
        self.sees = cfg.get("sees", self.kind in ("claude", "codex"))  # your own command only gets text
        self.grid = cfg.get("grid", 0)
        self.program = None  # the one that writes an answer now

    def cancel(self):
        """Nobody needs the answer any more."""
        if program := self.program:
            program.kill()

    def build(self, system, out, picture=""):
        model = ["--model", self.model] if self.model else []
        if self.kind == "claude":
            if self.effort:
                model += ["--effort", self.effort]
            return [
                "claude", "-p", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                "--no-session-persistence", "--input-format", "stream-json", "--output-format", "stream-json",
                "--include-partial-messages", "--verbose", "--system-prompt", system, *model,
            ]  # fmt: skip
        if self.kind == "codex":
            if self.effort:
                model += ["-c", f"model_reasoning_effort={self.effort}"]
            return [
                "codex", "exec", *(["--image", picture] if picture else []), "--ephemeral", "--ignore-user-config",
                "--skip-git-repo-check", "--sandbox", "read-only", "-o", out, *model, "-",
            ]  # fmt: skip
        if not self.own:
            raise BrainError(f"[brains.{self.name}] needs a command.")
        return list(self.own)

    def get_ready(self, system):
        """Claude Code needs seconds to start, so the next one starts before you ask."""
        if self.kind == "claude" and find("claude"):
            READY.prepare(self.build(system, ""))

    def think(self, system, prompt, grammar="", picture=None):
        if self.kind == "claude":
            yield from self._claude(system, prompt, picture)
            return
        with _folder() as tmp:
            out, seen = os.path.join(tmp, "answer.txt"), os.path.join(tmp, "window.jpg") if picture else ""
            if picture:
                with open(seen, "wb") as f:
                    f.write(picture.data)
            command = full(self.build(system, out, seen))
            text = f"{system}\n\n{prompt}"
            pipe = subprocess.PIPE
            with subprocess.Popen(
                command, stdin=pipe, stdout=pipe, stderr=pipe, encoding="utf-8", errors="replace", cwd=tmp,
                env=_environment(), **unseen(),
            ) as self.program:  # fmt: skip
                try:
                    said, problems = self.program.communicate(text, TIMEOUT)
                except subprocess.TimeoutExpired as e:
                    self.program.kill()
                    raise BrainError(f"{self.name} took more than 2 minutes.") from e
            if self.program.returncode:
                raise BrainError(explain(self.name, self.kind, problems.strip() or said))
            if self.kind == "codex" and os.path.exists(out):
                with open(out, encoding="utf-8") as f:
                    yield f.read()
            else:
                yield said

    def _claude(self, system, prompt, picture=None):
        """The answer word by word, so the first move is made before the last word is written."""
        command = self.build(system, "")
        program = self.program = READY.take(command)
        slow = threading.Timer(TIMEOUT, program.kill)
        slow.start()
        other, wrote, over = [], False, False
        try:
            if picture:
                data = base64.b64encode(picture.data).decode()
                image = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}
                prompt = [image, {"type": "text", "text": prompt}]
            question = {"type": "user", "message": {"role": "user", "content": prompt}}
            try:
                program.stdin.write(json.dumps(question) + "\n")
                program.stdin.flush()
            except OSError:
                pass  # it ended already, and its last words say why
            READY.refill(command)  # now, so that the next one has started when this answer is there
            for line in program.stdout:
                try:
                    event = json.loads(line)
                except ValueError:
                    other.append(line)
                    continue
                words = event.get("event", {}).get("delta", {}).get("text") or ""
                wrote = wrote or bool(words)
                yield words  # also an empty one: while it thinks, that is a sign of life
                if event.get("type") == "result":
                    over = True
                    if event.get("is_error"):
                        why = event.get("result") or "\n".join(map(str, event.get("errors") or [event.get("subtype")]))
                        raise BrainError(explain(self.name, self.kind, str(why)))
                    if not wrote:
                        yield str(event.get("result") or "")
                    break
            if not over:
                if slow.finished.is_set():
                    raise BrainError(f"{self.name} took more than 2 minutes.")
                raise BrainError(explain(self.name, self.kind, "".join(other)))
        finally:
            slow.cancel()
            program.kill()
            program.wait()
