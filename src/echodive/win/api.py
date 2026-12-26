"""The few calls to Windows itself: its windows, the mouse, the keys and the programs that run.

Nothing here knows what Echodive wants. A window can be gone at any moment, so what cannot be answered is empty."""

import ctypes
import functools
import os
import time
from ctypes import POINTER, byref
from ctypes import wintypes as w
from dataclasses import dataclass


class _Input(ctypes.Structure):
    class Any(ctypes.Union):
        class Key(ctypes.Structure):
            _fields_ = [("code", w.WORD), ("place", w.WORD), ("how", w.DWORD), ("time", w.DWORD),
                        ("extra", ctypes.c_size_t)]  # fmt: skip

        class Mouse(ctypes.Structure):
            _fields_ = [("x", w.LONG), ("y", w.LONG), ("data", w.DWORD), ("how", w.DWORD), ("time", w.DWORD),
                        ("extra", ctypes.c_size_t)]  # fmt: skip

        _fields_ = [("key", Key), ("mouse", Mouse)]

    _anonymous_ = ("any",)
    _fields_ = [("kind", w.DWORD), ("any", Any)]


class _LastInput(ctypes.Structure):
    _fields_ = [("size", w.UINT), ("at", w.DWORD)]


class _Program(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("used", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
                ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("speed", w.LONG),
                ("flags", w.DWORD), ("exe", w.WCHAR * 260)]  # fmt: skip


class _Focus(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("flags", w.DWORD), ("active", w.HWND), ("focus", w.HWND), ("capture", w.HWND),
                ("menu", w.HWND), ("moving", w.HWND), ("caret", w.HWND), ("place", w.RECT)]  # fmt: skip


ENUM = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(w.BOOL, w.HWND, w.LPARAM)


class _Dll:
    """A library of Windows. It is opened at the first call, so this file can be read on any computer."""

    def __init__(self, name, **calls):
        self.name, self.calls, self.dll = name, calls, None

    def __getattr__(self, call):
        if call not in self.calls:
            raise AttributeError(call)
        self.dll = self.dll or ctypes.WinDLL(self.name, use_last_error=True)
        f = getattr(self.dll, call)
        f.restype, *f.argtypes = self.calls[call]
        setattr(self, call, f)
        return f


user32 = _Dll(
    "user32",
    EnumChildWindows=(w.BOOL, w.HWND, ENUM, w.LPARAM),
    EnumWindows=(w.BOOL, ENUM, w.LPARAM),
    FindWindowExW=(w.HWND, w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR),
    GetAncestor=(w.HWND, w.HWND, w.UINT),
    GetAsyncKeyState=(w.SHORT, ctypes.c_int),
    GetClassNameW=(ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
    GetCursorPos=(w.BOOL, POINTER(w.POINT)),
    GetDoubleClickTime=(w.UINT,),
    GetDpiForWindow=(w.UINT, w.HWND),
    GetForegroundWindow=(w.HWND,),
    GetGUIThreadInfo=(w.BOOL, w.DWORD, POINTER(_Focus)),
    GetKeyNameTextW=(ctypes.c_int, w.LONG, w.LPWSTR, ctypes.c_int),
    GetLastInputInfo=(w.BOOL, POINTER(_LastInput)),
    GetMessageW=(ctypes.c_int, POINTER(w.MSG), w.HWND, w.UINT, w.UINT),
    GetSystemMetrics=(ctypes.c_int, ctypes.c_int),
    GetWindowLongW=(w.LONG, w.HWND, ctypes.c_int),
    GetWindowRect=(w.BOOL, w.HWND, POINTER(w.RECT)),
    GetWindowTextW=(ctypes.c_int, w.HWND, w.LPWSTR, ctypes.c_int),
    GetWindowThreadProcessId=(w.DWORD, w.HWND, POINTER(w.DWORD)),
    IsIconic=(w.BOOL, w.HWND),
    IsWindow=(w.BOOL, w.HWND),
    IsWindowVisible=(w.BOOL, w.HWND),
    IsZoomed=(w.BOOL, w.HWND),
    MapVirtualKeyW=(w.UINT, w.UINT, w.UINT),
    PostMessageW=(w.BOOL, w.HWND, w.UINT, w.WPARAM, w.LPARAM),
    RegisterHotKey=(w.BOOL, w.HWND, ctypes.c_int, w.UINT, w.UINT),
    SendInput=(w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_int),
    SendMessageTimeoutW=(w.LPARAM, w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p, w.UINT, w.UINT, POINTER(ctypes.c_size_t)),
    SetCursorPos=(w.BOOL, ctypes.c_int, ctypes.c_int),
    SetForegroundWindow=(w.BOOL, w.HWND),
    SetLayeredWindowAttributes=(w.BOOL, w.HWND, w.DWORD, w.BYTE, w.DWORD),
    SetProcessDpiAwarenessContext=(w.BOOL, ctypes.c_void_p),
    SetWindowDisplayAffinity=(w.BOOL, w.HWND, w.DWORD),
    SetWindowLongW=(w.LONG, w.HWND, ctypes.c_int, w.LONG),
    ShowWindow=(w.BOOL, w.HWND, ctypes.c_int),
    SystemParametersInfoW=(w.BOOL, w.UINT, w.UINT, ctypes.c_void_p, w.UINT),
    VkKeyScanW=(w.SHORT, w.WCHAR),
    WindowFromPoint=(w.HWND, w.POINT),
)
kernel32 = _Dll(
    "kernel32",
    CloseHandle=(w.BOOL, w.HANDLE),
    CreateToolhelp32Snapshot=(w.HANDLE, w.DWORD, w.DWORD),
    GetApplicationUserModelId=(w.LONG, w.HANDLE, POINTER(w.UINT), w.LPWSTR),
    GetConsoleWindow=(w.HWND,),
    GetProcessTimes=(w.BOOL, w.HANDLE, *[POINTER(ctypes.c_uint64)] * 4),
    GetTickCount=(w.DWORD,),
    OpenProcess=(w.HANDLE, w.DWORD, w.BOOL, w.DWORD),
    Process32FirstW=(w.BOOL, w.HANDLE, POINTER(_Program)),
    Process32NextW=(w.BOOL, w.HANDLE, POINTER(_Program)),
    QueryFullProcessImageNameW=(w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, POINTER(w.DWORD)),
)
advapi32 = _Dll(
    "advapi32",
    GetSidSubAuthority=(POINTER(w.DWORD), ctypes.c_void_p, w.DWORD),
    GetSidSubAuthorityCount=(POINTER(ctypes.c_ubyte), ctypes.c_void_p),
    GetTokenInformation=(w.BOOL, w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, POINTER(w.DWORD)),
    OpenProcessToken=(w.BOOL, w.HANDLE, w.DWORD, POINTER(w.HANDLE)),
)
dwmapi = _Dll(
    "dwmapi",
    DwmGetWindowAttribute=(w.LONG, w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD),
    DwmSetWindowAttribute=(w.LONG, w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD),
)
version = _Dll(
    "version",
    GetFileVersionInfoSizeW=(w.DWORD, w.LPCWSTR, ctypes.c_void_p),
    GetFileVersionInfoW=(w.BOOL, w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p),
    VerQueryValueW=(w.BOOL, ctypes.c_void_p, w.LPCWSTR, POINTER(ctypes.c_void_p), POINTER(w.UINT)),
)

FRAME, INSIDE = "ApplicationFrameWindow", "Windows.UI.Core.CoreWindow"  # an app of the Store, and what it draws in it
DESKTOP = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")  # the desktop and the taskbar
FIREFOX = "MozillaWindowClass"  # and Thunderbird
PAGES = ("Chrome_RenderWidgetHostHWND", FIREFOX)  # where a page is shown, or what an app makes of one
UNSEEN = (*DESKTOP, "DummyDWMListenerWindow", "EdgeUiInputTopWndClass", "PseudoConsoleWindow", "WindowsDashboard",
          "tooltips_class32", "TaskListThumbnailWnd", "ForegroundStaging")  # fmt: skip
ON_TOP, ASIDE = 0x8, 0x80 | 0x8000000 | 0x20  # styles: above all others, and a tool, a list or a drawing on the screen
CLOAKED, AS_SEEN, CORNERS = 14, 9, 33  # hidden although it says that it is there, its edges without the shadow, ...
SMALLEST, AN_ICON = 10, 60  # pixels of a menu, and of a window that you can work in
CLOSE, RESTORE = 0x10, 9
TEXT, LENGTH, MARKED, MARK, COMES_INTO_VIEW, PUT = 0xD, 0xE, 0xB0, 0xB1, 0xB7, 0xC2  # what a field is asked
ANSWERS, TAKES_IN = 500, 5000  # milliseconds that it has for an answer, and for a long text
IN_FRONT = 0.8  # seconds that a window may need to come to the front
KEY, MOUSE = 1, 0  # kinds of input
FAR, UP, A_LETTER = 0x1, 0x2, 0x4  # of a key: with the arrows and not with the numbers, let go, and no key but a letter
MOVES, LEFT, RIGHT, WHEEL = 0x1, (0x2, 0x4), (0x8, 0x10), 0x800  # of the mouse: down and up
NOTCH = 120  # how Windows counts one step of a wheel
HELD = 0.04  # seconds that a shortcut is held
A_MOMENT = 60  # milliseconds after our own last input that still belong to it
ESCAPE = 0x1B
MAY_ASK, NOT_YOURS, LEVEL = 0x1000, 5, 25

_ours = {"input": 0, "escape": 0.0}  # when we used the mouse or the keys last, and when we pressed Escape


@dataclass(frozen=True)
class Window:
    id: int
    pid: int  # of the program that fills it
    kind: str  # its class, as Windows calls it
    title: str
    box: tuple  # as you see it, in pixels of the screen
    on_top: bool = False  # above all others, also when you work in another one
    aside: bool = False  # a tool, a list or a drawing, and nothing you work in
    away: bool = False  # on another desktop, or an app of the Store that sleeps


# windows
def _text(call, window, most=300):
    letters = ctypes.create_unicode_buffer(most)
    call(window, letters, most)
    return letters.value


def title_of(window):
    return _text(user32.GetWindowTextW, window)


def kind_of(window):
    return _text(user32.GetClassNameW, window)


def owner_of(window):
    """The program that a window belongs to."""
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(window, byref(pid))
    return pid.value


def _filled_by(window, kind):
    """The same, but all apps of the Store have their frame from one program."""
    inside = user32.FindWindowExW(window, None, INSIDE, None) if kind == FRAME else None
    return owner_of(inside or window)


def _asked(window, what, answer):
    size = ctypes.sizeof(answer)
    return answer if dwmapi.DwmGetWindowAttribute(window, what, byref(answer), size) == 0 else None


def all_screens():
    """The box around all your screens. The second one may be on the left, and then it begins below zero."""
    return tuple(user32.GetSystemMetrics(what) for what in (76, 77, 78, 79))


def free_screen():
    """(left, top, right, bottom) of your main screen, without the taskbar."""
    box = w.RECT()
    user32.SystemParametersInfoW(0x30, 0, byref(box), 0)
    return box.left, box.top, box.right, box.bottom


def round_corners(window, how):
    """Windows 11 can do that. Windows 10 does not know the question."""
    dwmapi.DwmSetWindowAttribute(window, CORNERS, byref(w.DWORD(how)), 4)


def box_of(window):
    box = _asked(window, AS_SEEN, w.RECT())
    if box is None or box.right <= box.left:
        box = w.RECT()
        user32.GetWindowRect(window, byref(box))
    return box.left, box.top, box.right - box.left, box.bottom - box.top


def _look(window, folded=False):
    """What Windows says about one window, or None when you cannot see it."""
    kind = kind_of(window)
    if not user32.IsWindowVisible(window) or kind in UNSEEN:
        return None
    hidden = _asked(window, CLOAKED, w.DWORD())
    away = bool(hidden and hidden.value)
    if not folded and (user32.IsIconic(window) or away):
        return None
    box, style = box_of(window), user32.GetWindowLongW(window, -20)
    if not folded and min(box[2:]) < SMALLEST:
        return None
    pid, on_top, aside = _filled_by(window, kind), bool(style & ON_TOP), bool(style & ASIDE)
    return Window(window, pid, kind, title_of(window), box, on_top, aside, away)


def windows(folded=False):
    """What is on the screen now, the top one first. The windows of Echodive are not in it. `folded`: also those that
    are only in the taskbar."""
    found, here = [], user32.GetForegroundWindow()

    @ENUM
    def one(window, _):
        found.append(window)
        return True

    user32.EnumWindows(one, 0)
    if here and here not in found:  # the Start menu and the search are not in that list
        found.insert(0, here)
    return [seen for window in found if (seen := _look(window, folded)) and seen.pid != os.getpid()]


def front():
    """The window that you work in: the one that gets the keys, or the first one behind the bar of Echodive."""
    here = user32.GetForegroundWindow()
    there = [window for window in windows() if min(window.box[2:]) > AN_ICON]
    usual = [window for window in there if not window.aside]
    ways = ([a for a in there if a.id == here], [a for a in usual if not a.on_top], usual)
    return next((found[0] for found in ways if found), None)


def above(window):
    """The menus and lists that this program shows above it now, the top one first."""
    found = []
    for other in windows():
        if other.id == window.id:
            return found
        if other.pid == window.pid:
            found.append(other)
    return []


def windows_of(pids):
    """The windows that these programs have on the screen now."""
    return {window.id for window in windows() if window.pid in pids and min(window.box[2:]) > AN_ICON}


def has_a_page(window):
    """Does it show a page? Also when nobody says yet what is on it."""
    kinds = [kind_of(window)]

    @ENUM
    def one(part, _):
        if user32.IsWindowVisible(part):
            kinds.append(kind_of(part))
        return True

    user32.EnumChildWindows(window, one, 0)
    return any(kind in PAGES for kind in kinds)


def is_there(window):
    return bool(user32.IsWindow(window))


def is_on_top(window):
    """Does it get the keys?"""
    return user32.GetForegroundWindow() == window


def is_large(window):
    """Does it fill the screen? Then its button makes it small again."""
    return bool(user32.IsZoomed(window))


def scale(window):
    """How much bigger than usual your screen shows it: 1.5 on many laptops."""
    return (user32.GetDpiForWindow(window) or 96) / 96


# fields that are a window of their own, as in the first programs for Windows
def has_lines(field):
    """Is there room for more than one line in this old field?"""
    return bool(user32.GetWindowLongW(field, -16) & 0x4)


def _asks(field, what, size=0, answer=None, within=ANSWERS):
    """The number that it answers, or None when its program does not answer in time."""
    got = ctypes.c_size_t()
    return got.value if user32.SendMessageTimeoutW(field, what, size, answer, 0x2, within, byref(got)) else None


def is_field(window):
    """Is it such a field? Any other window would say its title, and a rich one counts its letters in another way."""
    kind = kind_of(window).lower()
    return "edit" in kind and "rich" not in kind


def written_in(field, most):
    """What is written in it, or None when it does not say."""
    if (length := _asks(field, LENGTH)) is None:
        return None
    letters = ctypes.create_unicode_buffer(min(length, most) + 1)
    return letters.value if _asks(field, TEXT, len(letters), letters) is not None else None


def marked_in(field):
    """(first, last) of what is marked in it, as it counts itself, or None. The cursor alone marks nothing."""
    first, last = w.DWORD(), w.DWORD()
    said = _asks(field, MARKED, ctypes.addressof(first), byref(last))
    return (first.value, last.value) if said is not None else None


def mark_in(field, first, last):
    _asks(field, MARK, first, ctypes.c_void_p(last))
    _asks(field, COMES_INTO_VIEW)


def is_rich(window):
    """Is it a field with colors and pictures, such as that of the Notepad in Windows 11?"""
    return bool(window) and "richedit" in kind_of(window).lower()


def put_in(field, text):
    """Write this where its cursor is, in place of what is marked. ctrl+z takes it away again. False when its program
    does not answer."""
    done = _asks(field, PUT, 1, ctypes.c_wchar_p(text.replace("\n", "\r\n")), TAKES_IN)
    _asks(field, COMES_INTO_VIEW)
    return done is not None


def to_front(window):
    """Give a window the keys. Windows allows that only to the program that had the last input, so a move of the mouse
    by nothing goes first."""
    if user32.IsIconic(window):
        user32.ShowWindow(window, RESTORE)
    end = time.monotonic() + IN_FRONT
    while not is_on_top(window):
        if time.monotonic() > end:
            return False
        send(_Input(kind=MOUSE))
        user32.SetForegroundWindow(window)
        time.sleep(0.02)
    return True


def close(window):
    """As its own button does it, so the app saves or asks what it has to."""
    user32.PostMessageW(window, CLOSE, 0, 0)


def window_at(x, y):
    """The whole window at a point of the screen, or None."""
    part = user32.WindowFromPoint(w.POINT(round(x), round(y)))
    return user32.GetAncestor(part, 2) if part else None


def state(window):
    """What costs nothing to ask: which part of it gets the keys, and whether a menu is open."""
    info = _Focus(size=ctypes.sizeof(_Focus))
    user32.GetGUIThreadInfo(user32.GetWindowThreadProcessId(window, None), byref(info))
    return info.focus, info.menu, info.flags & ~1  # without the cursor, which blinks


# the mouse and the keys
def send(*inputs):
    """All at once, so nothing you do yourself comes between them."""
    if not inputs:
        return
    sent = user32.SendInput(len(inputs), (_Input * len(inputs))(*inputs), ctypes.sizeof(_Input))
    _ours["input"] = kernel32.GetTickCount()
    if sent != len(inputs):  # a question of Windows itself, or the locked screen
        raise RuntimeError("Windows does not let Echodive use the mouse and the keys now")


def _key(code=0, place=0, how=0):
    event = _Input(kind=KEY)
    event.key = _Input.Any.Key(code, place, how, 0, 0)
    return event


def press(codes):
    """Press these keys together: (the code of a key, whether it stands with the arrows). A shortcut is held for a
    moment, as your hand does it: the Notepad of Windows 11 once wrote an a, because ctrl was up again already."""
    down = [_key(code, user32.MapVirtualKeyW(code, 0), FAR if far else 0) for code, far in codes]
    up = [_key(code, user32.MapVirtualKeyW(code, 0), UP | (FAR if far else 0)) for code, far in reversed(codes)]
    if any(code == ESCAPE for code, _ in codes):
        _ours["escape"] = time.monotonic()
    if len(codes) == 1:
        return send(*down, *up)
    try:
        send(*down)
        time.sleep(HELD)
    finally:
        send(*up)


def write(text):
    """Letters, whatever keyboard you have. A smiley is two of them for Windows."""
    units = text.encode("utf-16-le")
    letters = [int.from_bytes(units[n : n + 2], "little") for n in range(0, len(units), 2)]
    send(*[_key(0, letter, A_LETTER | up) for letter in letters for up in (0, UP)])


def mouse(how, data=0):
    event = _Input(kind=MOUSE)
    event.mouse = _Input.Any.Mouse(0, 0, data & 0xFFFFFFFF, how, 0, 0)
    send(event)


def move(x, y):
    user32.SetCursorPos(round(x), round(y))
    mouse(MOVES)  # some apps only see a mouse that moves by itself


def pointer():
    """Where your mouse is."""
    at = w.POINT()
    user32.GetCursorPos(byref(at))
    return at.x, at.y


def last_used():
    """When you used the mouse or the keyboard last, or 0 when the last input was our own."""
    last = _LastInput(size=ctypes.sizeof(_LastInput))
    user32.GetLastInputInfo(byref(last))
    after = (last.at - _ours["input"]) & 0xFFFFFFFF  # this clock begins again after 49 days
    if _ours["input"] and (after <= A_MOMENT or after > 1 << 31):
        return 0.0
    return time.monotonic() - ((kernel32.GetTickCount() - last.at) & 0xFFFFFFFF) / 1000


def escape_is_down():
    """Do you hold Escape? The one that we press ourselves does not count."""
    return bool(user32.GetAsyncKeyState(ESCAPE) & 0x8000) and time.monotonic() - _ours["escape"] > 0.3


def in_pixels():
    """Before the first window: every place is counted in real pixels, also on a screen that shows all of it bigger."""
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))


# programs
def exe_of(pid):
    """The file of a program that runs, or an empty string."""
    program = kernel32.OpenProcess(MAY_ASK, False, pid)
    if not program:
        return ""
    path, size = ctypes.create_unicode_buffer(1000), w.DWORD(1000)
    kernel32.QueryFullProcessImageNameW(program, 0, path, byref(size))
    kernel32.CloseHandle(program)
    return path.value


@functools.lru_cache(maxsize=200)
def called(exe):
    """The name that a program gives itself: "Notepad" for notepad.exe."""
    size = version.GetFileVersionInfoSizeW(exe, None) if exe else 0
    facts, at, length = ctypes.create_string_buffer(size or 1), ctypes.c_void_p(), w.UINT()
    if not size or not version.GetFileVersionInfoW(exe, 0, size, facts):
        return ""
    if not version.VerQueryValueW(facts, "\\VarFileInfo\\Translation", byref(at), byref(length)) or length.value < 4:
        return ""
    language, letters = ctypes.cast(at, POINTER(w.WORD))[:2]
    name = f"\\StringFileInfo\\{language:04x}{letters:04x}\\FileDescription"
    if not version.VerQueryValueW(facts, name, byref(at), byref(length)) or not length.value:
        return ""
    return ctypes.wstring_at(at.value, length.value).partition("\0")[0].strip()


def store_id(pid):
    """How Windows calls an app of the Store, or an empty string for any other program."""
    program = kernel32.OpenProcess(MAY_ASK, False, pid)
    if not program:
        return ""
    name, size = ctypes.create_unicode_buffer(300), w.UINT(300)
    code = kernel32.GetApplicationUserModelId(program, byref(size), name)
    kernel32.CloseHandle(program)
    return name.value if code == 0 else ""


def _began(pid):
    """When a program was started, or 0 when we may not ask."""
    program, began, other = kernel32.OpenProcess(MAY_ASK, False, pid), ctypes.c_uint64(), ctypes.c_uint64()
    if program:
        kernel32.GetProcessTimes(program, byref(began), byref(other), byref(other), byref(other))
        kernel32.CloseHandle(program)
    return began.value


@functools.lru_cache(maxsize=1)
def we_run_in():
    """The programs that Echodive was started from, such as the Terminal. They cannot end without ending it too."""
    seen, parents, names = kernel32.CreateToolhelp32Snapshot(0x2, 0), {}, {}
    program = _Program(size=ctypes.sizeof(_Program))
    more = kernel32.Process32FirstW(seen, byref(program))
    while more:
        parents[program.pid], names[program.pid] = program.parent, program.exe.lower()
        more = kernel32.Process32NextW(seen, byref(program))
    kernel32.CloseHandle(seen)
    above, pid = set(), os.getpid()
    while pid in parents and pid not in above and names[pid] != "explorer.exe":  # that one shows the desktop
        above.add(pid)
        started_by = parents[pid]
        if _began(started_by) > _began(pid):
            break  # that one has ended, and a younger program has its number now
        pid = started_by
    if console := kernel32.GetConsoleWindow():
        above.add(owner_of(user32.GetAncestor(console, 3) or console))  # a tab belongs to the window of the Terminal
    return above


def _level(pid):
    """How much a program may do: more when it was started as administrator. None when we may not even ask."""
    program, token = kernel32.OpenProcess(MAY_ASK, False, pid), w.HANDLE()
    if not program:
        return None if ctypes.get_last_error() == NOT_YOURS else 0
    opened = advapi32.OpenProcessToken(program, 0x8, byref(token))
    refused = not opened and ctypes.get_last_error() == NOT_YOURS
    kernel32.CloseHandle(program)
    if not opened:
        return None if refused else 0
    size = w.DWORD()
    advapi32.GetTokenInformation(token, LEVEL, None, 0, byref(size))
    answer = ctypes.create_string_buffer(size.value or 1)
    known = advapi32.GetTokenInformation(token, LEVEL, answer, size, byref(size))
    kernel32.CloseHandle(token)
    if not known:
        return 0
    name = ctypes.cast(answer, POINTER(ctypes.c_void_p))[0]
    last = advapi32.GetSidSubAuthorityCount(name)[0] - 1
    return advapi32.GetSidSubAuthority(name, last)[0]


def may_touch(pid):
    """Windows keeps the mouse and the keys of others away from a program that runs as administrator."""
    level = _level(pid)
    return level is not None and level <= (_level(os.getpid()) or 0)
