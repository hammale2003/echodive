"""Memory in plain files you can read, edit or delete.

me.md           facts about you, added to every dive
apps/Mail.md    your tips for one app, added when that app is in front
lessons.jsonl   what you taught by showing
habits.jsonl    your ways of saying it, and your sites (see phrases.py)
routes.jsonl    dives that worked, by button name
journal.jsonl   past dives with timings

The text Echodive typed is never saved, except words you agreed to keep in a lesson.
Your own requests are saved.
"""

import json
import re
import time
from importlib.resources import files

from .. import system
from ..config import HOME
from .gate import plain
from .instinct import same_goal
from .lesson import fill, match

SKIP = set(["the", "and", "for", "with", "les", "des", "une", "dans", "pour", "avec", "sur", "mon", "mes"])
ME = system.worded("# Facts about you, one per line. Lines starting with # are ignored.\n# My browser is Safari.\n")


def words(s):
    return set(re.findall(r"\w{3,}", plain(s))) - SKIP


def notes(text, limit):
    kept = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    return "\n".join(kept)[:limit]


class Logbook:
    def __init__(self, home=HOME, journal=True):
        self.home, self.journal = home, journal
        self.kept = None, []  # when the habits were written, and what they are: they are asked for all the time
        (home / "apps").mkdir(parents=True, exist_ok=True)
        if not (home / "me.md").exists():
            (home / "me.md").write_text(ME, encoding="utf-8")

    def about(self, app):
        """What you wrote about yourself and about this app."""
        parts = []
        if me := notes((self.home / "me.md").read_text(encoding="utf-8"), 1000):
            parts.append("ABOUT THE OWNER\n" + me)
        if tips := self.tips(app):
            parts.append(f"TIPS FOR {app}\n{tips}")
        return "\n\n".join(parts)

    def context(self, goal, app):
        parts = [about] if (about := self.about(app)) else []
        if route := self.recall(goal):
            parts.append(f'A SIMILAR DIVE THAT WORKED ("{route["goal"]}")\n' + " -> ".join(route["moves"]))
        return "\n\n".join(parts)

    def tips(self, app):
        """The tips that ship with Echodive, then yours."""
        name = re.sub(r"[^\w -]", "_", app) + ".md"
        places = (files("echodive") / "tips" / name, self.home / "apps" / name)
        return "\n".join(notes(p.read_text(encoding="utf-8"), 1200) for p in places if p.is_file()).strip()

    def recall(self, goal):
        want, best, score = words(goal), None, 0.5
        for r in self._read("routes.jsonl"):
            have = words(r["goal"])
            s = len(want & have) / max(1, len(want | have))
            if s >= score:
                best, score = r, s
        return best

    def exact(self, goal, worked=True):
        """The steps you taught for this request, or those of a dive that `worked`."""
        for lesson in reversed(self.lessons()):
            words = match(lesson["goal"], goal)
            if words is not None:
                return fill(lesson["moves"], words)
        routes = self._read("routes.jsonl") if worked else []
        return next((r["moves"] for r in routes if same_goal(r["goal"], goal)), [])

    def may_become(self, words):
        """Could this unfinished sentence still be a request that you taught?"""
        start = " ".join(re.findall(r"\w+", plain(words)))
        return any(" ".join(re.findall(r"\w+", plain(r["goal"]))).startswith(start) for r in self.lessons())

    def lessons(self):
        return self._read("lessons.jsonl")

    def teach(self, goal, moves, example=""):
        kept = [r for r in self.lessons() if r["goal"].lower() != goal.lower()]
        self._write("lessons.jsonl", kept + [{"goal": goal, "example": example or goal, "moves": moves}], 500)

    def goals(self, n=6):
        """Requests that worked, newest first."""
        return [r["goal"] for r in self._read("routes.jsonl")[: -n - 1 : -1]]

    def learn(self, goal, moves):
        kept = [r for r in self._read("routes.jsonl") if not same_goal(r["goal"], goal)]
        self._write("routes.jsonl", kept + [{"goal": goal, "moves": moves}], 200)

    def habits(self):
        path = self.home / "habits.jsonl"
        when = path.stat().st_mtime_ns if path.exists() else 0
        if self.kept[0] != when:
            self.kept = when, self._read("habits.jsonl")
        return [dict(h) for h in self.kept[1]]

    def keep_habits(self, rows):
        self._write("habits.jsonl", rows, 300)
        self.kept = None, []  # on a PC, two changes in one moment have the same time

    def record(self, **dive):
        if self.journal:
            entry = {"time": time.strftime("%Y-%m-%d %H:%M"), **dive}
            self._write("journal.jsonl", self._read("journal.jsonl") + [entry], 500)

    def history(self, n=10):
        return self._read("journal.jsonl")[-n:]

    def _read(self, name):
        path, out = self.home / name, []
        for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out

    def _write(self, name, rows, limit):
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows[-limit:])
        tmp = self.home / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.home / name)
