"""Brains. A brain has one method: think(system, prompt, grammar="") yields text. One that `sees` also takes a
`picture` (see core/picture.py). When it counts the places in a picture from 0 to 1000, its `grid` is 1000."""

from urllib.parse import urlparse

from .base import BrainError, key_for
from .command import CommandBrain, find
from .openai import BLIND, LOOPBACK, OpenAIBrain

KINDS = {
    "openai": OpenAIBrain,
    "claude": CommandBrain,
    "codex": CommandBrain,
    "command": CommandBrain,
}


def make(cfg, name):
    brain = cfg["brains"].get(name)
    if brain is None:
        raise BrainError(f"There is no brain called {name!r} in config.toml.")
    if brain.get("kind") not in KINDS:
        raise BrainError(f"Brain {name!r} needs a kind: {', '.join(KINDS)}.")
    return KINDS[brain["kind"]](name, brain)


def on_this_mac(cfg, name):
    """True when nothing this brain reads can leave the Mac."""
    brain = cfg["brains"].get(name, {})
    url = brain.get("url", "auto")
    return brain.get("kind") == "openai" and (url == "auto" or urlparse(url).hostname in LOOPBACK)


def sees(cfg, name):
    """Can it look at pictures, as far as anybody knows? Asked without starting it."""
    brain = cfg["brains"].get(name, {})
    if brain.get("kind") == "openai":
        return brain.get("sees", "auto") is not False and (brain.get("url"), brain.get("model")) not in BLIND
    return brain.get("sees", brain.get("kind") in ("claude", "codex"))


def missing(cfg, name):
    """What the owner still has to do before this brain can work, or an empty string."""
    brain = cfg["brains"][name]
    if brain.get("kind") in ("claude", "codex"):
        return "" if find(brain["kind"]) else "not installed"
    if brain.get("kind") == "openai" and brain.get("url", "auto").startswith("https:") and not key_for(name, brain):
        return "needs a key"
    return ""
