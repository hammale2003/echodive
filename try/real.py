"""The hands of Echodive in real programs of Windows. One part for each machine, and everything is printed."""

import faulthandler
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from echodive.config import defaults
from echodive.core import gate
from echodive.core.language import Move
from echodive.core.screen import Element
from echodive.win import api, apps, uia
from echodive.win.hands import WinHands

api.in_pixels()
SHOTS = Path("shots")
SHOTS.mkdir(exist_ok=True)
BAD, START = [], time.monotonic()
hands = WinHands(defaults() | {"mode": "act"})


def good(ok, what, more=""):
    print(f"{'PASS' if ok else 'FAIL'}  {what}{f'   {more!r}' if more != '' else ''}", flush=True)
    if not ok:
        BAD.append(what)
    return ok


def tree(node, deep=0, most=9):
    """All that Windows says about it, one line for each thing."""
    can = ",".join(sorted(node.can))
    print(f"{'  ' * deep}{node.kind} {node.name[:60]!r} {node.box} id={node.id[:40]!r} {node.toolkit} aria={node.aria!r} "
          f"value={node.value[:60]!r} fixed={node.fixed} more={node.more[:90]!r} {can}")
    for inner in node.parts if deep < most else ():
        tree(inner, deep + 1, most)


def part(name):
    print(f"\n===== {name} (at {time.monotonic() - START:.1f} s)", flush=True)


def shot(name):
    from PIL import ImageGrab

    ImageGrab.grab(all_screens=True).save(SHOTS / f"{name}.png")


def see(what, show=True):
    start = time.perf_counter()
    screen = hands.look()
    took = (time.perf_counter() - start) * 1000
    kind = screen.window and (screen.window.kind, screen.window.title, screen.window.box)
    print(f"\n--- {what}: {screen.app!r}, {len(screen.elements)} things in {took:.0f} ms, {kind}")
    if show:
        print(screen.render(lists=True, places=True))
        print("KEYS", {e.label or e.role: e.keys for e in screen.elements if e.keys})
        print("RISKY", [f"{e.role} {e.label}" for e in screen.elements if e.risky])
        print("GATE", {f"{e.role} {e.label}": gate.check(Move("click", e.id), screen)[1]
                       for e in screen.elements if gate.check(Move("click", e.id), screen)[0] != gate.OK})  # fmt: skip
    sys.stdout.flush()
    return screen


def find(screen, label=None, role=None, most=None):
    fits = [e for e in screen.elements if (label is None or e.label == label) and (role is None or e.role == role)]
    if not fits and label:
        fits = [e for e in screen.elements if label in e.label and (role is None or e.role == role)]
    return max(fits, key=lambda e: e.rect[2] * e.rect[3], default=None) if most else next(iter(fits), None)


SHOWN = set()


def missing(name):
    """It is not on the map: show what is there instead, once, and go on."""
    if name not in SHOWN:
        SHOWN.add(name)
        screen = see(f"!!! {name} is not on the map")
        windows("then")
        why(screen.window.id)
        if screen.window and (root := uia.window(screen.window.id)):
            tree(root, 1, 14)
        shot(f"missing-{re.sub(r'[^a-z]', '', name.lower())}")
    return Element(0, "none", "")


def why(id):
    """Which part of a window cannot be read, and what Windows says about it."""
    com = uia._com()
    for name, wanted in (("what is seen", com.seen), ("all", com.all), ("only itself", com.one)):
        try:
            com.asks.ElementFromHandleBuildCache(id, wanted)
            print(f"  {name}: can be read")
        except com.errors as e:
            print(f"  {name}: {e!r}"[:200])

    def down(el, deep):
        walk, part = com.asks.CreateTreeWalker(com.seen.TreeFilter), None
        try:
            part = walk.GetFirstChildElementBuildCache(el, com.one)
        except com.errors as e:
            print("  " * deep, "its first part:", repr(e)[:150])
        while part:
            node = uia._node(part)
            start = time.perf_counter()
            try:
                part.BuildUpdatedCache(com.seen)
            except com.errors as e:
                took = (time.perf_counter() - start) * 1000
                print("  " * deep, f"{node.kind} {node.name[:40]!r} {node.box} {node.toolkit} id={node.id!r} pid={node.pid} {took:.0f} ms", repr(e)[:150])
                down(part, deep + 1)
            try:
                part = walk.GetNextSiblingElementBuildCache(part, com.one)
            except com.errors as e:
                print("  " * deep, "the next part:", repr(e)[:150])
                break

    try:
        down(com.asks.ElementFromHandleBuildCache(id, com.one), 1)
    except com.errors as e:
        print("  not even that:", repr(e)[:150])
    start = time.perf_counter()
    root = uia.window(id)
    print(f"  uia.window: {root and len(root.parts)} parts in {(time.perf_counter() - start) * 1000:.0f} ms", flush=True)


def until(ask, seconds=5):
    end = time.monotonic() + seconds
    while not (got := ask()) and time.monotonic() < end:
        time.sleep(0.1)
    return got


def tries(what, f, *args, wants=None, **more):
    """Do it, say how long it took, and what went wrong."""
    start = time.perf_counter()
    try:
        got = f(*args, **more)
        ok = True if wants is None else wants(got)
    except Exception as e:
        got, ok = f"{type(e).__name__}: {e}", False
        if not isinstance(e, RuntimeError):
            traceback.print_exc(file=sys.stdout)
    good(ok, f"{what} ({(time.perf_counter() - start) * 1000:.0f} ms)", got if got is not None else "")
    return got


def windows(what=""):
    print("WINDOWS", what)
    here = api.user32.GetForegroundWindow()
    for a in api.windows(folded=True):
        name = apps.own_name(a)
        print(f"  {'>' if a.id == here else ' '} {a.id} {a.kind!r} {a.title[:50]!r} {name!r} {a.box} top={a.on_top} "
              f"aside={a.aside} away={a.away} {os.path.basename(api.exe_of(a.pid))} touch={api.may_touch(a.pid)}")
    print("  front():", api.front() and api.front().title, flush=True)


def no_first_start():
    """A new Windows 11 begins with questions over the whole screen. Take them away on this test machine."""
    if any(a.kind == "Shell_OOBEProxy" for a in api.windows()):
        # this machine opens a window of Linux again and again. From now on, a small program that does nothing starts
        options = r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\wsl.exe"
        print("no Linux:", subprocess.run(["reg", "add", options, "/v", "Debugger", "/t", "REG_SZ", "/d", "systray.exe", "/f"],
                                          capture_output=True, text=True).stdout.strip())  # fmt: skip
        for exe in ("WWAHost.exe", "UserOOBEBroker.exe", "CloudExperienceHostBroker.exe"):
            r = subprocess.run(["taskkill", "/f", "/im", exe], capture_output=True, text=True)
            print("first start:", exe, (r.stdout + r.stderr).strip())
        if not until(lambda: not any(a.kind == "Shell_OOBEProxy" for a in api.windows()), 3):
            print("first start: starting the desktop again")
            subprocess.run(["taskkill", "/f", "/im", "explorer.exe"], capture_output=True)
            time.sleep(1)
            subprocess.Popen(["explorer.exe"])
            time.sleep(6)
        in_the_start = lambda: (a := api.front()) and apps.own_name(a) == apps.START  # noqa: E731
        print("first start: the Start menu came by itself:", bool(until(in_the_start, 8)))
        for _ in range(3):
            if in_the_start():
                api.press([(0x1B, False)])
                time.sleep(0.7)
        threading.Thread(target=no_linux, daemon=True).start()
        windows("after the first start")


def as_a_laptop(steps):
    """A larger screen, on which Windows shows everything bigger: 1 is 125 %, 2 is 150 %."""
    import ctypes
    from ctypes import wintypes as w

    class Mode(ctypes.Structure):
        _fields_ = [
            ("name", w.WCHAR * 32), ("spec", w.WORD), ("driver", w.WORD), ("size", w.WORD), ("extra", w.WORD), ("fields", w.DWORD),
            ("x", w.LONG), ("y", w.LONG), ("turned", w.DWORD), ("fixed", w.DWORD), ("paper", ctypes.c_short * 5),
            ("form", w.WCHAR * 32), ("pixels", w.WORD), ("bits", w.DWORD), ("width", w.DWORD), ("height", w.DWORD),
            ("flags", w.DWORD), ("often", w.DWORD), ("rest", w.DWORD * 8),
        ]  # fmt: skip

    user, modes = ctypes.WinDLL("user32"), {}
    mode = Mode(size=ctypes.sizeof(Mode))
    while user.EnumDisplaySettingsW(None, len(modes), ctypes.byref(mode)):
        modes[len(modes)] = Mode.from_buffer_copy(mode)
    sizes = {(m.width, m.height): m for m in modes.values()}
    print("sizes of the screen:", sorted(sizes))
    best = next((size for size in ((1920, 1200), (1920, 1080), (1680, 1050), (1600, 1200)) if size in sizes), max(sizes))
    print("change to", best, "->", user.ChangeDisplaySettingsW(ctypes.byref(sizes[best]), 0))
    time.sleep(2)
    print("show it bigger ->", user.SystemParametersInfoW(0x009F, steps, None, 1))
    time.sleep(3)
    print("of a window now:", {a.title[:30]: api.scale(a.id) for a in api.windows()}, "| the screen:", user.GetSystemMetrics(0),
          user.GetSystemMetrics(1), "| the bar:", api.taskbar() if hasattr(api, "taskbar") else "")  # fmt: skip


def no_linux():
    """This machine opens a window of Linux by itself, a while after somebody signed in, and it stands in front."""
    told = False
    while True:
        for a in api.windows():
            if a.title.lower().endswith("wsl.exe"):
                api.user32.ShowWindow(a.id, 6)  # small, and the window that was in front is in front again
                print("(a window of Linux came by itself, and is small now)", flush=True)
                if not told:
                    told = True
                    ask = "Get-CimInstance Win32_Process | Where-Object {$_.Name -like '*wsl*' -or $_.ProcessId -in (Get-CimInstance Win32_Process -Filter \"Name='wsl.exe'\").ParentProcessId} | Select-Object ProcessId,ParentProcessId,CommandLine,Name | ConvertTo-Json -Compress"
                    r = subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True)
                    print("(who opened it:", (r.stdout or r.stderr).strip()[:900], ")", flush=True)
        time.sleep(0.1)


def policy(where, **values):
    """Settings of this test machine, so that a browser begins without its questions."""
    for name, value in values.items():
        kind = "REG_SZ" if isinstance(value, str) else "REG_DWORD"
        subprocess.run(["reg", "add", rf"HKLM\SOFTWARE\Policies\{where}", "/v", name, "/t", kind, "/d", str(value), "/f"],
                       capture_output=True)  # fmt: skip


ALL = "Bonjour, ça marche : é à ç € 123\nZweite Zeile, 你好 😀 fin"


def notepad():
    part("the names of the apps")
    start = time.perf_counter()
    names = apps.installed()
    print(f"{len(names)} names in {(time.perf_counter() - start) * 1000:.0f} ms")
    print({name: app.id for name, app in list(names.items())[:200]})
    for said, wants in (("notepad", "Notepad"), ("note pad", "Notepad"), ("file explorer", "File Explorer"),
                        ("the settings", "Settings"), ("edge", "Microsoft Edge"), ("explorer", None)):  # fmt: skip
        got = hands.app_name(said)
        good(wants is None or got == wants, f"{said!r} is an app", got)
    part("Notepad: open, read, type, correct")
    tries("open Notepad", hands.open, "Notepad")
    screen = see("Notepad")
    windows("with Notepad")
    good(screen.app == "Notepad", "the window is of Notepad", screen.app)
    area = find(screen, role="textarea")
    if not good(area is not None, "there is a place to write"):
        return
    now = lambda: uia.text(uia.again(area.ref))  # noqa: E731
    tries("type two lines with accents", hands.type, screen, area, ALL)
    good(until(lambda: now() == ALL, 2), "they are there", now())
    tries("change one word", hands.replace, screen, area, "marche", "roule")
    good(until(lambda: now() == ALL.replace("marche", "roule"), 2), "only that word changed", now())
    tries("change a word behind a smiley", hands.replace, screen, area, "fin", "end")
    good(until(lambda: now() == ALL.replace("marche", "roule").replace("fin", "end"), 2), "that one too", now())
    for old, new in (("roule", "danse"), ("danse", "monte"), ("monte", "roule")):  # each as long as the one before
        tries(f"{old} becomes {new}", hands.replace, screen, area, old, new)
        node = uia.again(area.ref)
        print(f"  what Windows says: {uia._said(uia._document(node))!r}, its value: {node.value!r}, the field itself: "
              f"{api.written_in(node.window, 999)!r}, {node.toolkit} {api.kind_of(node.window)!r}")
        good(until(lambda new=new: new in now(), 2), f"{new} is there", now())
    tries("take a word away", hands.replace, screen, area, "Zweite ", "")
    good(until(lambda: "\nZeile" in now(), 2), "it is gone", now())
    tries("write more", hands.type, screen, area, "\nmore")
    good(until(lambda: now().endswith("end\nmore"), 2), "it stands at the end", now())
    tries("write all of it again", hands.replace, screen, area, "", "All new")
    good(until(lambda: now() == "All new", 2), "only that is there", now())
    screen = see("with the text", show=False)
    at = hands.cursor(screen)
    good(at is not None and at.id == find(screen, role="textarea").id, "the cursor is in it", at and at.line())
    hands.press(screen, "ctrl+a")
    time.sleep(0.1)
    good(hands.meant(screen)[1] == "All new", "what is marked is known", hands.meant(screen))
    good(hands.read(screen).strip().startswith("All new"), "the whole window as text", hands.read(screen))
    good(hands.same_window(screen) and hands.still_there(area), "it is still there")
    good(hands.still_writes_in(screen, area), "the keys go there")
    good(hands.language("Ceci est une phrase en français, assez longue.") == "French", "the language of a text")
    picture = tries("a picture of the window", hands.picture, screen, wants=bool)
    print("picture", len(picture.data) // 1000, "kB", picture.size, picture.box)
    shot("notepad")
    part("Notepad: its menu")
    menu = find(screen, "File")
    if good(menu is not None, "there is a menu File", menu and menu.line()):
        hands.stopping.clear()
        tries("open it", hands.click, screen, menu)
        hands.settle()
        screen = see("the menu File")
        shot("notepad-menu")
        item = find(screen, "New", "menuitem") or find(screen, role="menuitem")
        good(item is not None, "its entries are there", [e.label for e in screen.elements if e.role == "menuitem"])
        print("keys_of", [(e.label, hands.keys_of(e)) for e in screen.elements if e.role == "menuitem"])
        hands.press(screen, "escape")
        time.sleep(0.4)
        screen = see("the menu is closed", show=False)
        good(not [e for e in screen.elements if e.role == "menuitem"], "the menu is closed again")
    part("Notepad: scroll and close")
    area = find(screen, role="textarea")
    hands.replace(screen, area, "", "\n".join(f"line {n}" for n in range(1, 81)))
    tries("scroll up", hands.scroll, screen, "up")
    try:
        said = hands.quit("Notepad")
    except RuntimeError as e:
        said = str(e)
    if any(apps.own_name(a) == "Notepad" for a in api.windows()):  # the newest one keeps the text for the next time
        good("may be asking" in str(said), "quit says that it asks something", said)
    windows("after quit")
    screen = see("the question")
    shot("notepad-question")
    no = next((e for e in screen.elements if re.search(r"don.t save", e.label, re.I)), None)
    if no:
        good(gate.check(Move("click", no.id), screen)[0] == gate.ASK, "not saving is asked about",
             gate.check(Move("click", no.id), screen))  # fmt: skip
        good(gate.check(Move("press", text="alt+n"), screen)[0] == gate.ASK, "and its shortcut too")
        tries("press it", hands.click, screen, no)
        good(until(lambda: "Notepad" not in {apps.own_name(a) for a in api.windows()}, 4), "Notepad is closed")
    print("quit again:", hands.quit("Notepad"))


def letters():
    """Does every letter arrive? The same text many times in each field, also while the machine is busy. The page says in
    its title how many letters it got, so a field that only tells it late is not taken for one that lost some."""
    from echodive.win import hands as how

    words = "Bonjour, ça marche : é à ç € 123 Zweite Zeile, 你好 😀 fin"

    def many(title, screen, el, count=20, empty=False, size=16):
        """Calm first, then busy."""
        now = lambda: (there := uia.again(el.ref)) and uia.text(there)  # noqa: E731
        for busy in (0, 1):
            burn = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(busy * (os.cpu_count() + 1))]
            time.sleep(0.5 * busy)
            wrong, took, how.AT_ONCE = 0, [], size
            for n in range(count):
                for again in range(4):  # the window of Linux may come in between
                    try:
                        if not api.is_on_top(screen.window.id):
                            api.to_front(screen.window.id)
                        if empty:
                            hands.replace(screen, el, "", "")
                        start = time.perf_counter()
                        hands.type(screen, el, words)
                        took.append((time.perf_counter() - start) * 1000)
                        break
                    except RuntimeError as e:
                        print(f"   {title} {n}: {e}", flush=True)
                        time.sleep(0.7)
                end = time.monotonic() + 1.5
                while now() != words and time.monotonic() < end:
                    time.sleep(0.01)
                if (said := now()) != words:
                    wrong += 1
                    titled = api.front().title
                    time.sleep(2.5)
                    print(f"   {title} {n} WRONG: {said!r}\n      2.5 s later: {now()!r}\n      the window is called "
                          f"{titled!r}, then {api.front().title!r}, and the text has {len(words)} letters")
            for program in burn:
                program.kill()
            how.AT_ONCE = 16
            good(not wrong, f"{title}, {'busy' if busy else 'calm'}: {count - wrong} of {count} right, "
                            f"{sorted(took)[len(took) // 2]:.0f} ms each")  # fmt: skip

    part("Notepad")
    hands.open("Notepad")
    for _ in range(20):
        screen = hands.look()
        if screen.app == "Notepad" and (area := find(screen, role="textarea")):
            break
        time.sleep(0.5)
    print(area.line(), api.kind_of(area.ref.window))
    many("Notepad", screen, area, empty=True)
    hands.replace(screen, area, "", "")
    print("quit:", hands.quit("Notepad"))
    part("the window Run")
    hands.press(hands.look(), "win+r")
    time.sleep(1)
    screen = see("the window Run", show=False)
    if one := find(screen, role="textfield") or next((e for e in screen.elements if e.role in ("combobox", "searchfield")), None):
        many("Run", screen, one)
    hands.press(screen, "escape")
    part("the settings")
    hands.open("Settings")
    hands.settle()
    time.sleep(2)
    screen = see("the settings", show=False)
    if one := find(screen, role="searchfield") or find(screen, role="textfield"):
        many("Settings", screen, one)
    hands.quit("Settings")
    part("a page in Edge")
    root = os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")
    exe = next(p for p in (rf"{root}\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
    policy(r"Microsoft\Edge", HideFirstRunExperience=1)
    subprocess.Popen([exe, (Path(__file__).parent / "page.html").resolve().as_uri() + "?count"])
    until(lambda: (a := api.front()) and "Test page" in a.title, 40)
    hands.look()
    time.sleep(2)
    screen = see("the page", show=False)
    name = find(screen, "Name", "textfield")
    many("Edge Name", screen, name, 40)
    if one := find(screen, "Chat", "textarea"):
        many("Edge Chat", screen, one, empty=True)
    if one := find(screen, "Address and search bar"):
        many("Edge address", screen, one)


def browser(exe, *flags):
    page = (Path(__file__).parent / "page.html").resolve()
    part(f"a page in {exe}")
    subprocess.Popen([exe, *flags, page.as_uri()])
    until(lambda: (a := api.front()) and "Test page" in a.title, 40)
    screen = see("at once")
    good(find(screen, "Send it") is not None and find(screen, "Remember me") is not None, "its page is there at the first look")
    windows("with the browser")
    time.sleep(1.5)
    screen = see("the page a moment later")
    shot("page")
    for field in [e for e in screen.elements if e.label in ("Body", "Message", "Chat", "Name")]:
        print("--- its tree:")
        tree(field.ref, 1)
        print("    text:", repr(uia.text(field.ref)))
    good(screen.browser, "it is a browser")
    good("page.html" in screen.page, "the address of the page", screen.page)
    log = lambda: next((t for t in hands.look().texts), "")  # noqa: E731
    says = lambda text: until(lambda: any(text in t for t in hands.look().texts), 3)  # noqa: E731
    place = lambda name, screen: find(screen, name, "textarea") or find(screen, name, "textfield")  # noqa: E731
    field = lambda name: place(name, hands.look()) or missing(name)  # noqa: E731
    good(find(screen, "Secret") is not None and find(screen, "Secret").secure, "the password field is known")
    good(find(screen, "Fixed") is None, "what nobody can write in is no field")
    part("the page: write")
    name = place("Name", screen)
    tries("write a name", hands.type, screen, name, "Sam Blue")
    good(until(lambda: field("Name").text == "Sam Blue", 2), "it is there", field("Name").text)
    tries("write another one", hands.type, screen, name, "Ada")
    good(until(lambda: field("Name").text == "Ada", 2), "it took its place", field("Name").text)
    message = place("Message", screen)
    good(message and message.role == "textarea", "a field with lines", message and message.line())
    tries("correct one word of the message", hands.replace, screen, message, "two", "three")
    good(until(lambda: field("Message").text == "one\nthree", 2), "only that word", field("Message").text)
    tries("write two more lines", hands.type, screen, message, "\nfour\nfive")
    good(until(lambda: field("Message").text == "one\nthree\nfour\nfive", 2), "at its end", field("Message").text)
    body = place("Body", screen)
    good(body and body.role == "textarea", "a letter that is a part of the page", body and body.line())
    tries("correct one word of the letter", hands.replace, screen, body, "second", "third")
    good(until(lambda: "third line" in field("Body").text, 2), "only that word", field("Body").text)
    tries("write above it", hands.type, screen, body, "Hello\n", top=True)
    good(until(lambda: field("Body").text == "Hello\nDear all\nthird line", 2), "it is above", field("Body").text)
    tree(uia._whole(body.ref) or body.ref, 1)
    chat = place("Chat", screen)
    print(chat.line())
    tries("two lines in a chat", hands.type, screen, chat, "first\nsecond")
    several = "first\nsecond" if chat.role == "textarea" else "first second"  # Firefox does not say what it is
    good(until(lambda: field("Chat").text.strip() == several, 2), "nothing was sent", field("Chat").text)
    tree(uia._whole(chat.ref) or chat.ref, 1)
    good(not any("SENT" in t for t in hands.look().texts), "really nothing", log())
    part("the page: press")
    for label, wants in (("A div button", "div"), ("Remember me", "box true"), ("Send it", "sent"), ("Play", "now Pause"),
                         ("Green", "picked Green"), ("A link", "link")):  # fmt: skip
        screen = hands.look()
        if good((el := find(screen, label)) is not None, f"{label} is on the map", el and el.line()):
            tries(f"press {label}", hands.click, screen, el)
            good(says(wants), f"the page says {wants}", log())
    screen = hands.look()
    good((el := find(screen, "Remember me")) and el.value == "on", "the box is on", el and el.line())
    ask = find(screen, "Ask me")
    tries("a button after which the page asks something", hands.click, screen, ask)
    until(lambda: find(hands.look(), "Cancel", "button"), 4)
    screen = see("its question")
    no = find(screen, "Cancel", "button")
    if good(no is not None, "its buttons are on the map", no and no.line()):
        tries("press Cancel", hands.click, screen, no)
        good(says("answer false"), "the page has the answer", log())
    screen = hands.look()
    print("Pause:", (el := find(screen, "Pause")) and el.line(), "| Green:", (el := find(screen, "Green")) and el.line())
    for label in ("Delete account", "Send it"):
        good(gate.check(Move("click", find(screen, label).id), screen)[0] == gate.ASK, f"{label} is asked about")
    size = find(screen, "Size")
    if good(size is not None, "the list of sizes", size and size.line()):
        tries("open it", hands.click, screen, size)
        hands.settle()
        time.sleep(0.3)
        screen = see("the list is open")
        shot("page-list")
        if good((large := find(screen, "Large")) is not None, "Large is there", large and large.line()):
            tries("choose it", hands.click, screen, large)
            good(says("size Large"), "the page says size Large", log())
    screen = hands.look()
    part("the page: slide")
    volume = find(screen, "Volume")
    tries("volume to 70", hands.set, screen, volume, "70", wants=lambda got: got == "70")
    good(says("volume 70"), "the page knows it", log())
    tries("volume 10 less", hands.set, screen, find(hands.look(), "Volume"), "-10", wants=lambda got: got == "60")
    seek = find(screen, "Seek slider")
    print(seek and seek.line())
    tries("the video to 540", hands.set, screen, seek, "540", wants=lambda got: "minutes" in got)
    print(find(hands.look(), "Seek slider").line())
    part("the page: scroll, read, look")
    text = tries("read all of it", hands.read, screen, wants=lambda got: "The very end" in got and "Dear all" in got)
    good("abc" not in text, "no password in it")
    name = find(hands.look(), "Name")
    before = name.rect
    tries("scroll down", hands.scroll, screen, "down")
    time.sleep(0.8)
    far = (before[1] - uia.again(name.ref).box[1]) / name.frame[3]
    good(0.4 < far < 1, "it went by once, and by less than you see", round(far, 2))
    after = hands.look()
    good(find(after, "Name") is None or find(after, "Name").rect != before, "it moved")
    tries("scroll up", hands.scroll, screen, "up")
    good(until(lambda: (e := find(hands.look(), "Name")) and e.rect == before, 3), "it came back", uia.again(name.ref).box)
    screen = hands.look()
    picture = tries("a picture", hands.picture, screen, wants=bool)
    print("picture", len(picture.data) // 1000, "kB", picture.size)
    send = find(screen, "Send it")
    good(len(hands.close_up(screen, send)) > 20, "a picture of one button")
    x, y, w, h = send.rect
    at = hands.what_is_at(screen, (x + w / 2, y + h / 2))
    good(at.label == "Send it", "what is at that place", at.line())
    part("the page: a right click")
    link = find(screen, "A link")
    tries("right click", hands.click, screen, link, "right")
    time.sleep(0.6)
    screen = see("the menu of the right click")
    shot("page-right")
    good(len([e for e in screen.elements if e.role == "menuitem"]) > 3, "its entries are there")
    hands.press(screen, "escape")
    time.sleep(0.4)
    part("the browser itself")
    second = Path("second.html").resolve()
    second.write_text("<!doctype html><title>Second page</title><h1>Another shop</h1><button>Hello</button>", encoding="utf-8")
    tries("open an address", hands.open, second.as_uri())
    until(lambda: "Second page" in (api.front() or api.Window(0, 0, "", "", ())).title, 8)
    screen = see("the second page")
    good("second.html" in screen.page, "its address", screen.page)
    good(find(screen, "Hello") is not None and find(screen, "Send it") is None, "only its buttons are on the map")
    text = hands.read(screen)
    good("Another shop" in text and "Dear all" not in text, "only this tab is read", text[-200:])
    tab = find(screen, "Test page", "radio")
    if good(tab is not None, "the tab of the first page", tab and tab.line()):
        tries("go back to it", hands.click, screen, tab)
        good(until(lambda: "Test page" in api.front().title, 4), "it is in front")
        screen = hands.look()  # at once: Firefox still says that you see both
        good(find(screen, "Send it") is not None and find(screen, "Hello") is None, "only its buttons are there again")
        text = hands.read(screen)
        good("Dear all" in text and "Another shop" not in text, "and only the other one", text[-200:])
    screen = hands.look()
    tries("a new tab with the keys", hands.press, screen, "ctrl+t")
    time.sleep(1.5)
    screen = see("a new tab")
    bar = next((e for e in screen.elements if e.role in ("textfield", "combobox", "searchfield") and re.search("ddress", e.label)), None)
    if good(bar is not None, "the field for the address", bar and bar.line()):
        tries("write an address", hands.type, screen, bar, second.as_uri())
        good(gate.check(Move("press", text="enter"), hands.look(), last_typed=bar)[0] == gate.OK, "enter is fine there",
             gate.check(Move("press", text="enter"), hands.look(), last_typed=bar))  # fmt: skip
        hands.press(screen, "enter")
        good(until(lambda: "Second page" in api.front().title, 5), "it went there", api.front().title)
    screen = hands.look()
    if copilot := find(screen, "Chat", "button") or find(screen, "Copilot", "button"):
        part("a bar beside the page")
        print(copilot.line())
        tries("open it", hands.click, screen, copilot)
        page = api.front().id
        for seconds in (0.5, 2, 4):
            time.sleep(seconds)
            until(lambda: api.is_on_top(page) or api.to_front(page) and False, 4)  # the window of Linux may have come
            screen = see(f"after {seconds} s", show=seconds == 4)
            why(screen.window.id)
        good(find(screen, "Hello") is not None, "the page is still on the map")
        shot("page-bar")
    app = apps.own_name(api.front())
    tries("quit it", hands.quit, app)
    windows("after quit")


def files():
    home = Path("C:/work/Things")
    home.mkdir(parents=True, exist_ok=True)
    for name in ("letter.txt", "list.txt", "report.final.txt"):
        (home / name).write_text(f"This is {name}", encoding="utf-8")
    (home / "Old").mkdir(exist_ok=True)
    part("the Explorer")
    tries("open it", hands.open, "File Explorer")
    see("File Explorer")
    windows("with the Explorer")
    os.startfile(home)
    until(lambda: (a := api.front()) and "Things" in a.title, 10)
    time.sleep(1)
    screen = see("the folder Things")
    shot("files")
    good(screen.app == "File Explorer", "its name", screen.app)
    row = find(screen, "letter.txt") or find(screen, "letter")
    if not good(row is not None, "a file", row and row.line()):
        return
    tries("choose a file", hands.click, screen, row)
    time.sleep(0.3)
    screen = see("a file is chosen")
    good(find(screen, row.label).value == "selected", "it is chosen", find(screen, row.label).line())
    good("letter" in hands.read(screen), "the window as text", hands.read(screen)[:600])
    part("the Explorer: the fields in which a program can be started")
    for e in screen.elements:
        if e.role in ("textfield", "searchfield", "combobox", "textarea"):
            print(" ", e.line(), "risky" if e.risky else "fine", gate.check(Move("type", e.id, "cmd"), screen))
    part("the Explorer: a new name")
    hands.press(screen, "f2")
    time.sleep(0.6)
    screen = see("the name can be changed")
    shot("files-rename")
    at = hands.cursor(screen)
    good(at is not None and at.role in ("textfield", "textarea"), "the cursor is in the name", at and at.line())
    if at:
        print("may write", gate.check(Move("type", at.id, "note.txt"), screen))
        tries("write another name", hands.type, screen, at, "note.txt")
        time.sleep(0.2)
        hands.press(screen, "enter")
        good(until(lambda: (home / "note.txt").exists() or (home / "note.txt.txt").exists(), 3), "the file has the new name",
             sorted(p.name for p in home.iterdir()))  # fmt: skip
    part("the Explorer: drag")
    screen = hands.look()
    file, folder = find(screen, "report.final.txt") or find(screen, "report.final"), find(screen, "Old")
    if good(file is not None and folder is not None, "a file and a folder", (file and file.line(), folder and folder.line())):
        print("may drag", gate.check(Move("drag", file.id, text=str(folder.id)), screen))
        tries("drag the file onto the folder", hands.drag, screen, file, folder)
        good(until(lambda: (home / "Old" / "report.final.txt").exists(), 4), "the file is in the folder",
             (sorted(p.name for p in home.iterdir()), sorted(p.name for p in (home / "Old").iterdir())))  # fmt: skip
        shot("files-drag")
        time.sleep(0.5)
    part("the Explorer: a right click")
    screen = hands.look()
    row = find(screen, "list.txt") or find(screen, "list")
    tries("right click", hands.click, screen, row, "right")
    time.sleep(1.2)
    screen = see("the menu")
    shot("files-right")
    windows("with the menu")
    delete = find(screen, "Delete")
    if good(delete is not None, "Delete is in it", delete and delete.line()):
        good(gate.check(Move("click", delete.id), screen)[0] == gate.ASK, "it is asked about", delete.keys)
    hands.press(screen, "escape")
    time.sleep(0.5)
    part("the Explorer: open a file")
    screen = hands.look()
    row = find(screen, "list.txt") or find(screen, "list")
    tries("open it with a double click", hands.click, screen, row, "double")
    good(until(lambda: "list" in api.front().title and "Things" not in api.front().title, 6), "it is open", api.front().title)
    windows("with the file")
    print("quit the app of the file:", apps.own_name(api.front()))
    tries("quit it", hands.quit, apps.own_name(api.front()))
    part("the Explorer: a folder with thousands of files")

    def names_of_files():
        rows = [e for e in hands.look().elements if e.role == "row"]
        list_ = next((e.home for e in rows if e.label.startswith("0409") or e.label.lower().startswith("aadauthhelper")), 0)
        return [e.label for e in rows if e.home == list_ and list_]

    os.startfile(r"C:\Windows\System32")
    until(lambda: (a := api.front()) and "System32" in a.title, 10)
    first = until(names_of_files, 10)
    if good(first, "its files", first and (len(first), first[:2], first[-2:])):
        text = tries("read it", hands.read, hands.look(), wants=lambda got: first[-1].split(".")[0] in got)
        print(f"  {len(text)} letters, {text.count(chr(10)) + 1} lines, to {text[-80:]!r}")
        tries("scroll down", hands.scroll, hands.look(), "down")
        time.sleep(0.6)
        rows = [e.label for e in hands.look().elements if e.role == "row"]
        good(first[-1] in rows and first[0] not in rows, "the list went by, and no file was left out", rows[:30])
    part("Run, and the Start menu")
    os.startfile(home)
    time.sleep(1.5)
    screen = hands.look()
    hands.press(screen, "win+r")
    time.sleep(1.2)
    screen = see("the Run window")
    shot("run")
    good(screen.app == "Run", "it is known", screen.app)
    for e in screen.elements:
        if e.role in ("textfield", "combobox", "popup"):
            print(" ", e.line(), gate.check(Move("type", e.id, "cmd"), screen), gate.check(Move("press", text="enter"), screen, last_typed=e))
    hands.press(screen, "escape")
    time.sleep(0.6)
    screen = hands.look()
    hands.press(screen, "win")
    time.sleep(2)
    screen = see("the Start menu")
    shot("start")
    windows("with the Start menu")
    good(screen.app == "Start", "it is known", screen.app)
    api.write("notepad")
    time.sleep(2.5)
    screen = see("a search in it")
    shot("start-search")
    api.press([(0x1B, False)])
    time.sleep(0.8)
    part("close it")
    tries("quit the Explorer", hands.quit, "File Explorer")
    windows("after quit")
    good(any(True for _ in [api.user32.FindWindowExW(None, None, "Shell_TrayWnd", None)] if _), "the desktop is still there")


def settings():
    part("the settings")
    tries("open a page of them", hands.open, "ms-settings:sound")
    time.sleep(1)
    screen = see("the sound")
    windows("with the settings")
    shot("settings")
    good(screen.app == "Settings", "their name", screen.app)
    print("--- the tree of this page")
    tree(uia.window(screen.window.id), 1, 14)
    tries("open another page", hands.open, "ms-settings:display")
    time.sleep(1.5)
    screen = see("the display")
    row = find(screen, "Personalization")
    if good(row is not None, "a page in the list", row and row.line()):
        tries("go there", hands.click, screen, row)
        time.sleep(1.5)
        screen = see("personalization")
        shot("settings-other")
        print("popups", [e.line() for e in screen.elements if e.role == "popup"])
        print("switches", [e.line() for e in screen.elements if e.role == "checkbox"])
        tries("scroll", hands.scroll, screen, "down")
    tries("quit them", hands.quit, "Settings")
    windows("after quit")
    part("the calculator")
    if "Calculator" in apps.installed():
        tries("open it", hands.open, "Calculator")
        time.sleep(1.5)
        screen = see("the calculator")
        shot("calculator")
        old = find(screen, "Seven", "button") is None  # the one of Windows for servers calls its buttons "7" and "Add"
        for name in ("7", "Add", "5", "Equals") if old else ("Seven", "Plus", "Five", "Equals"):
            if good((el := find(screen, name, "button")) is not None, f"{name} is there"):
                tries(f"press {name}", hands.click, screen, el)
                time.sleep(0.2)
        if old:
            tree(uia.window(hands.look().window.id), 1, 5)
        says = lambda: [*(now := hands.look()).texts, *(e.label for e in now.elements)]  # noqa: E731
        good(until(lambda: any(re.search(r"\b12\b", t) for t in says()), 3), "it says 12", says()[:9])
        tries("quit it", hands.quit, "Calculator")
        windows("after quit")
    part("the task manager and the terminal")
    for name in ("Task Manager", "Command Prompt", "Windows PowerShell", "Terminal", "Paint", "Snipping Tool"):
        if name not in apps.installed():
            print("not here:", name)
            continue
        known = {a.id for a in api.windows(folded=True)}
        tries(f"open {name}", hands.open, name)
        time.sleep(1.5)
        screen = see(name, show=name in ("Task Manager", "Paint"))
        print("  gate for typing:", gate.check(Move("press", text="enter"), screen), "app", screen.app)
        shot(name.replace(" ", "-"))
        if gate.is_terminal(screen.app):  # GitHub works in another window of the same Terminal
            good(gate.check(Move("quit", text=screen.app), screen)[0] == gate.ASK, "to quit it is asked about")
            for a in api.windows(folded=True):
                if a.id not in known:
                    api.close(a.id)
            time.sleep(0.7)
        else:
            tries(f"quit {name}", hands.quit, apps.own_name(api.front()))
    windows("at the end")


def bar():
    import echodive.win.app as win_app
    from echodive import brains
    from echodive.sim import ScriptedBrain

    class Finds(ScriptedBrain):
        """It writes into the first place to write of the map, whatever its number is."""

        def think(self, system, prompt, grammar="", picture=None, like=()):
            place = re.search(r"\[(\d+)\] textarea", prompt)
            for line in super().think(system, prompt, grammar, picture, like):
                yield line.replace("type 1 ", f"type {place[1]} ") if place else line

    brain = Finds(
        [
            ["open Notepad\n"], ['type 1 "hello"\n'], ['done "It is written." seen "hello"'],
            ['ask "Which word should I write?"\n'], ['type 1 " there"\n'], ['done "It is written." seen "there"'],
        ]
    )  # fmt: skip
    app = win_app.App()
    app.cfg["mode"] = "act"
    app.diver.make_brain = lambda cfg, name: brain
    bar_ = app.bar
    api.user32.SetWindowDisplayAffinity(bar_.id, 0)  # so that it is on the pictures of this test

    def click(widget):
        x, y = widget.winfo_rootx() + widget.winfo_width() // 2, widget.winfo_rooty() + widget.winfo_height() // 2
        api.move(x, y)
        time.sleep(0.05)
        for event in api.LEFT:
            api.mouse(event)
            time.sleep(0.03)

    def you():
        try:
            part("the bar")
            time.sleep(4)
            shot("bar")
            windows("with the bar")
            print("status:", app.status(), "| practice:", bar_.practice)
            wide = api.windows() and next((a.box[2] for a in api.windows() if a.id == bar_.id), bar_.root.winfo_width())
            good(abs(wide - 600 * api.scale(bar_.id)) < 9, "the bar is as wide as this screen asks for", (wide, api.scale(bar_.id)))
            before = api.user32.GetForegroundWindow()
            click(bar_.tick)
            time.sleep(0.3)
            good(app.cfg["mode"] == "act" or bar_.practice is False, "the button changes to the real thing", app.cfg["mode"])
            good(api.user32.GetForegroundWindow() == before, "a button of the bar takes no keys")
            click(bar_.field)
            time.sleep(0.3)
            good(api.user32.GetForegroundWindow() == bar_.id, "a click in its field takes them")
            api.write("open Notepad and write hello")
            time.sleep(0.3)
            shot("bar-writes")
            api.press([(0x0D, False)])
            time.sleep(0.4)
            print("while it works:", app.status())
            shot("bar-works")
            text = lambda: next((e.text for e in hands.look().elements if e.role == "textarea"), "")  # noqa: E731
            good(until(lambda: text() == "hello", 15), "Notepad says hello", text())
            until(lambda: app.diver.status == "ready", 8)
            print("at the end:", app.status(), "| result:", app.diver.last_result)
            shot("bar-done")
            windows("after the first order")
            part("a question in the bar")
            click(bar_.field)
            time.sleep(0.2)
            api.write("write one more word")
            api.press([(0x0D, False)])
            good(until(lambda: bar_.question is not None, 10), "it asks", bar_.question and bar_.question.parts)
            time.sleep(0.5)
            shot("bar-asks")
            api.write("there")
            time.sleep(0.2)
            api.press([(0x0D, False)])
            good(until(lambda: "there" in text(), 10), "the answer came through", text())
            until(lambda: app.diver.status == "ready", 8)
            print("at the end:", app.status(), "| result:", app.diver.last_result)
            part("another program uses it")
            exe = str(Path(sys.executable).parent / "Scripts" / "echodive.exe")
            print("echodive status:", subprocess.run([exe, "status"], capture_output=True, text=True, encoding="utf-8").stdout)
            seen = subprocess.run([exe, "look"], capture_output=True, text=True, encoding="utf-8")
            good("hello there" in seen.stdout, "echodive look", (seen.stdout[:300], seen.stderr[-300:]))
            talk = subprocess.Popen([exe, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8")

            def rpc(method, **params):
                known = {} if method.startswith("notifications") else {"id": 1}
                talk.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params} | known) + "\n")
                talk.stdin.flush()
                return json.loads(talk.stdout.readline()).get("result") if known else None

            rpc("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "try", "version": "1"})
            rpc("notifications/initialized")
            print("tools:", [tool["name"] for tool in rpc("tools/list")["tools"]])
            use = lambda name, **args: rpc("tools/call", name=name, arguments=args)["content"][0]["text"]  # noqa: E731
            seen = use("look")
            place = re.search(r"\[(\d+)\] textarea", seen)
            if good(place is not None, "it sees Notepad", seen[:200]):
                print("act:", use("act", move=f'type {place[1]} " again"')[:300])
                good(until(lambda: text() == "hello there again", 3), "it writes in Notepad", text())
            talk.kill()
            part("yes and no")
            answers = []
            asks = lambda: answers.append(app.diver.ask("confirm", "", {"what": "Click “Send it”", "app": "Mail", "why": "it sends something", "written": ["See you at 8, and bring the papers"]}))  # noqa: E731, E501
            threading.Thread(target=asks, daemon=True).start()
            until(lambda: bar_.question, 4)
            time.sleep(0.6)
            shot("bar-confirm")
            yes = bar_.choice.winfo_children()[0]
            click(yes)
            good(until(lambda: answers, 4) == [True], "a click on Yes says yes", answers)
            part("Esc Esc")
            brain.turns[:] = [["wait 5\n"], ["wait 5\n"], ["wait 5\n"], ['done "x"']]
            threading.Thread(target=app.go, args=("wait for a while and tell me",), daemon=True).start()
            time.sleep(1.5)
            print("busy:", app.diver.status)
            api._ours["escape"] = -9
            for _ in range(2):
                api.send(api._key(0x1B))
                time.sleep(0.08)
                api.send(api._key(0x1B, 0, api.UP))
                time.sleep(0.08)
            api._ours["escape"] = -9
            good(until(lambda: app.diver.status == "ready", 4), "Esc Esc stops it", (app.diver.status, app.diver.last_result))
            shot("bar-stopped")
        except Exception:
            traceback.print_exc(file=sys.stdout)
            BAD.append("the bar broke")
        finally:
            sys.stdout.flush()
            app.leave()

    threading.Thread(target=you, daemon=True).start()
    bar_.run()
    print("brains:", brains is not None, "| prompts:", len(brain.prompts))
    print(brain.prompts[0][:1500] if brain.prompts else "none")


def clicks():
    """How many clicks of the mouse get lost, and what was there when one did. The page counts them in its title."""
    from echodive.win.sonar import under

    root = os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")
    exe = next(p for p in (rf"{root}\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
    policy(r"Microsoft\Edge", HideFirstRunExperience=1)
    subprocess.Popen([exe, (Path(__file__).parent / "page.html").resolve().as_uri() + "?clicks"])
    until(lambda: (a := api.front()) and "Test page" in a.title, 40)
    hands.look()
    time.sleep(3)
    see("the page")
    events, real = [], api.mouse

    def mouse(how, data=0):
        at = api.pointer()
        over = api.window_at(*at)
        events.append((round((time.perf_counter() - start) * 1000), how, at, over and api.kind_of(over), over and api.owner_of(over)))
        real(how, data)

    api.mouse = mouse
    downs = lambda: int((re.findall(r"Test page (\d+)", api.front().title) or ["0"])[0])  # noqa: E731

    def many(what, name, before, count=25):
        lost, took, unopened = 0, [], 0
        for n in range(count):
            if not (api.front() and "Test page" in api.front().title):
                windows(f"{what} {n}: another window is in front")
                time.sleep(1)
            screen = hands.look()
            if before == "link":
                hands.click(screen, find(screen, "A link"))
                time.sleep(0.05)
                screen = hands.look()
            elif before == "typed":
                hands.type(screen, find(screen, "Name"), "a")
                screen = hands.look()
            elif before == "scrolled":
                hands.scroll(screen, "down")
                hands.scroll(hands.look(), "up")
                screen = hands.look()
            el, had = find(screen, name), downs()
            nonlocal_start()
            events.clear()
            hands.click(screen, el)
            end = time.monotonic() + 1.2
            while downs() == had and time.monotonic() < end:
                time.sleep(0.005)
            arrived = downs() != had
            took.append((time.perf_counter() - start) * 1000)
            if name == "Size":
                time.sleep(0.25)
                opened = find(hands.look(), "Large") is not None
                unopened += arrived and not opened
            if not arrived:
                lost += 1
                print(f"   {what} {n} LOST. title {api.front().title!r}, the pointer {api.pointer()}, the box {el.rect}, "
                      f"free {under(el, screen, el.rect)}\n      events {events}\n      above {api.above(api.front())}")
                shot(f"lost-{what}-{n}")
                windows("when it was lost")
            if name == "Size":
                hands.press(hands.look(), "escape")
                time.sleep(0.1)
        good(not lost and not unopened, f"{what}: {count - lost} of {count} clicks arrived, {unopened} lists did not open, "
                                        f"{sorted(took)[len(took) // 2]:.0f} ms each")  # fmt: skip

    def nonlocal_start():
        nonlocal start
        start = time.perf_counter()

    start = 0.0
    many("list after a link", "Size", "link")
    many("list after typing", "Size", "typed")
    many("list after scrolling", "Size", "scrolled", 15)
    many("field after a link", "Find", "link")
    many("list alone", "Size", "")
    many("text alone", "Volume", "", 15)


def edge():
    root = os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")
    exe = next(p for p in (rf"{root}\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p))
    policy(r"Microsoft\Edge", HideFirstRunExperience=1)
    browser(exe)


def long():
    """A long page, as an article or a mailbox is one."""
    policy(r"Microsoft\Edge", HideFirstRunExperience=1)
    policy(r"Mozilla\Firefox", SkipTermsOfUse=1, DontCheckDefaultBrowser=1, DisableTelemetry=1, OverrideFirstRunPage="")
    policy(r"Mozilla\Firefox\UserMessaging", SkipOnboarding=1)
    places = {
        "Edge": (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        "Chrome": (r"C:\Program Files\Google\Chrome\Application\chrome.exe",),
        "Firefox": (r"C:\Program Files\Mozilla Firefox\firefox.exe",),
    }
    flags = {"Chrome": ["--no-first-run", "--no-default-browser-check"]}
    for name, paths in places.items():
        exe = next(p for p in paths if os.path.exists(p))
        for rows in (300, 3000):
            part(f"{name}, a page with {rows} lines")
            file = Path(f"long{rows}.html").resolve()
            lines_ = "".join(f"<p>Line {n} is <b>about</b> bees. <a href='#{n}'>More {n}</a> <button>Keep {n}</button></p>" for n in range(rows))
            file.write_text(f"<!doctype html><meta charset=utf-8><title>Long page {rows}</title><h1>All {rows} bees</h1>{lines_}<p>The very end</p>", encoding="utf-8")
            subprocess.Popen([exe, *flags.get(name, []), file.as_uri()])
            if not good(until(lambda: (a := api.front()) and f"Long page {rows}" in a.title, 40), "it is open", api.front()):  # noqa: B023
                continue
            begin = time.monotonic()
            good(until(lambda: find(hands.look(), "Keep 1"), 8), f"its buttons are on the map after {time.monotonic() - begin:.1f} s")
            screen = see("the top", show=False)
            text = tries("read it", hands.read, screen, wants=lambda got: f"All {rows} bees" in got and "Line 150 is" in got.replace("\n", " "))  # noqa: B023
            print(f"  {len(text)} letters, from {text[:60]!r} to {text[-60:]!r}")
            hands.press(screen, "ctrl+end")
            good(until(lambda: any("The very end" in t for t in hands.look().texts), 5), "its end is on the map")
            see("the end", show=False)
        tries("quit", hands.quit, apps.own_name(api.front()))


def chrome():
    exe = next(p for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe") if os.path.exists(p))
    browser(exe, "--no-first-run", "--no-default-browser-check")


def firefox():
    policy(r"Mozilla\Firefox", SkipTermsOfUse=1, DontCheckDefaultBrowser=1, DisableTelemetry=1, OverrideFirstRunPage="")
    policy(r"Mozilla\Firefox\UserMessaging", SkipOnboarding=1)
    browser(r"C:\Program Files\Mozilla Firefox\firefox.exe")


def quiet():
    """Only take away the questions of a new Windows, for what comes after this."""


SAYS = """#!/usr/bin/env node
console.log(JSON.stringify(process.argv.slice(2)))
"""


def claude():
    """Claude Code as npm installs it, on a machine where nobody signed in to it."""
    from echodive import brains
    from echodive.brains import command

    part("a small tool of npm gets every word")
    tool = Path("says-tool")
    tool.mkdir(exist_ok=True)
    (tool / "says.js").write_text(SAYS, encoding="utf-8")
    (tool / "package.json").write_text(json.dumps({"name": "says-tool", "version": "1.0.0", "bin": {"says-tool": "says.js"}}))
    print(subprocess.run("npm install -g ./says-tool", shell=True, capture_output=True, text=True).stdout[-300:])
    words = ["-p", 'two\nlines, a "quote", 50% & more | less > file ^ !x! é 你好\n\nend', "--flag", ""]
    run = command.full(["says-tool", *words])
    print(run[:2])
    got = subprocess.run(run, capture_output=True, text=True, encoding="utf-8").stdout
    good(json.loads(got or "[]") == words, "it got all of it", got)
    part("Claude Code")
    print(subprocess.run("npm install -g @anthropic-ai/claude-code", shell=True, capture_output=True, text=True).stdout[-300:])
    print(command.full(["claude", "--version"]))
    print(subprocess.run(command.full(["claude", "--version"]), capture_output=True, text=True).stdout)
    cfg = defaults()
    brain = brains.make(cfg, "claude")
    start = time.monotonic()
    try:
        print("".join(brain.think("You answer with one word.\nNothing else.", "Say hello.")))
        good(False, "it says that nobody signed in")
    except brains.BrainError as e:
        good("claude auth login" in str(e), f"it says that nobody signed in ({time.monotonic() - start:.1f} s)", str(e))
    part("Claude Code uses it")
    exe = Path(sys.executable).parent / "Scripts" / "echodive.exe"
    print(subprocess.run("npm install -g @openai/codex", shell=True, capture_output=True, text=True).stdout[-300:])

    def shell(line):
        got = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", line],
                             capture_output=True, text=True, encoding="utf-8")  # fmt: skip
        print(">", line, "\n", got.stdout[-700:], got.stderr[-700:])
        return got.stdout

    for two in ("--", "'--'"):  # PowerShell keeps the first for itself when it starts a script
        shell(f'claude mcp add --scope user echodive {two} "{exe}" mcp')
        good(f"{exe} mcp" in shell("claude mcp list"), f"Claude Code knows it, with {two}")
        shell("claude mcp remove --scope user echodive")
        shell(f'codex mcp add echodive {two} "{exe}" mcp')
        good("echodive.exe" in shell("codex mcp list"), f"Codex knows it, with {two}")
        shell("codex mcp remove echodive")


def model():
    """The whole of it, as a person has it who has no account anywhere: a small model on this machine, without a
    graphics card, and orders that are written into the bar."""
    import echodive.win.app as win_app

    app = win_app.App()
    app.cfg["mode"] = "act"
    bar_ = app.bar
    api.user32.SetWindowDisplayAffinity(bar_.id, 0)
    text = lambda: next((e.text for e in hands.look().elements if e.role == "textarea"), "")  # noqa: E731

    def order(words, wants, seconds=230):
        start = time.monotonic()
        api.to_front(bar_.id)
        bar_.todo.put(bar_._take_the_keys)
        time.sleep(0.4)
        api.write(words)
        time.sleep(0.2)
        api.press([(0x0D, False)])
        got = until(wants, seconds)
        took = time.monotonic() - start
        until(lambda: app.diver.status == "ready", 60)
        good(got, f"{words!r} ({took:.1f} s)", app.diver.last_result)
        shot(re.sub(r"[^a-z]+", "-", words.lower())[:30])
        time.sleep(1)

    def you():
        try:
            part("the model starts")
            start = time.monotonic()
            until(lambda: app.diver.cfg and getattr(win_app.engine.ENGINE, "model", ""), 200)
            print(f"ready after {time.monotonic() - start:.1f} s:", win_app.engine.ENGINE.model, "|", app.status())
            time.sleep(2)
            part("orders")
            order("open Notepad and write hello", lambda: text() == "hello")
            print("Notepad says", repr(text()))
            order("change hello to good morning", lambda: "good morning" in text().lower() and "hello" not in text().lower())
            print("Notepad says", repr(text()))
            order("what is written in the note?", lambda: "good morning" in app.diver.last_result.lower())
            order("open the settings", lambda: hands.look().app == "Settings")
            order("go to Personalization", lambda: any("Background" in e.label for e in hands.look().elements))
            see("the settings, before they are closed")
            order("close the settings", lambda: hands.look().app != "Settings")
            order("open the calculator", lambda: hands.look().app == "Calculator")
            windows("at the end")
            for file in Path(os.environ["ECHODIVE_HOME"]).glob("journal*"):
                print(file.name, file.read_text(encoding="utf-8")[-9000:])
        except Exception:
            traceback.print_exc(file=sys.stdout)
            BAD.append("the model broke")
        finally:
            sys.stdout.flush()
            app.leave()

    threading.Thread(target=you, daemon=True).start()
    bar_.run()


def bat():
    """A double click on the file that starts it, as a person would do it."""
    part("Start Echodive.bat")
    file = Path("Start Echodive.bat").resolve()
    os.startfile(file)
    mine = lambda: [a for a in api.windows() if a.title == "Echodive" and a.kind.startswith("Tk")]  # noqa: E731
    start = time.monotonic()
    good(until(mine, 240), f"the bar is there ({time.monotonic() - start:.1f} s)")
    windows("with the bar")
    time.sleep(6)
    shot("bat")
    if there := mine():
        x, y, w, h = there[0].box
        print("the bar:", there[0].box)
        api.move(x + 120, y + h - 45)
        time.sleep(0.1)
        for event in api.LEFT:
            api.mouse(event)
            time.sleep(0.05)
        time.sleep(0.4)
        good(api.user32.GetForegroundWindow() == there[0].id, "a click in it takes the keys")
        api.write("open Notepad")
        time.sleep(0.3)
        api.press([(0x0D, False)])
        time.sleep(4)
        shot("bat-order")
        windows("after an order")


if __name__ == "__main__":
    faulthandler.dump_traceback_later(840 if sys.argv[1] == "model" else 340 if sys.argv[1] == "clicks" else 280, exit=True, file=sys.stdout)
    uia.start()
    windows("at the start")
    if os.environ.get("BIGGER"):
        as_a_laptop(int(os.environ["BIGGER"]))
    no_first_start()
    try:
        globals()[sys.argv[1]]()
    except Exception:
        traceback.print_exc(file=sys.stdout)
        BAD.append("the part broke")
        shot("broken")
        windows("when it broke")
    print(f"\n{len(BAD)} went wrong: {BAD}", flush=True)
    os._exit(0)
