"""The apps on this PC, under every name you may use, and the ones that are open now.

Windows has one list for all of them, with their names in your language: the one of the Start menu."""

import contextlib
import os
import re
import threading
import time
from dataclasses import dataclass

from .. import system
from ..core.gate import private
from ..core.spoken import closest
from ..core.text import clean, plain
from . import api, uia

LOOK_AGAIN = 60  # seconds before a new app is noticed
BY_ID = "shell:AppsFolder\\"
FILES, SETTINGS = "Microsoft.Windows.Explorer", "windows.immersivecontrolpanel_"
EXPLORER = "explorer.exe"  # the program that shows the desktop, the files and the small windows of Windows
IN_ENGLISH = {FILES: "File Explorer", SETTINGS: "Settings"}  # which the rules for the models call them
START = "Start"  # the menu with all apps, and its search
OF_THE_START = (
    "startmenuexperiencehost.exe",
    "searchhost.exe",
    "searchapp.exe",
    "searchui.exe",
    "shellexperiencehost.exe",
)
RUN, STARTS_ANYTHING = "Run", "12298"  # the small window that starts whatever is written in it, and its field
PROGRAMS = (".exe", ".msc", ".cpl", ".bat", ".cmd", ".com", ".appref-ms")  # and no page or text that came with one
REMOVES = re.compile(r"\bunins|\bdesins|\bdeins|\bdisins")  # "Uninstall Git" is in the list of the Start menu too
HUMPS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
# What you write in one of these can do anything. It has another name in each language, so its windows tell it.
TERMINAL = "Terminal"
CONSOLES = ("consolewindowclass", "cascadia_hosting_window_class", "mintty", "virtualconsoleclass", "putty")
SHELLS = (
    "cmd powershell powershell_ise pwsh wt windowsterminal mintty alacritty wezterm-gui hyper tabby warp conemu "
    "conemu64 putty kitty wsl bash ubuntu debian"
).split()
BROWSERS = r"SOFTWARE\Clients\StartMenuInternet"  # where each of them registers

_kept, _one = {"apps": None, "at": 0.0, "busy": False}, threading.Lock()


@dataclass(frozen=True)
class App:
    name: str
    id: str = ""  # what Windows starts it with
    exe: str = ""  # its program, when it is not from the Store


def installed():
    """{a name: the app}. This takes Windows half a second, so it is read once, and again from time to time in the
    background, because you may have installed something."""
    with _one:
        if _kept["apps"] is None:
            _kept.update(apps=_read(), at=time.monotonic())
        elif time.monotonic() - _kept["at"] > LOOK_AGAIN and not _kept["busy"]:
            _kept["busy"] = True
            threading.Thread(target=_read_again, daemon=True).start()
    return _kept["apps"]


def _read_again():
    if apps := _read():
        _kept["apps"] = apps
    _kept.update(at=time.monotonic(), busy=False)


def _read():
    return named_in_all_ways(_start_menu())


def _start_menu():
    """(name, id, program) of everything in the Start menu."""
    uia.start()
    import comtypes.client

    with contextlib.suppress(comtypes.COMError, OSError, AttributeError):
        list_ = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder").Items()
        items = [list_.Item(n) for n in range(list_.Count)]
        return [(i.Name, i.Path, i.ExtendedProperty("System.Link.TargetParsingPath") or "") for i in items]
    return []


def named_in_all_ways(entries, called=api.called):
    """{a name: its app}, from the list of the Start menu. "Microsoft Word" is Word too, and Notepad is also found by
    its English name on a PC that calls it Bloc-notes."""
    names, others = {}, []
    for name, id, exe in entries:
        exe = str(exe).strip('" ')
        a_text = exe and not exe.startswith("::") and not exe.lower().endswith(PROGRAMS)  # "::" is a part of Windows
        if a_text or REMOVES.search(plain(f"{name} {os.path.basename(exe)}")):
            continue
        app = App(clean(name, 80), str(id), exe)
        if app.name:
            names.setdefault(app.name, app)
            others.append(app)
    for app in others:
        english = [text for id, text in IN_ENGLISH.items() if app.id.startswith(id)]
        if not english and "!" in app.id:  # Microsoft.WindowsNotepad_8wekyb3d8bbwe!App
            english = [" ".join(HUMPS.findall(app.id.partition("_")[0].rpartition(".")[2]))]
        folder = os.path.basename(app.exe.replace("\\", "/")).lower() == EXPLORER  # a link that only opens one
        for other in (*english, clean(called(app.exe), 80) if app.exe and not folder else ""):
            if other:
                names.setdefault(other, app)
    return names


def named(text, exact=False):
    """The app meant by this name, or None."""
    names = installed()
    found = closest(text, names, exact)
    return names[found].name if found else None


def _same_file(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def own_name(window):
    """How the Start menu calls the app of this window, or else how its program calls itself."""
    id, exe = api.store_id(window.pid), api.exe_of(window.pid)
    file, apps = os.path.basename(exe).lower(), list(dict.fromkeys(installed().values()))
    if file in OF_THE_START:
        return START
    if file == EXPLORER:
        return next((app.name for app in apps if app.id == FILES), "File Explorer")
    alike = [app for app in apps if app.exe and os.path.basename(app.exe).lower() == file]
    called = clean(api.called(exe), 80)
    ways = (
        [app for app in apps if id and app.id == id],
        [app for app in alike if _same_file(app.exe, exe) and app.name == called],
        [app for app in alike if _same_file(app.exe, exe)],
        [app for app in apps if called and app.name == called],
        alike if len(alike) == 1 else [],  # an app that updates itself starts from another folder each time
    )
    if found := next((found[0].name for found in ways if found), ""):
        return found
    title = clean(window.title, 80) if window.kind == api.FRAME else ""
    return (named(title, exact=True) or title) if title else called or file.removesuffix(".exe") or "?"


def is_of_windows(window):
    """Is it one of the Explorer, or a small one of Windows itself?"""
    return os.path.basename(api.exe_of(window.pid)).lower() == EXPLORER


def is_terminal(window):
    program = os.path.basename(api.exe_of(window.pid)).lower().removesuffix(".exe")
    return window.kind.lower() in CONSOLES or program in SHELLS


def name_of(window):
    """The name of the app of a window, as the gate has to know it."""
    name = own_name(window)
    if is_terminal(window) and plain(name) not in system.WINDOWS.terminals:
        return TERMINAL
    return name


def is_private(window, name=""):
    """Does it keep passwords? Then it is left alone, whatever the Start menu calls it."""
    exe = api.exe_of(window.pid)
    return any(map(private, (name or own_name(window), api.called(exe), os.path.basename(exe))))


def _browsers():
    import winreg

    found = []
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        with contextlib.suppress(OSError), winreg.OpenKey(root, BROWSERS) as key:
            for n in range(winreg.QueryInfoKey(key)[0]):
                with contextlib.suppress(OSError):
                    command = winreg.QueryValue(key, winreg.EnumKey(key, n) + r"\shell\open\command")
                    found.append(command.split('"')[1] if command.startswith('"') else command)
    return found


def is_browser(pid):
    """Is it one of the apps that registered as a browser? So one that is new next year is known too."""
    exe = api.exe_of(pid) if pid else ""
    return bool(exe) and any(_same_file(exe, browser) for browser in _browsers())


def open_as(name):
    """The windows of the app with this name, also those that are folded away."""
    there = [window for window in api.windows(folded=True) if not window.aside]
    asleep = [window for window in there if window.away and window.kind == api.FRAME]  # an app of the Store, closed
    return [window for window in there if window not in asleep and own_name(window) == name]


def id_of(name):
    """What starts it, as a click in the Start menu does. Only what is in there can be started."""
    if name not in installed():
        raise RuntimeError(f"cannot open {name}")
    return installed()[name].id
