"""Sonar: turns the front window of a PC into a numbered text map.

Windows describes a window as a tree of nodes (see uia.py). What becomes of them is plain Python."""

import re
import time
from dataclasses import dataclass, replace

from ..core.layout import FIELDS, inside
from ..core.screen import CLOSE_WINDOW, Element, Screen
from ..core.text import clean
from ..core.words import number
from . import api, apps, uia
from .keys import told

ROLES = {
    "Button": "button", "SplitButton": "button", "CheckBox": "checkbox", "RadioButton": "radio", "TabItem": "radio",
    "ComboBox": "combobox", "Edit": "textfield", "Spinner": "textfield", "Document": "textarea", "Hyperlink": "link",
    "Slider": "slider", "ListItem": "row", "TreeItem": "row", "DataItem": "row", "MenuItem": "menuitem",
}  # fmt: skip
ROWS = ("ListItem", "TreeItem", "DataItem")
MAYBE = ("Group", "Image", "Custom", "Pane", "Text", "HeaderItem")  # some apps make their rows and buttons of these
DRAWN = ("Text", "Image", "Group", "Pane", "Custom")  # what a button is made of
HOLDERS = ("List", "Tree", "Table", "DataGrid", "Tab", "ToolBar", "AppBar", "Menu", "MenuBar", "Document")
SKIPPED = ("ScrollBar", "Thumb", "Separator", "ToolTip")
WHOLE = ("Button", "Hyperlink", "CheckBox", "RadioButton", "Edit", "Slider")  # what is in them is their own label
WEB = ("Chrome", "Gecko")  # what draws a page, in a browser and in many apps that are made of one
ASKS = ("dialog", "alertdialog")  # what a box is there that asks something
DIALOG = "#32770"  # a question or a small window of Windows itself
OF_THE_WINDOW = {
    "Close": CLOSE_WINDOW, "Minimize": "minimize window", "Minimize-Restore": "minimize window",
    "Maximize": "maximize window", "Maximize-Restore": "maximize window",
}  # fmt: skip
IN_THE_CORNER = ("Close", "Maximize", "Minimize")  # of a window that draws these buttons itself, from the right
MAX_ELEMENTS, MAX_TEXTS, MAX_NODES = 160, 60, 2500
MAX_SECONDS = 1.2  # for all questions about single things of a window
MOST_READ, READ_SECONDS = 12000, 2.0  # characters of a page that is read as a whole, and how long that may take
LABELLED = ("Edit", "Spinner", "ComboBox", "CheckBox", "RadioButton", "Slider")  # what has its name beside it
WAKES_UP = 3.0  # seconds that a browser may need to describe a page, the first time that somebody asks
SHOWS_ITS_NAME = 4.0  # and that an app of the Store may only show its name when it starts
OPENS = 0.3  # and that a menu may be empty
NEAR = 12  # pixels, from the edge of a window to its close button
A_LINE = 70  # pixels: a field that is higher than this has room for more than one
A_PROGRAMS_NAME = re.compile(r"[A-Z]\w*(\.[A-Z]\w*){2,}|[A-Z]\w*(View|Tree|List|Tab)\w*Item")
OF_A_PROGRAM = ("XAML", "WPF", "WinForm")  # where a thing without a name is called like that
HUMPS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
AN_ADDRESS = re.compile(r"[a-z][a-z-]+:")
SO_MUCH_MEMORY = re.compile(r"\s+[-–]\s[^-–]*[-–]\s*\d[\d.,\s]*[KMG]\w{1,2}$")  # what Edge adds to the name of a tab


@dataclass
class Around:
    """What holds a node: the frame it can be seen in, and the list or bar it belongs to."""

    frame: tuple | None = None
    group: str = ""
    home: int = 0
    in_item: bool = False  # inside something that can be pressed as a whole
    row: str = ""  # the name of the line of a list that it is in
    web: bool = False  # on a page
    bar: bool = False  # in the menu bar of the window
    dialog: bool = False
    above: bool = False  # in a menu or a list that hangs above the window
    called: str = ""  # how the box is called that a field is a part of
    part: str = ""  # the part of the window that it is in, when that one has a name


class Sonar:
    def __init__(self):
        self.silent = set()  # windows that had their time and still said nothing

    def look(self):
        window = api.front()
        if window is None:
            return Screen("Desktop")
        name = apps.name_of(window)
        if apps.is_private(window, name):  # decided before anything is read
            return Screen(name, window.pid, hidden=True, window=window)
        screen = Screen(name, window.pid, clean(window.title, 100), bounds=window.box, window=window)
        screen.browser = apps.is_browser(window.pid)
        roots = [(self._read(over, True), Around(dialog=over.kind == DIALOG, above=True)) for over in api.above(window)]
        root = self._read(window)
        roots.append((root, Around(window.box, dialog=window.kind == DIALOG)))
        fill(screen, [(root, around) for root, around in roots if root], api.is_large(window.id), api.scale(window.id))
        if _is_run(window, root):
            screen.app = apps.RUN
        elif name == apps.START or apps.is_of_windows(window):
            lists = {e.home for e in screen.elements if e.role == "row"}
            for e in screen.elements:
                e.risky = _starts_programs(e, name, lists)
        if not api.may_touch(window.pid):
            screen.texts.insert(0, "This app runs as administrator. Windows lets no other program touch it.")
        return screen

    def _read(self, window, menu=False):
        """All that can be seen in it. A browser only describes a page when somebody asks, and then needs a moment.
        A `menu` above it has no page, so there only the first entry is waited for."""
        root, start = _seen_in(window), time.monotonic()
        while root and (most := _may_take(root, window, menu)):
            if window.id in self.silent or time.monotonic() - start >= most:
                self.silent.add(window.id)  # nobody waits for it again, until it says something
                return root
            time.sleep(0.1)
            root = _seen_in(window) or root
        self.silent.discard(window.id)
        return root

    def read(self, screen):
        """All the text of the window, also what is scrolled away: a long mail, a page, a document."""
        root = _seen_in(screen.window) if screen.window else None
        page = _page_of(root) if root else None
        if root and not (page and page.toolkit == "Chrome" and uia.text(page, 9)):  # that gives all of it at once
            root = _seen_in(screen.window, everything=True) or root
        ahead, seen, parts, end = [root] if root else [], 0, [], time.monotonic() + READ_SECONDS
        while ahead and seen < MAX_NODES and sum(map(len, parts)) < MOST_READ and time.monotonic() < end:
            node, seen = ahead.pop(), seen + 1
            if node.secret or node.kind in SKIPPED or node.kind == "TitleBar":
                continue
            if node.kind in ROWS and node.toolkit == "DirectUI":  # a file, with its date and its size
                text, whole = " | ".join(clean(part.value, 120) for part in node.parts if part.kind == "Edit"), True
            else:  # Firefox gives a page without its new lines, so there it is read piece by piece
                whole = node.kind in ("Document", "Edit") and node.toolkit != "Gecko"
                text = uia.text(node, MOST_READ) if whole else node.name if node.kind == "Text" else ""
            if text.strip():
                parts.append(text.strip())
            if not (whole and text.strip()):
                ahead.extend(reversed(node.parts))
        return re.sub(r"[ \t]*\n\s*\n\s*", "\n\n", "\n".join(parts))[:MOST_READ]


def _is_run(window, root):
    """The small window that starts any program is called "Run", or "Ausführen". Its field has the same number."""
    return window.kind == DIALOG and bool(root) and any(part.id == apps.STARTS_ANYTHING for part in root.parts)


def _starts_programs(el, app, lists):
    """What you write into the Start menu or into the address of a folder can start any program. "Shut down" is in the
    Start menu too. But the new name of a file, which is in the list of the files, starts nothing, and neither does a
    field to search in: that one shows its name inside."""
    if app == apps.START:
        return el.role in (*FIELDS, "menuitem")
    return el.role in FIELDS and el.home not in lists - {0} and not any(part.kind == "Text" for part in el.ref.parts)


def _may_take(root, window, menu=False):
    """For how many seconds it may still say nothing. 0 when it says what is in it."""
    if menu:
        return 0 if root.parts else OPENS
    if window.kind == api.FRAME:  # Windows draws that around an app of the Store, which comes a moment later
        return 0 if any(part.parts for part in root.parts if part.id != "TitleBar") else SHOWS_ITS_NAME
    if page := _page_of(root):
        return 0 if page.parts else WAKES_UP
    if any(node.aria in ASKS for node in _all_in(root)):
        return 0  # behind its question, Chrome does not tell the page
    return WAKES_UP if api.has_a_page(window.id) else 0


def _all_in(root):
    """It and all that it holds, the outer things first."""
    queue, seen = [root], 0
    while seen < len(queue) and seen < MAX_NODES:
        yield queue[seen]
        queue.extend(queue[seen].parts)
        seen += 1


def _seen_in(window, everything=False):
    """What is in a window, without the tabs behind the one that you see. Firefox tells what is in those too. The one
    that you have just left even counts as seen for a third of a second, at the same place as the new one, but the
    window already has the name of the page in front."""
    root = uia.window(window.id, everything=everything)
    pages, ahead = [], [root] if root and window.kind == api.FIREFOX else []
    for node in ahead:
        pages.extend((node, part) for part in node.parts if part.kind == "Document")
        ahead.extend(part for part in node.parts if part.kind != "Document")
    named = [page for _, page in pages if not page.hidden and window.title.startswith(page.name)]
    front = max(named, key=lambda page: len(page.name), default=None)
    for around, page in pages:
        if page.hidden or front and page.name != front.name and page.box == front.box:
            around.inside = [part for part in around.parts if part is not page]
    return root


def _page_of(root):
    """The page that a window shows, or None."""
    return next((node for node in _all_in(root) if node.toolkit in WEB and node.kind == "Document"), None)


def fill(screen, roots, large=False, scale=1.0):
    """Put on the map what is in these nodes. `large`: the window fills the screen. `scale`: how much bigger than
    usual this screen shows everything."""
    walk, menus = _Walk(screen, large, scale), []
    with uia.for_at_most(MAX_SECONDS):
        for root, around in roots:
            before = len(screen.elements)
            walk.through(root, around)
            names = {(e.role, e.label) for e in screen.elements[before:]}
            if around.above and names and any(names <= others for others in menus):
                del screen.elements[before:]  # Windows 11 draws the menu of a right click twice, one above the other
            elif around.above:
                menus.append(names)
    walk.tidy()


class _Walk:
    def __init__(self, screen, large, scale):
        self.screen, self.large, self.scale = screen, large, scale
        self.homes, self.known, self.rows = 0, set(), {}  # {a text: the name of the line that it is in}
        self.at_the_top = []  # buttons at the upper edge of the window, which are on no page
        self.parts = {}  # {the number of an element: the part of the window that it is in}

    def through(self, root, around):
        queue, seen = [(root, around)], 0
        while seen < len(queue) and seen < MAX_NODES:
            node, around = queue[seen]
            seen += 1
            if node.kind in SKIPPED or node.kind == "MenuBar" and node.id == "SystemMenuBar":
                continue
            box = node.box if node.box[2] and node.box[3] else None
            if box:
                box = shown(box, around.frame)
                if box is None:
                    continue
            item, name = self._add(node, box, around)
            if node.kind in WHOLE or node.kind == "MenuItem" and node.opened != uia.UNFOLDED:
                continue
            if node.kind == "ComboBox" and node.opened != uia.UNFOLDED and not _field_of(node):
                continue  # what is chosen in it is its value
            if node.kind == "Document" and self._writes(node, around):
                continue
            inner = self._inner(node, box, around, item, name)
            parts = node.parts
            if node.kind == "SplitButton":  # its text is its label, and beside that there may be an arrow
                files = node.toolkit == "DirectUI"  # the head of a list of files, where the arrow has no name
                parts = [part for part in parts if part.kind in ("Button", "MenuItem") and not files]
            queue.extend((part, inner) for part in parts)

    def _inner(self, node, box, around, item, name):
        page = is_page(node)
        frame = box if box and ("Scroll" in node.can or page) else around.frame
        inner = replace(around, frame=frame, in_item=item or around.in_item, called="")
        if node.kind == "ComboBox":
            inner.called = clean(node.name, 80)
        if page:
            inner.web, inner.in_item = True, False
        if node.kind in ROWS:
            inner.row = name
        if node.kind == "Group" and node.name and not inner.web:
            inner.part = clean(node.name, 60)
        if node.kind in HOLDERS:
            self.homes += 1
            inner.group, inner.home = clean(node.name, 40), self.homes
        if node.kind in ("MenuBar", "Menu", "MenuItem"):
            inner.bar = node.kind == "MenuBar"
        return inner

    def _writes(self, node, around):
        """Is this document a place to write in? A page is not, but a mail that you write in one is."""
        return node.kind == "Document" and (not is_page(node) or node.focused) and uia.can_write(node)

    def _add(self, node, box, around):
        """Put it on the map. Returns whether it can be pressed as a whole, and its name."""
        screen, role = self.screen, self._role(node, around)
        if node.kind == "Text" or node.kind == "Edit" and role is None and not around.row:
            self._add_text(clean(node.value, 120) if node.kind == "Edit" else clean(node.name, 120), box, around)
        if is_page(node) and screen.browser and not screen.page:  # the outer one comes first
            screen.page = node.value
        if role is None or not box or not node.enabled:
            return False, ""
        label = "" if around.web or role != "button" else self._of_the_window(node)
        label = label or name_of(node, role) or (around.called if role in FIELDS else "")
        if not label and role in ("row", "item", "menuitem", "menu") or (role, label, box) in self.known:
            return False, label
        if len(screen.elements) >= MAX_ELEMENTS:
            return False, label
        self.known.add((role, label, box))
        written = uia.written(node) if role in FIELDS else ""
        el = Element(
            len(screen.elements) + 1, role, label, "" if node.secret else state_of(role, node, written), node.secret,
            box, node, node.value if role == "link" and AN_ADDRESS.match(node.value) else "",
            around.group, around.home, around.frame,
        )  # fmt: skip
        el.text, el.cursor, el.keys = written, node.focused, self._keys(node, role, around)
        if role == "slider":
            el.limits = (node.low, node.high) if node.low < node.high else None
            el.told = clean(node.value, 60) if not re.fullmatch(r"[\d.,\s]*", node.value) else ""
        screen.elements.append(el)
        self.parts[id(el)] = around.part
        high = screen.bounds and box[1] - screen.bounds[1] <= NEAR * self.scale
        if role == "button" and high and not around.web and not around.above:
            self.at_the_top.append(el)
        return role == "item" or node.toolkit in WEB and "Invoke" in node.can, label

    def _add_text(self, text, box, around):
        if text and len(self.screen.texts) < MAX_TEXTS:
            self.screen.texts.append(text)
            self.rows.setdefault(text, around.row)
            if box:
                self.screen.spots.setdefault(text, box)

    def _role(self, node, around):
        """What it is for Echodive, or None when there is nothing to do with it."""
        kind, can = node.kind, node.can
        if kind == "MenuItem":
            return "menu" if around.bar else "menuitem"
        if kind == "Button":
            return "checkbox" if "Toggle" in can and "Invoke" not in can else "button"
        if kind in ROWS:
            return "row" if can & {"Invoke", "SelectionItem", "ExpandCollapse", "Toggle"} else None
        if kind == "ComboBox":  # the field in it is what you write in
            return None if _field_of(node) else "combobox" if "Value" in can and not node.fixed else "popup"
        if kind == "Document":
            return "textarea" if self._writes(node, around) else None
        if kind in ("Edit", "Spinner"):
            if around.row or not node.secret and not uia.can_write(node):
                return None  # in a list of files, each of their columns is a field
            if node.aria == "searchbox":
                return "searchfield"
            return "textarea" if self._has_lines(node) else "textfield"
        if kind in MAYBE and "Invoke" in can and not around.in_item and (around.web or node.toolkit != "Gecko"):
            return None if _is_label(node) else "item"
        return ROLES.get(kind)

    def _has_lines(self, node):
        if node.toolkit == "Chrome":
            return "multiline=true" in node.more
        if node.window and node.toolkit in ("Win32", "WinForm"):
            return api.has_lines(node.window)
        lines = {part.box[1] for part in node.parts if part.kind == "Text"}  # Firefox does not say it
        blocks = any(part.kind != "Text" for part in node.parts)  # a letter in a page, and no field of a form
        return blocks or "\n" in uia.flat(node.value) or len(lines) > 1 or node.box[3] > A_LINE * self.scale

    def _of_the_window(self, node):
        """The buttons that every window has. Windows gives them a name for programs, which is no word of yours."""
        name = OF_THE_WINDOW.get(node.id, "")
        return "restore window" if self.large and name == "maximize window" else name

    def _name_the_corner(self):
        """A browser draws these buttons itself, without that name. They stand side by side in the top right corner,
        and one alone may be anything."""
        named = any(e.label in OF_THE_WINDOW.values() for e in self.at_the_top)
        x, _, w, _ = self.screen.bounds or (0, 0, 0, 0)
        there, found, edge, gap = [e for e in self.at_the_top if not (named and e.label)], [], x + w, NEAR * self.scale
        while beside := [e for e in there if -2 <= edge - e.rect[0] - e.rect[2] <= gap and e.id not in found]:
            edge, gap = beside[0].rect[0], 2
            found.append(beside[0].id)
        found = [next(e for e in there if e.id == id) for id in found]
        found = [e for e in found if all(abs(a - b) <= 2 for a, b in zip(e.rect[1:], found[0].rect[1:], strict=True))]
        if len(found) < 2:
            return
        if named:  # Firefox draws them once more
            gone = {e.id for e in found}
            self.screen.elements[:] = [e for e in self.screen.elements if e.id not in gone]
            return
        for e, id in zip(found, IN_THE_CORNER, strict=False):
            e.label = self._of_the_window(uia.Node(id=id))
        found[0].keys = f"{found[0].keys} alt+f4".strip()

    @staticmethod
    def _keys(node, role, around):
        """The shortcuts that press it. The gate has to know that Alt+N in a question means "Don't save"."""
        letter = re.split(r"[+,\s]+", node.letter.strip().lower())[-1]
        letter = letter if len(letter) == 1 else ""
        keys = [told(node.keys), f"alt+{letter}" if letter else ""]
        if letter and (role == "menuitem" or around.dialog):
            keys.append(letter)
        if role in ("button", "link", "menuitem") and node.focused:
            keys += ["enter", "space"]
        elif role == "button" and around.dialog and uia.is_default(node):
            keys.append("enter")
        if node.id == "Close" and not around.web:
            keys.append("alt+f4")
        return " ".join(dict.fromkeys(key for key in keys if key))

    def _tell_apart(self):
        """In the settings there is an "Add device" for what you hear and another one for the microphone."""
        same = {}
        for e in self.screen.elements:
            same.setdefault((e.role, e.label), []).append(e)
        for alike in same.values():
            parts = [self.parts.get(id(e), "") for e in alike]
            if len(alike) > 1 and len(set(parts)) == len(parts):
                for e, part in zip(alike, parts, strict=True):
                    e.label = f"{e.label}, {part}" if part and part != e.label else e.label

    def tidy(self):
        """What can only be known at the end. Many texts say again what a field or a line of a list is called."""
        self._name_the_corner()
        self._tell_apart()
        screen = self.screen
        for number_, e in enumerate(screen.elements, 1):
            e.id = number_
        names = {e.label for e in screen.elements}
        texts = [text for text in dict.fromkeys(screen.texts) if not {text, text.strip(" :*")} & names]
        screen.texts = [text for text in texts if text not in self.rows[text]]
        screen.spots = {text: screen.spots[text] for text in screen.texts if text in screen.spots}


def _is_label(node):
    """Is it only the words beside a field or a box? Firefox lets you press those too."""
    label = name_of(node, "item")
    return any(
        part.kind in LABELLED and part.name.strip() and label.startswith(part.name.strip()) for part in node.parts
    )


def _field_of(node):
    """The place to write in a box with a list, such as the one for the font."""
    return next((part for part in node.parts if part.kind == "Edit" and uia.can_write(part)), None)


def is_page(node):
    """Is it a page of the web, or what an app makes of one?"""
    return node.toolkit in WEB and (node.kind == "Document" or node.kind == "Pane" and bool(node.value))


def shown(box, frame):
    """The part of a box that you can see, or None when it is scrolled away."""
    if not box or not frame:
        return box
    left, top = max(box[0], frame[0]), max(box[1], frame[1])
    right, bottom = min(box[0] + box[2], frame[0] + frame[2]), min(box[1] + box[3], frame[1] + frame[3])
    return (left, top, right - left, bottom - top) if right - left > 3 and bottom - top > 3 else None


def state_of(role, node, written=""):
    if role in ("checkbox", "radio", "menuitem"):
        if "Toggle" in node.can:
            return "on" if node.toggled else "off"
        return ("on" if node.chosen else "off") if role == "radio" and "SelectionItem" in node.can else ""
    if role == "row":
        return "selected" if node.chosen else ""
    if role == "slider":
        return number(node.at) if node.low < node.high else clean(node.value, 80)
    if role == "popup":
        inner = next((part.name for part in node.parts if part.kind in ("Text", "ListItem") and part.name), "")
        return clean(node.value or inner, 80)
    return clean(written, 80) if role in FIELDS else ""


def name_of(node, role=""):
    """The label, or the text inside for what has none, or how its own program calls it."""
    name = clean(SO_MUCH_MEMORY.sub("", node.name) if role == "radio" else node.name, 80)
    forgotten = node.toolkit in OF_A_PROGRAM and A_PROGRAMS_NAME.fullmatch(name)
    if text := "" if forgotten else name or clean(node.help, 80):
        return text
    if node.kind == "Text":
        return ""
    if node.kind != "Edit" and (text := _written_in(node, role)):
        return text
    parts = HUMPS.findall(node.id) if re.fullmatch(r"[A-Za-z]+", node.id) else []
    return " ".join(parts) if len(parts) > 1 and role not in ("item", "row") else name


def _written_in(node, role):
    """The words in a button or a line of a list. What holds other things to press is no button itself."""
    words, queue = [], list(node.parts)[:8]
    for _ in range(16):
        if not queue:
            break
        part = queue.pop(0)
        if part.kind not in DRAWN and role == "item":
            return ""
        if part.kind in ("Text", "Image") and (text := clean(part.name, 60)):
            words.append(text)
        queue.extend(part.parts[:4])
    return " ".join(dict.fromkeys(words))[:80]


def under(el, screen, box):
    """A point of the box where a click really reaches this element, or None when all of it is covered. A row can be
    half behind a bar of its own app, and then its middle is something else."""
    x, y, w, h = box
    for right, down in ((0.5, 0.5), (0.25, 0.5), (0.75, 0.5), (0.5, 0.2), (0.5, 0.8)):
        at = x + w * right, y + h * down
        window = api.window_at(*at)
        if window is None or window != screen.window.id and api.owner_of(window) != screen.pid:
            continue
        found = uia.thing_at(*at) if el.ref is not None else None
        if found is None or _belongs(found, el.ref, box):
            return at
    return None


def _belongs(found, ref, box):
    """Is the thing under the mouse this element, a part of it, or what holds it?"""
    return inside(found.box, box) or uia.same(found, ref) or uia.holds(ref, found) or uia.holds(found, ref)
