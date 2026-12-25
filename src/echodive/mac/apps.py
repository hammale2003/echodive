"""The apps on this Mac, under every name you may use: "Calendar" and "Calendrier"."""

import functools
import os
import plistlib
import subprocess
import time
from pathlib import Path

from ..core.spoken import closest

FOLDERS = ("/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
           "~/Applications", "~/Applications/Chrome Apps.localized")  # fmt: skip
LOOK_AGAIN = 5  # seconds before a new app is noticed

_kept = {}  # {what was asked: (when the folders were looked at, when they last changed, the names)}


def languages():
    try:
        from Foundation import NSLocale

        yours = [str(code).split("-")[0] for code in NSLocale.preferredLanguages()]
    except ImportError:
        yours = []
    return list(dict.fromkeys([*yours, "en"]))


def _other_names(app, codes):
    table = app / "Contents/Resources/InfoPlist.loctable"
    try:
        tables = plistlib.loads(table.read_bytes())
    except (OSError, ValueError, plistlib.InvalidFileException):
        return set()
    known = [tables.get(code, {}) for code in codes]
    return {str(t[k]) for t in known for k in ("CFBundleDisplayName", "CFBundleName") if t.get(k)}


def _changed(folder):
    """When an app was last added to this folder or taken away, or None without the folder."""
    try:
        return Path(folder).expanduser().stat().st_mtime_ns
    except OSError:
        return None


def installed(folders=FOLDERS, codes=None):
    """{a name: the name "open -a" understands}. One sentence asks for it many times, and reading every app
    takes 20 ms, so it is kept until one of the folders changes. Do not change what you get."""
    asked, now = (tuple(map(str, folders)), tuple(codes or ())), time.monotonic()
    kept = _kept.get(asked)
    if kept and now - kept[0] < LOOK_AGAIN:
        return kept[2]
    changes = [_changed(folder) for folder in folders]
    names = kept[2] if kept and kept[1] == changes else _read(folders, codes or languages())
    _kept[asked] = now, changes, names
    return names


def _read(folders, codes):
    names = {"Finder": "Finder"}
    for folder in folders:
        for app in sorted(Path(folder).expanduser().glob("*.app")):
            for other in _other_names(app, codes):
                names.setdefault(other, app.stem)
            names[app.stem] = app.stem
    return names


def named(text, exact=False):
    """The app meant by this name, or None."""
    names = installed()
    found = closest(text, names, exact)
    return names[found] if found else None


@functools.lru_cache(maxsize=1)
def _browsers():
    from AppKit import NSBundle, NSWorkspace
    from Foundation import NSURL

    found = NSWorkspace.sharedWorkspace().URLsForApplicationsToOpenURL_(NSURL.URLWithString_("https://example.com"))
    return {str(bundle.bundleIdentifier()) for url in found or [] if (bundle := NSBundle.bundleWithURL_(url))}


def is_browser(pid):
    """Is it one of the apps that macOS opens web addresses with? So a browser that is new next year is known too."""
    from AppKit import NSRunningApplication

    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    return app is not None and str(app.bundleIdentifier()) in _browsers()


def open_as(name):
    """What runs now of the app with this name: one, nearly always, and none when it is not open."""
    from AppKit import NSBundle, NSRunningApplication, NSWorkspace

    space = NSWorkspace.sharedWorkspace()
    path = space.fullPathForApplication_(name)
    known = NSBundle.bundleWithPath_(path).bundleIdentifier() if path else None
    if known:  # asked of macOS each time. The list below is only new when the main thread draws
        return list(NSRunningApplication.runningApplicationsWithBundleIdentifier_(known))
    found = space.runningApplications()
    return [a for a in found if "".join(c for c in str(a.localizedName()) if c.isprintable()).strip() == name]


def is_gone(pid):
    try:
        os.kill(pid, 0)  # sends nothing, and only asks whether it is there
    except ProcessLookupError:
        return True
    except PermissionError:
        pass
    return False


@functools.lru_cache(maxsize=1)
def we_run_in():
    """The programs that Echodive was started from, such as the Terminal. They cannot end without ending it too."""
    listed = subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout.split()
    parents, pid, above = dict(zip(map(int, listed[::2]), map(int, listed[1::2]), strict=False)), os.getpid(), set()
    while pid > 1 and pid not in above:
        above.add(pid)
        pid = parents.get(pid, 0)
    return above


def running():
    """The apps with a window or an icon in the Dock now."""
    from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace

    found = NSWorkspace.sharedWorkspace().runningApplications()
    return [str(a.localizedName()) for a in found if a.activationPolicy() == NSApplicationActivationPolicyRegular]
