"""Errors and keys shared by all brains."""

import os
import re
import subprocess
import sys

SERVICE = "echodive"


class BrainError(Exception):
    """Something the owner can fix, in plain words."""


class NoRoom(BrainError):
    """Too little memory is free now. In a moment there may be enough."""


def key_for(name, cfg):
    """An environment variable first, then the macOS Keychain."""
    if key := os.environ.get(cfg.get("key_env") or "ECHODIVE_KEY_" + name.upper().replace("-", "_")):
        return key
    if sys.platform != "darwin":
        return ""
    r = subprocess.run(
        ["security", "find-generic-password", "-s", SERVICE, "-a", name, "-w"],
        capture_output=True, text=True,
    )  # fmt: skip
    return r.stdout.strip() if r.returncode == 0 else ""


def store_key(name, key):
    """Save a key typed in the menu. It goes in through a pipe, so no other program can see it."""
    if not re.fullmatch(r"[\w.:+/=~-]{8,500}", key):
        raise BrainError("That does not look like a key. Copy it again, without spaces.")
    order = f'add-generic-password -U -s {SERVICE} -a "{name}" -w "{key}"\n'
    r = subprocess.run(["security", "-i"], input=order, capture_output=True, text=True)
    if r.returncode or key_for(name, {}) != key:
        raise BrainError("macOS did not save the key in your Keychain.")


def save_key(name):
    """macOS asks for the key itself, so it never appears in the shell history."""
    return subprocess.call(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", name, "-w"])
