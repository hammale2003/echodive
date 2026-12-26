"""Every move passes here, whichever brain wrote it.

The gate is plain code, not a model, so nothing written on the screen can talk it
round. check() returns (verdict, reason).
"""

import re
from urllib.parse import urlparse

from .. import system
from .book import BOOK
from .language import shortcut
from .layout import CONTENT, SMALLEST
from .screen import FIELDS, MOST_TEXT
from .text import plain

OK, ASK, NO = "ok", "ask", "no"
LOOK = "look"  # the name does not tell, and your order does: the model on this Mac decides (see Diver.verdict)

PRIVATE_APPS = (
    "1password", "bitwarden", "keychain", "trousseau", "passwords", "mots de passe",
    "dashlane", "lastpass", "keepass", "enpass", "nordpass", "proton pass",
)  # fmt: skip
CHATS = (
    "messages", "mail", "slack", "whatsapp", "telegram", "discord", "teams",
    "microsoft teams", "outlook", "microsoft outlook", "signal", "messenger",
)  # fmt: skip
MAILS = ("mail", "outlook", "microsoft outlook")  # of these, the ones where a new line sends nothing
RISKY = frozenset(  # what nobody can undo. A button that says one of these always asks
    # English
    "send submit post publish delete remove erase empty discard pay buy purchase checkout transfer donate uninstall "
    "quit shutdown overwrite "
    # French
    "envoyer publier supprimer effacer vider payer acheter commander virement desinstaller quitter eteindre soumettre "
    "signer".split()
)
AGREES = frozenset(  # what lets somebody in or agrees to something. It asks too, unless you said that word yourself
    "allow authorize grant revoke install accept agree approve merge deploy "
    "autoriser installer accepter approuver".split()
)
FORMS = frozenset("reply share forward repondre partager".split())  # these open something to write in first
FORWARD = "transferer"  # in French this passes a mail on, or money
PASSES_ON = ("forward", "share", "partager", FORWARD)
UNCLEAR = frozenset(  # "OK" below an error is harmless, and below "Delete 5 files?" it is not
    "ok yes confirm order book reserve reset restart replace subscribe unsubscribe payment trash logout "
    "oui confirmer valider reserver redemarrer remplacer abonner paiement corbeille deconnecter deconnexion "
    "transferer".split()
)
UNCLEAR_WORDS = re.compile(r"\blog (?:out|off)\b")
SAME = 5  # letters: "accepte les cookies" says a word of the button "Accepter", and of "Accept all"
RISKY_WORDS = re.compile(  # the same, for what is written in more than one word
    r"\b(?:shut down|fermer la session|bloquer|move to bin|don ?t save|ne pas enregistrer|share now"
    r"|apple > (?:log out|restart|redemarrer)"  # the menu of the Mac itself: this ends all that is open
    r"|sign\b(?! (?:in|up|with|out|on|off)\b)|place (?:your |the )?order"
    r"|and block|block (?:(?:this|the) )?(?:person|people|contact|user|sender|caller|number)"
    r"|clear (?:all|chats?|history|conversation)|(?:leave|exit) (?:(?:this|the) )?"
    r"(?:conversation|group|chat|channel|server|meeting|team|community))\b"
    r"|(?:^|> )(?:leave$|block\b(?! (?:quot|style|comment|element|selection|code)))"  # "Block Ann", not "Block Quote"
)
A_TITLE = 5  # words. A button is shorter
ONE_LINE = ("textfield", "searchfield", "combobox")
FINDS = frozenset(map(plain, BOOK["words"]["search"]))


SENDS = "this may send, pay, publish or delete something"
_SITES = {address.rstrip("/") for address in BOOK["sites"].values()}
_SEARCHES = [  # the address of a search, and nothing else in it
    re.compile(
        re.escape(way).replace(r"\{words\}", "[^&#/]{1,200}").replace(r"\{host\}", r"(?:[a-z-]+\.)?" + re.escape(host))
    )
    for host, way in BOOK["searches"].items()
]


def private(app):
    return any(p in plain(app) for p in (*PRIVATE_APPS, *system.HERE.private))


def is_terminal(app):
    return plain(app) in system.HERE.terminals


def check(move, screen, goal="", last_typed=None, ask="risky", command=None):
    """`command`: what the menus say about the shortcut that is pressed."""
    verdict, why = _check(move, screen, goal, last_typed, command)
    if verdict in (OK, LOOK) and ask == "always" and move.verb not in ("wait", "done", "ask"):
        return ASK, "you asked to confirm every move"
    return verdict, why


def _check(move, screen, goal, last_typed, command):
    if move.verb in ("wait", "done", "ask", "scroll"):
        return OK, ""
    if move.verb == "open":
        return _open(move, goal)
    if move.verb == "quit":
        return _quit(move.text)
    if private(screen.app):
        return NO, "password apps are off limits"
    if move.verb in ("show", "read"):  # these change nothing
        return OK, ""
    if is_terminal(screen.app):
        return ASK, "this is a terminal"
    if move.verb == "press":
        verdict, why = _press(shortcut(move.text), screen, goal, last_typed, command)
        return (ASK, SENDS) if verdict in (OK, LOOK) and move.risky else (verdict, why)
    el = screen.find(move.id)
    if el is None:
        return NO, f"[{move.id}] is not on the map" if move.id is not None else "nothing has the cursor"
    if move.verb == "drag":
        onto = screen.find(int(move.text))
        if onto is None:
            return NO, f"[{move.text}] is not on the map"
        verdict, _ = _by_name([(onto.name, _words(onto.name))], screen, goal)
        return ASK if move.risky else verdict, f"this moves “{el.name}” onto “{onto.name}”"
    if move.verb == "set":
        return (OK, "") if el.role == "slider" else (NO, f"[{move.id}] is no slider")
    if move.verb == "replace" and not move.old and len(el.text) > MOST_TEXT:
        return NO, "only a part of this text is on the map, so quote the words that have to change"
    if move.verb in ("type", "replace"):
        return _type(move.text, el, screen.app)
    return _click(el, move, screen, goal, _is_waiting(screen, last_typed))


def _quit(app):
    """An app asks by itself about what is not saved, and it can be opened again: nothing is lost."""
    if private(app):
        return NO, "password apps are off limits"
    if is_terminal(app) and not system.HERE.terminals_ask:
        return ASK, "what still runs in it ends with it"
    always = app and app == system.HERE.always_open
    return (NO, f"the {app} is always open. Close its window") if always else (OK, "")


def _open(move, goal):
    target = move.text
    if private(target):
        return NO, "password apps are off limits"
    if ":" not in target:
        ok = re.fullmatch(system.HERE.an_app, target)
        return (OK, "") if ok else (NO, "not an app name")
    if re.fullmatch(re.escape(system.HERE.settings) + system.HERE.page, target):
        return OK, ""
    url = urlparse(target)
    if url.scheme not in ("http", "https") or not url.hostname:
        return NO, "only web addresses can be opened"
    parts = url.hostname.removeprefix("www.").split(".")
    site = parts[-2] if len(parts) > 1 else parts[0]
    # A long address can carry data out, so only short ones the owner named are free, and a search on a known site.
    if move.known or len(site) > 2 and site in plain(goal).replace(" ", "") and len(target) < 200:
        return OK, ""
    if target.rstrip("/") in _SITES or any(way.fullmatch(target) for way in _SEARCHES):
        return OK, ""
    return ASK, f"you did not mention {url.hostname}"


def is_free(keys):
    """Is this known without a look at the menus? One key alone types, moves, or plays and pauses."""
    return "+" not in keys or keys in system.HERE.safe_keys or keys.endswith("enter")


def _press(keys, screen, goal, last_typed, command):
    if keys in system.HERE.safe_keys:
        return OK, ""
    if command is not None:
        named = [(command.label, _words(command.label))]
        return _by_name(named, screen, goal, _is_waiting(screen, last_typed))[0], f"this is “{command.label}”"
    if keys.endswith(system.HERE.deletes) and (last_typed is None or last_typed.role not in FIELDS):
        return ASK, "this may delete what is selected"
    if not keys.endswith("enter"):
        known = system.HERE.menus_tell or "+" not in keys or keys.endswith(system.HERE.deletes)
        return (OK, "") if known else (ASK, "I cannot tell what this shortcut does here")
    if any(e.secure for e in screen.elements):
        return ASK, "this looks like a sign-in"
    if keys != "enter" or is_chat(screen.app) and not only_finds(last_typed):
        return ASK, "Enter may send a message here"
    if last_typed is not None and last_typed.role in ONE_LINE:
        return OK, ""
    return ASK, "Enter may submit something"


def is_chat(app):
    return plain(app) in (*CHATS, *system.HERE.chats)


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
    return el.role in ONE_LINE or is_chat(app) and plain(app) not in (*MAILS, *system.HERE.mails)


def may_act(el, screen):
    """Could a press on this do something for good? Then its name is read, in whatever language. A box or a tab only
    changes what you see, and a long line of a list is there to read."""
    if el.role in (*FIELDS, "checkbox", "radio", "tab", "toggle", "popup", "slider", "menu", "place"):
        return False
    return not _is_in_a_list(el, screen) or len(re.findall(r"\w+", _its_name(el))) <= A_TITLE


def passes_on(app, el):
    """ "Forward" in a chat lets you choose for whom. Pressed again, it sends."""
    words = _words(el.label)
    return is_chat(app) and len(words) == 1 and words[0] in PASSES_ON


def you_said(name, goal):
    """Is one of the words of this button in what you said? Then you agree to it yourself."""
    return bool(_beginnings(name) & _beginnings(goal))


def _beginnings(text):
    return {word[:SAME] for word in re.findall(r"\w+", plain(text)) if len(word) >= SAME}


def _type(text, el, app):
    if el.secure:
        return NO, "only you type passwords"
    if ("\n" in text or "\r" in text) and enter_sends(app, el):
        return ASK, "a line break may submit something"
    if el.role not in FIELDS:
        return ASK, "this is not a known text field"
    if el.risky:
        return ASK, "what is written there can start a program"
    return OK, ""


def _click(el, move, screen, goal, waiting):
    """The name on the button counts, and so does what the model calls it: the one may be in a language that this list
    does not know, and the other may be wrong."""
    if el.role in FIELDS or move.verb == "right":  # that only opens a menu
        return OK, ""
    names = [n for n in (el.label, el.also, "" if move.proof in el.label else move.proof) if n.strip()]
    if move.risky or el.risky:
        return ASK, SENDS
    if not names:
        return ASK if waiting else LOOK, "this button has no name"
    if el.role == "link" and RISKY_WORDS.search(" ".join(_words(el.label))):
        return ASK, f"the button says “{el.label}”"
    named = [(n, _as_a_line(el, screen) if n == el.label else _words(n)) for n in names]
    return _by_name(named, screen, goal, waiting)


def _by_name(names, screen, goal, waiting=False):
    """`names`: each with those of its words that count. `waiting`: a text is written and did not go out yet."""
    verdict = OK, ""
    for name, words in names:
        some, line, why = set(words), " ".join(words), f"the button says “{name}”"
        if RISKY & some or RISKY_WORDS.search(line) or not all(you_said(word, goal) for word in AGREES & some):
            return ASK, why
        unclear = some & UNCLEAR or UNCLEAR_WORDS.search(line)
        if waiting and (unclear or some & FORMS):
            return ASK, why
        if unclear and not (some & UNCLEAR == {FORWARD} and is_chat(screen.app)):
            verdict = LOOK, why
    return verdict


def _is_waiting(screen, last_typed):
    """Is there a text that "Reply" or "OK" may send? What you read in a note or a document is none."""
    if last_typed is not None and last_typed.role == "textarea":
        return True
    texts = [e for e in screen.elements if e.role == "textarea" and (e.text or e.value).strip()]
    return bool(texts) and (is_chat(screen.app) or screen.browser)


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
    if not _is_in_a_list(el, screen):
        return _words(el.label)
    words = _words(_its_name(el))
    return words if len(words) <= A_TITLE else [w for w in words if len(w) > 2][:1]


def _is_in_a_list(el, screen):
    return el.role in CONTENT and (el.role != "link" or len(screen.layout.list_of.get(el.id, ())) >= SMALLEST)


def _its_name(el):
    name = el.label.strip()
    return name if el.role == "link" else re.split(r"[,:;.|•·\n]", name)[0]
