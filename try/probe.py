"""What can a program see and do on this Windows machine? Prints everything."""

import ctypes
import os
import socket
import subprocess
import sys
import time
import traceback
from ctypes import wintypes as w
from pathlib import Path

sys.coinit_flags = 0  # every thread may use what another one found
import comtypes  # noqa: E402
import comtypes.client  # noqa: E402

comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as U  # noqa: E402
from PIL import ImageGrab  # noqa: E402

user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
dwm, version = ctypes.WinDLL("dwmapi"), ctypes.WinDLL("version")
user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
print("dpi aware:", user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)))
SHOTS = Path("shots")
SHOTS.mkdir(exist_ok=True)
START = time.monotonic()


def part(name):
    def run(f):
        print(f"\n===== {name}  (at {time.monotonic() - START:.1f} s)", flush=True)
        try:
            f()
        except Exception:
            traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
        return f

    return run


def shot(name):
    ImageGrab.grab(all_screens=True).save(SHOTS / f"{name}.png")


# windows
ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)


def text_of(hwnd):
    buffer = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, buffer, 300)
    return buffer.value


def class_of(hwnd):
    buffer = ctypes.create_unicode_buffer(200)
    user32.GetClassNameW(hwnd, buffer, 200)
    return buffer.value


def pid_of(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def exe_of(pid):
    kernel32.OpenProcess.restype = w.HANDLE
    process = kernel32.OpenProcess(0x1000, False, pid)
    if not process:
        return ""
    buffer, size = ctypes.create_unicode_buffer(600), w.DWORD(600)
    kernel32.QueryFullProcessImageNameW(w.HANDLE(process), 0, buffer, ctypes.byref(size))
    kernel32.CloseHandle(w.HANDLE(process))
    return buffer.value


def described(exe):
    size = version.GetFileVersionInfoSizeW(exe, None)
    if not size:
        return ""
    data = ctypes.create_string_buffer(size)
    version.GetFileVersionInfoW(exe, 0, size, data)
    at, length = ctypes.c_void_p(), w.UINT()
    if not version.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(at), ctypes.byref(length)):
        return ""
    lang, code = ctypes.cast(at, ctypes.POINTER(w.WORD))[0], ctypes.cast(at, ctypes.POINTER(w.WORD))[1]
    if version.VerQueryValueW(
        data, f"\\StringFileInfo\\{lang:04x}{code:04x}\\FileDescription", ctypes.byref(at), ctypes.byref(length)
    ):
        return ctypes.wstring_at(at.value, length.value).rstrip("\0")
    return ""


def rect_of(hwnd):
    r = w.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def cloaked(hwnd):
    value = w.DWORD()
    dwm.DwmGetWindowAttribute(w.HWND(hwnd), 14, ctypes.byref(value), 4)
    return value.value


def windows(all=False):
    found = []

    def one(hwnd, _):
        if user32.IsWindowVisible(hwnd) and (all or not cloaked(hwnd)):
            found.append(hwnd)
        return True

    user32.EnumWindows(ENUM(one), 0)
    return found


def show_windows(all=False):
    front = user32.GetForegroundWindow()
    for hwnd in windows(all):
        exe = exe_of(pid_of(hwnd))
        print(
            f"  {'>' if hwnd == front else ' '} {hwnd:8} {class_of(hwnd)!r:42} {text_of(hwnd)[:50]!r:52} "
            f"{os.path.basename(exe)} ({described(exe)}) {rect_of(hwnd)} iconic={user32.IsIconic(hwnd)} "
            f"cloaked={cloaked(hwnd)}"
        )
    print("  foreground:", front, class_of(front) if front else None)


def wait_window(fits, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for hwnd in windows():
            if fits(hwnd):
                return hwnd
        time.sleep(0.1)
    return None


# keys
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", w.WORD), ("wScan", w.WORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("mouseData", w.DWORD), ("dwFlags", w.DWORD), ("time", w.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip


class UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", w.DWORD), ("u", UNION)]


def send(*inputs):
    array = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), array, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        print("  SendInput sent", sent, "of", len(inputs), "error", ctypes.get_last_error())


def key(vk=0, scan=0, flags=0):
    i = INPUT(type=1)
    i.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return i


def write(text):
    units = text.encode("utf-16-le")
    for n in range(0, len(units), 2):
        code = int.from_bytes(units[n : n + 2], "little")
        send(key(0, code, 4), key(0, code, 4 | 2))


def press(*codes):
    send(*[key(c) for c in codes], *[key(c, 0, 2) for c in reversed(codes)])


# the tree
uia = comtypes.CoCreateInstance(
    U.CUIAutomation8._reg_clsid_, interface=U.IUIAutomation2, clsctx=comtypes.CLSCTX_INPROC_SERVER
)
KINDS = {getattr(U, n): n[4:-13] for n in dir(U) if n.startswith("UIA_") and n.endswith("ControlTypeId")}
PATTERNS = {
    getattr(U, n): n[7:-19]
    for n in dir(U)
    if n.startswith("UIA_Is") and n.endswith("PatternAvailablePropertyId")
}
PROPS = [
    U.UIA_NamePropertyId, U.UIA_ControlTypePropertyId, U.UIA_BoundingRectanglePropertyId, U.UIA_IsEnabledPropertyId,
    U.UIA_IsOffscreenPropertyId, U.UIA_IsPasswordPropertyId, U.UIA_HasKeyboardFocusPropertyId,
    U.UIA_AutomationIdPropertyId, U.UIA_ClassNamePropertyId, U.UIA_FrameworkIdPropertyId, U.UIA_HelpTextPropertyId,
    U.UIA_ValueValuePropertyId, U.UIA_ValueIsReadOnlyPropertyId, U.UIA_ToggleToggleStatePropertyId,
    U.UIA_AcceleratorKeyPropertyId, U.UIA_AccessKeyPropertyId, U.UIA_IsKeyboardFocusablePropertyId,
    U.UIA_LocalizedControlTypePropertyId, U.UIA_AriaRolePropertyId,
    U.UIA_LegacyIAccessibleDefaultActionPropertyId,
]  # fmt: skip


def request(scope, patterns=True):
    r = uia.CreateCacheRequest()
    for p in PROPS:
        r.AddProperty(p)
    for p in PATTERNS if patterns else ():
        r.AddProperty(p)
    r.TreeScope = scope
    r.TreeFilter = uia.ControlViewCondition
    return r


def tree(hwnd, most=70, patterns=True, quiet=False):
    start = time.perf_counter()
    root = uia.ElementFromHandleBuildCache(hwnd, request(U.TreeScope_Subtree, patterns))
    read = time.perf_counter() - start
    rows, seen, off = [], 0, 0

    def walk(el, deep):
        nonlocal seen, off
        seen += 1
        off += bool(el.CachedIsOffscreen)
        if len(rows) < most:
            get = el.GetCachedPropertyValue
            r = el.CachedBoundingRectangle
            can = ",".join(n for p, n in PATTERNS.items() if patterns and get(p) is True)
            more = {
                "id": get(U.UIA_AutomationIdPropertyId), "class": get(U.UIA_ClassNamePropertyId),
                "value": str(get(U.UIA_ValueValuePropertyId) or "")[:60], "help": get(U.UIA_HelpTextPropertyId),
                "keys": get(U.UIA_AcceleratorKeyPropertyId), "aria": get(U.UIA_AriaRolePropertyId),
                "act": get(U.UIA_LegacyIAccessibleDefaultActionPropertyId),
            }  # fmt: skip
            rows.append(
                f"  {'  ' * deep}{KINDS.get(el.CachedControlType)} {(el.CachedName or '')[:60]!r} "
                f"({r.left},{r.top} {r.right - r.left}x{r.bottom - r.top})"
                f"{' OFF' if el.CachedIsOffscreen else ''}{' disabled' if not el.CachedIsEnabled else ''}"
                f"{' FOCUS' if el.CachedHasKeyboardFocus else ''} "
                + " ".join(f"{k}={v!r}" for k, v in more.items() if v)
                + f" [{can}]"
            )
        children = el.GetCachedChildren()
        for n in range(children.Length if children else 0):
            walk(children.GetElement(n), deep + 1)

    walk(root, 0)
    whole = time.perf_counter() - start
    print(f"  {seen} things, {off} off the screen. Asked in {read * 1000:.0f} ms, all read in {whole * 1000:.0f} ms")
    if not quiet:
        print("\n".join(rows))
    return root


def find(hwnd, kind, name=None):
    condition = uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, kind)
    if name:
        condition = uia.CreateAndCondition(condition, uia.CreatePropertyCondition(U.UIA_NamePropertyId, name))
    found = uia.ElementFromHandle(hwnd).FindFirst(U.TreeScope_Descendants, condition)
    return found or None


def pattern(el, id, kind):
    p = el.GetCurrentPattern(id)
    return p.QueryInterface(kind) if p else None


@part("the machine")
def machine():
    print(sys.version, sys.getwindowsversion())
    session = w.DWORD()
    kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
    print("session", session.value, "active console session", kernel32.WTSGetActiveConsoleSessionId())
    print("screen", user32.GetSystemMetrics(0), user32.GetSystemMetrics(1), "dpi", user32.GetDpiForSystem())
    print("AF_UNIX", hasattr(socket, "AF_UNIX"), "admin", ctypes.windll.shell32.IsUserAnAdmin())
    show_windows(all=True)
    shot("0-start")


NOTE = 0


@part("notepad")
def notepad():
    global NOTE
    start = time.perf_counter()
    subprocess.Popen(["notepad.exe"])
    NOTE = wait_window(lambda h: class_of(h) == "Notepad")
    print("  came after", round(time.perf_counter() - start, 2), "s")
    time.sleep(1.5)
    show_windows()
    tree(NOTE)
    user32.SetForegroundWindow(NOTE)
    time.sleep(0.3)
    print("  in front:", user32.GetForegroundWindow() == NOTE)
    write("hello é ü 你好 😀 “quotes”")
    time.sleep(0.5)
    field = find(NOTE, U.UIA_DocumentControlTypeId) or find(NOTE, U.UIA_EditControlTypeId)
    if field:
        value = pattern(field, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
        text = pattern(field, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
        print("  value:", repr(value.CurrentValue) if value else None)
        print("  text:", repr(text.DocumentRange.GetText(-1)) if text else None)
    shot("1-notepad")


@part("a menu of notepad")
def menu():
    bar = [find(NOTE, U.UIA_MenuItemControlTypeId, name) for name in ("File", "Edit")]
    el = bar[0] or find(NOTE, U.UIA_ButtonControlTypeId, "File")
    print("  File is", el and KINDS.get(el.CurrentControlType))
    if not el:
        return
    unfold = pattern(el, U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern)
    start = time.perf_counter()
    if unfold:
        unfold.Expand()
    else:
        pattern(el, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
    print("  opened in", round(time.perf_counter() - start, 2), "s, with", "Expand" if unfold else "Invoke")
    time.sleep(0.7)
    show_windows()
    tree(NOTE, 60)
    for hwnd in windows():
        if class_of(hwnd) in ("#32768", "Microsoft.UI.Content.PopupWindowSiteBridge", "Xaml_WindowedPopupClass"):
            print("  a menu window of its own:")
            tree(hwnd, 40)
    shot("2-menu")
    press(0x1B)
    time.sleep(0.3)


@part("close notepad with text in it")
def close():
    user32.PostMessageW(NOTE, 0x0010, 0, 0)
    time.sleep(1.2)
    show_windows()
    box = wait_window(lambda h: class_of(h) == "#32770", 2)
    tree(box or NOTE, 60)
    shot("3-save")
    press(0x1B)
    subprocess.run(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True)


PAGE = """<!doctype html><title>Test page</title><h1>Shop</h1><nav aria-label="Main"><ul>%s</ul></nav>
<p>Some words to read. The price is 12 euros.</p>
<label>Name <input id=n></label> <label>Secret <input type=password value=abc></label>
<label><input type=checkbox> I agree</label> <label><input type=radio name=r> Blue</label>
<label>Size <select><option>Small<option>Large</select></label>
<label>Volume <input type=range min=0 max=50 value=10></label>
<label>Message <textarea rows=3></textarea></label>
<div contenteditable role=textbox aria-label="Body" aria-multiline=true>Dear all</div>
<button onclick="document.querySelector('#out').textContent='Pressed '+document.querySelector('#n').value">Send it</button>
<div id=out>Nothing yet</div><div id=big></div>
<script>if(location.hash=='#big'){let s='';for(let i=0;i<3000;i++)s+='<a href="#x'+i+'">Link '+i+'</a> <span>text '+i+'</span><br>';
document.querySelector('#big').innerHTML=s}</script>""" % "".join(f'<li><a href="#p{n}">Page {n}</a>' for n in range(6))


def browser(name, exe, *flags):
    if not exe or not os.path.exists(exe):
        print("  not here:", exe)
        return
    page = Path("page.html").resolve()
    page.write_text(PAGE, encoding="utf-8")
    subprocess.Popen([exe, *flags, page.as_uri()])
    hwnd = wait_window(lambda h: "Test page" in text_of(h), 40)
    print("  window:", hwnd)
    if not hwnd:
        show_windows()
        return shot(f"4-{name}-none")
    time.sleep(1)
    tree(hwnd, 5)
    time.sleep(1.5)
    tree(hwnd, 90)
    user32.SetForegroundWindow(hwnd)
    field = find(hwnd, U.UIA_EditControlTypeId, "Name")
    print("  field Name:", bool(field))
    if field:
        field.SetFocus()
        time.sleep(0.2)
        write("Ann")
        time.sleep(0.3)
        print("  written:", repr(pattern(field, U.UIA_ValuePatternId, U.IUIAutomationValuePattern).CurrentValue))
    button = find(hwnd, U.UIA_ButtonControlTypeId, "Send it")
    if button:
        start = time.perf_counter()
        pattern(button, U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
        print("  invoke took", round(time.perf_counter() - start, 3), "s")
        time.sleep(0.5)
        print("  it says:", [t for t in ("Pressed Ann", "Nothing yet") if find(hwnd, U.UIA_TextControlTypeId, t)])
    shot(f"4-{name}")
    subprocess.Popen([exe, *flags, page.as_uri() + "#big"])
    time.sleep(3)
    hwnd = wait_window(lambda h: "Test page" in text_of(h), 5)
    for _ in range(2):
        tree(hwnd, 0, quiet=True)
        tree(hwnd, 0, patterns=False, quiet=True)
    shot(f"5-{name}-big")


def where(*places):
    roots = [os.environ.get(n, "") for n in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return next((p for r in roots for place in places if os.path.exists(p := os.path.join(r, place))), None)


@part("edge")
def edge():
    folder = os.path.abspath("edge-profile")
    browser("edge", where(r"Microsoft\Edge\Application\msedge.exe"), "--no-first-run", f"--user-data-dir={folder}")
    subprocess.run(["taskkill", "/f", "/im", "msedge.exe"], capture_output=True)


@part("chrome")
def chrome():
    folder = os.path.abspath("chrome-profile")
    browser(
        "chrome", where(r"Google\Chrome\Application\chrome.exe"), "--no-first-run", "--no-default-browser-check",
        f"--user-data-dir={folder}",
    )  # fmt: skip
    subprocess.run(["taskkill", "/f", "/im", "chrome.exe"], capture_output=True)


@part("firefox")
def firefox():
    browser("firefox", where(r"Mozilla Firefox\firefox.exe"))
    subprocess.run(["taskkill", "/f", "/im", "firefox.exe"], capture_output=True)


@part("settings")
def settings():
    os.startfile("ms-settings:display")
    time.sleep(5)
    show_windows()
    hwnd = user32.GetForegroundWindow()
    tree(hwnd, 90)
    shot("6-settings")
    user32.PostMessageW(hwnd, 0x0010, 0, 0)


@part("explorer")
def explorer():
    subprocess.Popen(["explorer.exe", os.environ["USERPROFILE"]])
    hwnd = wait_window(lambda h: class_of(h) == "CabinetWClass", 15)
    time.sleep(2)
    show_windows()
    if hwnd:
        tree(hwnd, 110)
    shot("7-explorer")
    if hwnd:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)


@part("the apps")
def apps():
    start = time.perf_counter()
    shell = comtypes.client.CreateObject("Shell.Application")
    folder = shell.NameSpace("shell:AppsFolder")
    items = folder.Items()
    found = [(items.Item(n).Name, items.Item(n).Path) for n in range(items.Count)]
    print(f"  {len(found)} in {time.perf_counter() - start:.2f} s")
    for name, path in found:
        print(f"  {name!r:50} {path}")


@part("a window of our own")
def ours():
    import threading
    import tkinter as tk

    root = tk.Tk()
    root.attributes("-topmost", True)
    root.geometry("500x60+200+20")
    entry = tk.Entry(root)
    entry.pack(fill="x")
    result = []

    def work():
        time.sleep(1)
        print("  our window:", class_of(user32.GetForegroundWindow()), text_of(user32.GetForegroundWindow()))
        print("  hotkey win+alt+e:", user32.RegisterHotKey(None, 1, 8 | 1, ord("E")), ctypes.get_last_error())
        press(0x5B, 0x12, 0x45)
        message = w.MSG()
        end = time.monotonic() + 2
        while time.monotonic() < end:
            if user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1) and message.message == 0x0312:
                print("  the hotkey came")
                break
            time.sleep(0.02)
        root.after(0, entry.focus_force)
        time.sleep(0.3)
        write("open Notepad é")
        time.sleep(0.4)
        shot("8-ours")
        root.after(0, lambda: result.append(entry.get()))
        time.sleep(0.3)
        root.after(0, root.destroy)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    print("  typed in it:", result)
