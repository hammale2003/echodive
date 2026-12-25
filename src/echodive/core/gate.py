"""Every move passes here, whichever brain wrote it.

The gate is plain code, not a model, so nothing written on the screen can talk it
round. check() returns (verdict, reason).
"""

import re
from urllib.parse import urlparse

from .book import BOOK
from .layout import CONTENT, SMALLEST
from .screen import FIELDS, MOST_TEXT
from .text import plain

OK, ASK, NO = "ok", "ask", "no"

PRIVATE_APPS = (
    "1password", "bitwarden", "keychain", "trousseau", "passwords", "mots de passe",
    "dashlane", "lastpass", "keepass", "enpass", "nordpass", "proton pass",
)  # fmt: skip
TERMINALS = ("terminal", "iterm2", "iterm", "warp", "ghostty", "kitty", "alacritty", "wezterm")
CHATS = (
    "messages", "mail", "slack", "whatsapp", "telegram", "discord", "teams",
    "microsoft teams", "outlook", "microsoft outlook", "signal", "messenger",
)  # fmt: skip
MAILS = ("mail", "outlook", "microsoft outlook")  # of these, the ones where a new line sends nothing
RISKY = frozenset(
    # English
    "send submit post publish share reply forward delete remove erase trash empty discard reset "
    "pay payment buy purchase order checkout subscribe transfer donate confirm ok yes accept agree "
    "allow authorize install uninstall quit restart shutdown logout sign unsubscribe book merge "
    "deploy approve overwrite replace grant revoke "
    # French
    "envoyer publier partager repondre transferer supprimer effacer corbeille vider payer paiement "
    "acheter commander abonner virement confirmer oui accepter autoriser installer desinstaller "
    "quitter redemarrer eteindre deconnecter deconnexion valider reserver remplacer soumettre".split()
)
RISKY_WORDS = re.compile(  # the same, for what is written in more than one word
    r"\b(?:shut down|log (?:out|off)|close all|fermer (?:la session|tout|tous|toutes)|tout fermer|bloquer|move to bin"
    r"|and block|block (?:(?:this|the) )?(?:person|people|contact|user|sender|caller|number)"
    r"|clear (?:all|chats?|history|conversation)|(?:leave|exit) (?:(?:this|the) )?"
    r"(?:conversation|group|chat|channel|server|meeting|team|community))\b"
    r"|(?:^|> )(?:leave$|block\b(?! (?:quot|style|comment|element|selection|code)))"  # "Block Ann", not "Block Quote"
)
A_TITLE = 5  # words. A button is shorter
SAFE_KEYS = frozenset(
    "tab shift+tab escape esc up down left right pageup pagedown home end cmd+t cmd+n cmd+f cmd+l "
    "cmd+a cmd+c cmd+z cmd+r cmd+g cmd+[ cmd+] cmd+tab cmd+space cmd+up cmd+down cmd+left cmd+right".split()
)
ENTER = {"enter", "return"}
ONE_LINE = ("textfield", "searchfield", "combobox")
FINDS = frozenset(map(plain, BOOK["words"]["search"]))


SENDS = "this may send, pay, publish or delete something"
SETTINGS = "x-apple.systempreferences:"  # the address of a page of the settings. To open one changes nothing


def private(app):
    return any(p in plain(app) for p in PRIVATE_APPS)


def check(move, screen, goal="", last_typed=None, ask="risky"):
    verdict, why = _check(move, screen, goal, last_typed)
    if verdict == OK and ask == "always" and move.verb not in ("wait", "done", "ask"):
        return ASK, "you asked to confirm every move"
    return verdict, why


def _check(move, screen, goal, last_typed):
    if move.verb in ("wait", "done", "ask", "scroll"):
        return OK, ""
    if move.verb == "open":
        return _open(move, goal)
    if private(screen.app):
        return NO, "password apps are off limits"
    if move.verb in ("show", "read"):  # these change nothing
        return OK, ""
    if plain(screen.app) in TERMINALS:
        return ASK, "this is a terminal"
    if move.verb == "press":
        verdict, why = _press(move.text, screen, last_typed)
        return (ASK, SENDS) if verdict == OK and move.risky else (verdict, why)
    el = screen.find(move.id)
    if el is None:
        return NO, f"[{move.id}] is not on the map" if move.id is not None else "nothing has the cursor"
    if move.verb == "drag":
        onto = screen.find(int(move.text))
        if onto is None:
            return NO, f"[{move.text}] is not on the map"
        return ASK, f"this moves “{el.name}” onto “{onto.name}”"
    if move.verb == "set":
        return (OK, "") if el.role == "slider" else (NO, f"[{move.id}] is no slider")
    if move.verb == "replace" and not move.old and len(el.text) > MOST_TEXT:
        return NO, "only a part of this text is on the map, so quote the words that have to change"
    return _type(move.text, el, screen.app) if move.verb in ("type", "replace") else _click(el, move, screen)


def _open(move, goal):
    target = move.text
    if private(target):
        return NO, "password apps are off limits"
    if ":" not in target:
        ok = re.fullmatch(r"\w[\w .+-]*", target)
        return (OK, "") if ok else (NO, "not an app name")
    if re.fullmatch(re.escape(SETTINGS) + r"[\w.-]+(\?[\w-]+)?", target):
        return OK, ""
    url = urlparse(target)
    if url.scheme not in ("http", "https") or not url.hostname:
        return NO, "only web addresses can be opened"
    parts = url.hostname.removeprefix("www.").split(".")
    site = parts[-2] if len(parts) > 1 else parts[0]
    # A long address can carry data out, so only short ones the owner named are free.
    if move.known or len(site) > 2 and site in plain(goal).replace(" ", "") and len(target) < 200:
        return OK, ""
    return ASK, f"you did not mention {url.hostname}"


def _press(keys, screen, last_typed):
    if keys in SAFE_KEYS:
        return OK, ""
    if keys not in ENTER:
        return ASK, "this shortcut can change things"
    if any(e.secure for e in screen.elements):
        return ASK, "this looks like a sign-in"
    if is_chat(screen.app) and not only_finds(last_typed):
        return ASK, "Enter may send a message here"
    if last_typed is not None and last_typed.role in ONE_LINE:
        return OK, ""
    return ASK, "Enter may submit something"


def is_chat(app):
    return plain(app) in CHATS


def finds(el):
    """Is it a field to search in? There, Enter sends nothing, and new words take the place of the old ones."""
    if el is None or el.role not in ONE_LINE:
        return False
    return el.role == "searchfield" or bool(FINDS & set(re.findall(r"\w+", plain(el.label))))


def only_finds(el):
    """The same, where a mistake would send something: "Message to #search-team" is no field to search in."""
    first = re.findall(r"\w+", plain(el.label))[:1] if el else []
    return finds(el) and (el.role == "searchfield" or bool(FINDS & set(first)))


def joins(app, el, there, text):
    """A field of one line holds one thing, so new words take the place of the old ones: "set the amount to 50". But
    the addresses of a mail are a list, and a longer text goes on. Returns what has to be typed behind what is `there`,
    or None when it is replaced."""
    if el.role not in ONE_LINE:
        return text
    ended = there.rstrip()[-1:] in (",", ";")
    if not (ended or is_chat(app) and "@" in there and "@" in text):
        return None
    return text if ended or text.lstrip()[:1] in (",", ";") else ", " + text


def enter_sends(app, el):
    """May a new line inside a text send it? In a chat and in a field of one line it may. In a mail, a note or a
    document it does not, and in a page it is typed in a way that never does (see new_line in hands.py)."""
    return el.role in ONE_LINE or is_chat(app) and plain(app) not in MAILS


def _type(text, el, app):
    if el.secure:
        return NO, "only you type passwords"
    if ("\n" in text or "\r" in text) and enter_sends(app, el):
        return ASK, "a line break may submit something"
    if el.role not in FIELDS:
        return ASK, "this is not a known text field"
    return OK, ""


def _click(el, move, screen):
    """The name on the button counts, and so does what the model calls it: the one may be in a language that this list
    does not know, and the other may be wrong."""
    if not el.label.strip():
        return ASK, "this button has no name"
    if el.role in FIELDS:
        return OK, ""
    for name in (el.label, el.also, "" if move.proof in el.label else move.proof):
        words = _words(name)
        some = _as_a_line(el, screen) if name == el.label else words
        if RISKY & set(some) or RISKY_WORDS.search(" ".join(words if some is words or el.role == "link" else some)):
            return ASK, f"the button says “{name}”"
    return (ASK, SENDS) if move.risky or el.risky else (OK, "")


def sounds_risky(said):
    """The same for your own words, when they are about something that has no name on the screen."""
    words = _words(said)
    return bool(RISKY & set(words) or RISKY_WORDS.search(" ".join(words)))


def _words(name):
    return re.findall(r"[a-z]+|>", plain(name))  # ">" stands between a menu and its commands


def _as_a_line(el, screen):
    """What may be a command in the name of this. In a list there are things to read: "Karim, ok" is no OK button, and
    neither is "How to delete a page in five minutes" between other films. So of a line only its name counts, without
    what comes after it, and of a long title only how it begins: "Delete account" and "Buy this lamp and get it
    today" stay buttons. A link that is in no list, such as "Click here to confirm", is one too."""
    if el.role not in CONTENT or el.role == "link" and len(screen.layout.list_of.get(el.id, ())) < SMALLEST:
        return _words(el.label)
    name = el.label.strip()
    words = _words(name if el.role == "link" else re.split(r"[,:;.|•·\n]", name)[0])
    return words if len(words) <= A_TITLE else [w for w in words if len(w) > 2][:1]
