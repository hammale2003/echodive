"""A Mac, or a PC with Windows: what has another name there, and what its keys do.

The rest of Echodive is the same on both. `HERE` is the computer that it runs on, and it is read each time, so a test
can put the other one there. The rules for the models are written for a Mac: worded() puts the names of a PC into them.
"""

import re
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class System:
    name: str
    computer: str  # what you call it yourself
    keychain: str  # where it keeps the keys of a service
    switch: str  # where Echodive is switched on
    files: str  # the app that shows your files. It is in front when nothing else is
    settings: str  # how the address of a page of the settings begins. To open one changes nothing
    page: str  # and how it goes on
    an_app: str  # what may stand in the name of an app
    llama: str  # the command that installs llama.cpp
    main: str  # the key that is held for most shortcuts
    held: tuple  # every key that is held for another one
    keys: tuple  # the keys that have a name
    deletes: tuple  # those of them that may delete what is selected
    alike: dict  # other names for them
    safe_keys: frozenset  # shortcuts that do the same everywhere, and nothing that is for good
    terminals: tuple
    quits: str = ""  # the shortcut that quits an app, when there is one that does nothing else
    always_open: str = ""  # the app that starts again when it is quit, and without it the desktop is empty
    menus_tell: bool = True  # do the menus know every shortcut? Then one that is in no menu does nothing
    terminals_ask: bool = True  # does a terminal ask you before it ends what still runs in it?
    private: tuple = ()  # more names of apps that keep passwords
    chats: tuple = ()  # and of apps where you write to people
    mails: tuple = ()  # of these, the ones where a new line sends nothing
    words: tuple = ()  # what the rules for the models call it, and what it is called here


_ALIKE = {"option": "alt", "opt": "alt", "control": "ctrl", "return": "enter", "esc": "escape"}
_MOVES = ("up", "down", "left", "right", "pageup", "pagedown", "home", "end")

MAC = System(
    name="macOS",
    computer="Mac",
    keychain="your Keychain",
    switch="the menu bar",
    files="Finder",
    settings="x-apple.systempreferences:",
    page=r"[\w.-]+(\?[\w-]+)?",
    an_app=r"\w[\w .+-]*",
    llama="brew install llama.cpp",
    main="cmd",
    held=("cmd", "shift", "ctrl", "alt"),
    keys=("enter", "tab", "escape", "space", "delete", *_MOVES),
    deletes=("delete",),
    alike=_ALIKE | {"command": "cmd", "backspace": "delete"},
    safe_keys=frozenset(
        "cmd+t cmd+n cmd+f cmd+l cmd+a cmd+c cmd+z cmd+r cmd+g cmd+[ cmd+] cmd+tab cmd+space cmd+up cmd+down cmd+left "
        "cmd+right shift+tab shift+enter alt+enter".split()  # the last two begin a new line
    ),
    terminals=("terminal", "iterm2", "iterm", "warp", "ghostty", "kitty", "alacritty", "wezterm"),
    quits="cmd+q",
    always_open="Finder",
)

WINDOWS = System(
    name="Windows",
    computer="PC",
    keychain="the Credential Manager of Windows",
    switch="its own window",
    files="File Explorer",
    settings="ms-settings:",
    page=r"[\w-]*",  # without a "?": what comes after it can do more than open a page
    an_app=r"\w[\w .+()&',-]*",
    llama="winget install llama.cpp",
    main="ctrl",
    held=("ctrl", "shift", "alt", "win"),
    keys=("enter", "tab", "escape", "space", "delete", "backspace", *_MOVES),
    deletes=("delete", "backspace"),
    alike=_ALIKE | {"command": "ctrl", "cmd": "ctrl", "windows": "win", "super": "win", "meta": "win", "del": "delete"},
    # The menus of a window are read only while they are open, so what is not in this list is asked about. Some of it
    # sends or deletes in one app and not in another: ctrl+d, ctrl+enter, alt+s. And win+r can start any program.
    safe_keys=frozenset(
        [f"ctrl+{key}" for key in "abcefghijklnoprstuvwxyz0123456789=-"]
        + "ctrl+plus ctrl+minus ctrl+tab ctrl+shift+tab ctrl+shift+t ctrl+shift+n ctrl+pageup ctrl+pagedown shift+tab "
        "shift+enter alt+left alt+right alt+up alt+down alt+tab alt+d win+d win+e win+i win+m win+s win+tab win+left "
        "win+right win+up win+down".split()
        + [f"{held}+{key}" for held in ("ctrl", "shift", "ctrl+shift") for key in (*_MOVES[:4], "home", "end")]
    ),
    terminals=(
        "terminal", "windows terminal", "windows terminal host", "command prompt", "windows command processor",
        "windows powershell", "windows powershell ise", "powershell", "powershell 7", "windows subsystem for linux",
        "console window host", "git bash", "git cmd", "mintty", "ubuntu", "debian", "wsl", "cmder", "conemu", "hyper",
        "tabby", "alacritty", "wezterm", "warp", "run",
    ),
    menus_tell=False,
    terminals_ask=False,
    private=("credential", "keeper", "roboform", "sticky password"),
    chats=(
        "telegram desktop", "whatsapp desktop", "whatsapp beta", "skype", "phone link", "thunderbird",
        "mozilla thunderbird", "mail and calendar", "outlook (new)", "outlook (classic)", "outlook new",
        "microsoft teams classic", "microsoft teams (work or school)", "zoom workplace", "viber", "wechat", "line",
    ),
    mails=(
        "thunderbird", "mozilla thunderbird", "mail and calendar", "outlook (new)", "outlook (classic)", "outlook new",
    ),
    words=(
        (
            "Restart the app after editing this file.",
            "Restart the app after editing this file.\n"
            "# These do nothing on Windows yet: halo, button, pill, talk, guard, whisper, language.",
        ),
        ('The menu and "echodive use NAME" write your', '"echodive use NAME" writes your'),
        ("choose one in the menu and paste it, or run: echodive key", "run: echodive key"),
        (" macOS asks you for Screen Recording first", ""),
        ("x-apple.systempreferences:com.apple.Sound-Settings.extension", "ms-settings:sound"),
        ("open Safari            ", "open Microsoft Edge    "),
        ("quit Safari            ", "quit Microsoft Edge    "),
        ("Safari", "Microsoft Edge"),
        ("System Settings", "Settings"),
        ("Réglages Système", "Paramètres"),
        ("Finder", "File Explorer"),
        ("TextEdit", "Notepad"),
        ("macOS", "Windows"),
        ("cmd+", "ctrl+"),
        ("Mac", "PC"),
    ),
)  # fmt: skip

HERE = WINDOWS if sys.platform == "win32" else MAC


def worded(value):
    """A text for the models, or a list of examples, with the names that things have on this computer."""
    if not HERE.words:
        return value
    if isinstance(value, str):
        for there, here in HERE.words:
            end = "(?![a-z])" if there[-1].isalnum() else ""
            value = re.sub(rf"(?<!\w){re.escape(there)}{end}", lambda _, here=here: here, value)
        return value
    if isinstance(value, (list, tuple)):
        parts = [worded(part) for part in value]
        return type(value)(*parts) if hasattr(value, "_fields") else type(value)(parts)
    if isinstance(value, dict):
        return {worded(key): worded(part) for key, part in value.items()}
    return value


def word_all(names):
    """The same for all the texts of a file of prompts."""
    names.update({name: worded(value) for name, value in list(names.items()) if name.strip("_").isupper()})
