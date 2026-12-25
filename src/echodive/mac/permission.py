"""Where to allow Echodive. Apple has renamed the same permission twice."""

import subprocess

NAMES = (((27, 3), "System & App Protection Override"), ((27, 0), "Device Control and Data Access"))


def macos():
    """Asked from macOS itself: some Python builds are told an older, compatible number."""
    try:
        return subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def name(version=None):
    version = version or macos()
    now = tuple(int(n) for n in (version + ".0").split(".")[:2] if n.isdigit())
    return next((title for since, title in NAMES if now >= since), "Accessibility")


def locked():
    """Is the lock screen in front?"""
    from Quartz import CGSessionCopyCurrentDictionary

    return bool((CGSessionCopyCurrentDictionary() or {}).get("CGSSessionScreenIsLocked"))


def how(version=None, what=""):
    return (
        f"System Settings > Privacy & Security > {what or name(version)}: add or turn on your terminal, "
        "quit it with Cmd+Q and open it again."
    )


def how_to_see():
    return how(what="Screen & System Audio Recording")
