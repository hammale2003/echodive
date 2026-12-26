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


