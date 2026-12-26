"""Settings and folders. Everything lives in ~/.echodive."""

import json
import os
import re
import tomllib
from importlib.resources import files
from pathlib import Path

from . import system

HOME = Path(os.environ.get("ECHODIVE_HOME", Path.home() / ".echodive"))
CHOICES = {"mode": ("practice", "act"), "ask": ("risky", "always"), "talk": ("never", "answers", "everything")}


class ConfigError(Exception):
    """The settings file has a mistake the owner can fix."""


def _default():
    return files(__package__).joinpath("default.toml").read_text(encoding="utf-8")


def defaults():
    return tomllib.loads(_default())


def load(home=HOME):
    home.mkdir(parents=True, exist_ok=True)
    home.chmod(0o700)
    path = home / "config.toml"
    if not path.exists():
        path.write_text(system.worded(_default()), encoding="utf-8")
    try:
        mine = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} has a mistake: {e}") from e
    if mine.pop("speak", False):  # as older settings files have it
        mine.setdefault("talk", "everything")
    base = defaults()
    known, yours = base["brains"], mine.get("brains", {})
    # An empty model, as older settings files have it, means the one that Echodive chooses.
    brains = {
        name: {**known.get(name, {}), **{k: v for k, v in yours.get(name, {}).items() if v != "" or k != "model"}}
        for name in {**known, **yours}
    }
    cfg = {**base, **mine, "brains": brains}
    for name, allowed in CHOICES.items():
        if cfg[name] not in allowed:
            raise ConfigError(f'{name} must be one of {", ".join(allowed)}, not "{cfg[name]}"')
    for role in ("brain", "deep"):
        if cfg[role] not in cfg["brains"] and not (role == "deep" and not cfg[role]):
            raise ConfigError(f'{role} = "{cfg[role]}", but there is no [brains.{cfg[role]}]')
    return cfg


def remember(key, value, brain=None, home=HOME):
    """Write one setting into config.toml, at the top or under [brains.NAME]. Your comments stay."""
    path = home / "config.toml"
    rows = path.read_text(encoding="utf-8").splitlines()
    tables = [i for i, row in enumerate(rows) if row.lstrip().startswith("[")]
    start = 0
    if brain:
        start = next((i + 1 for i in tables if rows[i].partition("#")[0].strip() == f"[brains.{brain}]"), None)
        if start is None:
            rows += ["", f"[brains.{brain}]"]
            start = len(rows)
    end = next((i for i in tables if i >= start), len(rows))
    text = json.dumps(value, ensure_ascii=False)
    for i in range(start, end):
        if m := re.match(rf'(\s*{key}\s*=\s*)("(?:[^"\\]|\\.)*"|true|false)(.*)', rows[i]):
            rows[i] = m[1] + text + m[3]
            break
    else:
        rows.insert(start, f"{key} = {text}")
    new = "\n".join(rows) + "\n"
    try:
        saved = tomllib.loads(new)
        if (saved["brains"][brain] if brain else saved)[key] != value:
            raise ValueError
    except (ValueError, KeyError) as e:  # an unusual file: never risk breaking it
        raise ConfigError(f"Please set {key} = {text} yourself in {path}") from e
    tmp = path.with_suffix(".tmp")
    tmp.write_text(new, encoding="utf-8")
    tmp.replace(path)
