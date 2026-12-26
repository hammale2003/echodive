"""The second trial: apps by name, big pages, Firefox, menus of a right click, languages, keys, pictures."""

import sys

sys.path.insert(0, "try")
from helpers import *  # noqa: F403
import helpers  # noqa: F401
import winreg
import threading

PAGE = """<!doctype html><title>Test page</title><h1>Shop</h1>
<label>Name <input id=n></label> <label>Find <input type=search></label> <label>Secret <input type=password value=abc></label>
<label>Message <textarea rows=3>one
two</textarea></label>
<div contenteditable role=textbox aria-label="Body" aria-multiline=true><div>Dear all</div><div>second line</div></div>
<input value=fixed readonly aria-label=Fixed>
<button>Send it</button><div role=button tabindex=0 onclick="1">A div button</div>
<ul role=listbox aria-label=Choices><li role=option aria-selected=true>Red<li role=option>Green</ul>
<div role=slider tabindex=0 aria-valuenow=42 aria-valuemin=0 aria-valuemax=634 aria-valuetext="0 minutes 42 seconds of 10 minutes 34 seconds" aria-label="Seek slider" style="width:300px;height:12px;background:#ccc"></div>
<div id=big></div>
<script>if(location.hash=='#big'){let s='';for(let i=0;i<3000;i++)s+='<a href="#x'+i+'">Link '+i+'</a> <span>text '+i+'</span><br>';
document.querySelector('#big').innerHTML=s}</script>"""


@part("app names")
def names():
    shell = comtypes.client.CreateObject("Shell.Application", dynamic=True)
    start = time.perf_counter()
    items = shell.NameSpace("shell:AppsFolder").Items()
    print("  count", items.Count)
    rows = []
    for n in range(items.Count):
        item = items.Item(n)
        rows.append((item.Name, item.Path, item))
    print(f"  names and paths in {time.perf_counter() - start:.2f} s")
    start = time.perf_counter()
    for name, path, item in rows:
        more = {}
        for prop in ("System.Link.TargetParsingPath", "System.AppUserModel.PackageInstallPath", "System.AppUserModel.PackageFamilyName"):
            try:
                more[prop.rsplit(".", 1)[1]] = item.ExtendedProperty(prop)
            except Exception as e:
                more[prop.rsplit(".", 1)[1]] = f"ERR {type(e).__name__} {str(e)[:60]}"
        print(f"  {name!r:45} {path!r:80} {more}")
    print(f"  the properties in {time.perf_counter() - start:.2f} s")


@part("browsers in the registry")
def registered():
    for root, label in ((winreg.HKEY_LOCAL_MACHINE, "HKLM"), (winreg.HKEY_CURRENT_USER, "HKCU")):
        for base in (r"SOFTWARE\Clients\StartMenuInternet", r"SOFTWARE\WOW6432Node\Clients\StartMenuInternet"):
            try:
                key = winreg.OpenKey(root, base)
            except OSError as e:
                print("  none", label, base, e)
                continue
            for n in range(winreg.QueryInfoKey(key)[0]):
                name = winreg.EnumKey(key, n)
                try:
                    command = winreg.QueryValue(key, name + r"\shell\open\command")
                except OSError as e:
                    command = str(e)
                print("  ", label, base[-30:], name, command)


@part("model ids of processes")
def ids():
    os.startfile("ms-settings:display")
    time.sleep(3)
    for hwnd in windows():
        pid = pid_of(hwnd)
        inside = user32.FindWindowExW(hwnd, None, "Windows.UI.Core.CoreWindow", None)
        for p in {pid, pid_of(inside) if inside else pid}:
            process = kernel32.OpenProcess(0x1000, False, p)
            size, buffer = w.UINT(300), ctypes.create_unicode_buffer(300)
            code = kernel32.GetApplicationUserModelId(w.HANDLE(process), ctypes.byref(size), buffer)
            print("  ", class_of(hwnd), repr(text_of(hwnd)[:30]), p, os.path.basename(exe_of(p)), "->", code, buffer.value)
    user32.PostMessageW(user32.GetForegroundWindow(), 0x0010, 0, 0)


FEW = [
    U.UIA_NamePropertyId, U.UIA_ControlTypePropertyId, U.UIA_BoundingRectanglePropertyId, U.UIA_IsEnabledPropertyId,
    U.UIA_IsOffscreenPropertyId, U.UIA_IsPasswordPropertyId, U.UIA_HasKeyboardFocusPropertyId,
    U.UIA_AutomationIdPropertyId, U.UIA_FrameworkIdPropertyId, U.UIA_HelpTextPropertyId, U.UIA_ValueValuePropertyId,
    U.UIA_ValueIsReadOnlyPropertyId, U.UIA_ToggleToggleStatePropertyId, U.UIA_SelectionItemIsSelectedPropertyId,
    U.UIA_ExpandCollapseExpandCollapseStatePropertyId, U.UIA_RangeValueValuePropertyId,
    U.UIA_RangeValueMinimumPropertyId, U.UIA_RangeValueMaximumPropertyId, U.UIA_AcceleratorKeyPropertyId,
    U.UIA_AccessKeyPropertyId, U.UIA_AriaRolePropertyId, U.UIA_AriaPropertiesPropertyId,
    U.UIA_NativeWindowHandlePropertyId, U.UIA_IsInvokePatternAvailablePropertyId,
    U.UIA_IsTogglePatternAvailablePropertyId, U.UIA_IsSelectionItemPatternAvailablePropertyId,
    U.UIA_IsExpandCollapsePatternAvailablePropertyId, U.UIA_IsValuePatternAvailablePropertyId,
    U.UIA_IsTextPatternAvailablePropertyId, U.UIA_IsRangeValuePatternAvailablePropertyId,
    U.UIA_IsScrollPatternAvailablePropertyId,
]  # fmt: skip


def few(scope=U.TreeScope_Subtree, onscreen=False):
    r = uia.CreateCacheRequest()
    for p in FEW:
        r.AddProperty(p)
    r.TreeScope = scope
    seen = uia.CreatePropertyCondition(U.UIA_IsOffscreenPropertyId, False)
    r.TreeFilter = uia.CreateAndCondition(uia.ControlViewCondition, seen) if onscreen else uia.ControlViewCondition
    return r


def count(el):
    total, queue = 0, [el]
    while queue:
        el = queue.pop()
        total += 1
        children = el.GetCachedChildren()
        for n in range(children.Length if children else 0):
            queue.append(children.GetElement(n))
    return total


def timed(hwnd, **how):
    for _ in range(3):
        start = time.perf_counter()
        try:
            root = uia.ElementFromHandleBuildCache(hwnd, few(**how))
            took = time.perf_counter() - start
            print(f"  {how or 'all'}: {count(root)} things in {took * 1000:.0f} ms, counted after {(time.perf_counter() - start) * 1000:.0f} ms")
        except Exception as e:
            print(f"  {how}: {e!r} after {time.perf_counter() - start:.2f} s")


def show(root, most=80):
    rows = []

    def walk(el, deep):
        if len(rows) >= most:
            return
        get = el.GetCachedPropertyValue
        r = el.CachedBoundingRectangle
        rows.append(
            f"  {'  ' * deep}{KINDS.get(el.CachedControlType)} {(el.CachedName or '')[:50]!r} ({r.left},{r.top} {r.right - r.left}x{r.bottom - r.top})"
            f"{' OFF' if el.CachedIsOffscreen else ''} fw={get(U.UIA_FrameworkIdPropertyId)!r} aria={get(U.UIA_AriaRolePropertyId)!r} "
            f"props={get(U.UIA_AriaPropertiesPropertyId)!r} pw={get(U.UIA_IsPasswordPropertyId)} "
            f"access={get(U.UIA_AccessKeyPropertyId)!r} keys={get(U.UIA_AcceleratorKeyPropertyId)!r} "
            f"value={str(get(U.UIA_ValueValuePropertyId))[:40]!r} fixed={get(U.UIA_ValueIsReadOnlyPropertyId)} has={get(U.UIA_IsValuePatternAvailablePropertyId)} "
            f"inv={get(U.UIA_IsInvokePatternAvailablePropertyId)} sel={get(U.UIA_IsSelectionItemPatternAvailablePropertyId)}/{get(U.UIA_SelectionItemIsSelectedPropertyId)} "
            f"tog={get(U.UIA_IsTogglePatternAvailablePropertyId)}/{get(U.UIA_ToggleToggleStatePropertyId)} exp={get(U.UIA_IsExpandCollapsePatternAvailablePropertyId)}/{get(U.UIA_ExpandCollapseExpandCollapseStatePropertyId)} "
            f"range={get(U.UIA_RangeValueValuePropertyId)},{get(U.UIA_RangeValueMinimumPropertyId)},{get(U.UIA_RangeValueMaximumPropertyId)} text={get(U.UIA_IsTextPatternAvailablePropertyId)} scroll={get(U.UIA_IsScrollPatternAvailablePropertyId)}"
        )
        children = el.GetCachedChildren()
        for n in range(children.Length if children else 0):
            walk(children.GetElement(n), deep + 1)

    walk(root, 0)
    print("\n".join(rows))


def page_file():
    page = Path("page.html").resolve()
    page.write_text(PAGE, encoding="utf-8")
    return page


def where(*places):
    roots = [os.environ.get(n, "") for n in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
    return next((p for r in roots for place in places if os.path.exists(p := os.path.join(r, place))), None)


@part("edge: how soon is the page there, and a big page")
def edge():
    exe, page = where(r"Microsoft\Edge\Application\msedge.exe"), page_file()
    flags = ["--no-first-run", f"--user-data-dir={os.path.abspath('edge-profile')}"]
    subprocess.Popen([exe, *flags, page.as_uri()])
    hwnd = wait_window(lambda h: "Test page" in text_of(h), 40)
    time.sleep(2)
    start = time.perf_counter()
    for _ in range(40):
        root = uia.ElementFromHandleBuildCache(hwnd, few())
        n = count(root)
        there = uia.ElementFromHandle(hwnd).FindFirst(
            U.TreeScope_Descendants, uia.CreatePropertyCondition(U.UIA_ControlTypePropertyId, U.UIA_DocumentControlTypeId)
        )
        print(f"  after {time.perf_counter() - start:.2f} s: {n} things, document {bool(there)}")
        if there and n > 70:
            break
        time.sleep(0.05)
    timed(hwnd)
    timed(hwnd, onscreen=True)
    show(uia.ElementFromHandleBuildCache(hwnd, few(onscreen=True)), 90)
    area = find(hwnd, U.UIA_EditControlTypeId, "Message")
    body = find(hwnd, U.UIA_EditControlTypeId, "Body")
    for el in (area, body):
        text = pattern(el, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
        value = pattern(el, U.UIA_ValuePatternId, U.IUIAutomationValuePattern)
        print("  text", repr(text.DocumentRange.GetText(-1)), "value", repr(value.CurrentValue))
        found = text.DocumentRange.FindText("two" if el is area else "second", False, False)
        print("  found", bool(found), repr(found.GetText(-1)) if found else None)
        if found:
            el.SetFocus()
            found.Select()
            time.sleep(0.2)
            chosen = text.GetSelection()
            print("  marked", [chosen.GetElement(n).GetText(-1) for n in range(chosen.Length)])
            write("changed")
            time.sleep(0.4)
            print("  now", repr(text.DocumentRange.GetText(-1)))
    page_text = pattern(
        find(hwnd, U.UIA_DocumentControlTypeId), U.UIA_TextPatternId, U.IUIAutomationTextPattern
    ).DocumentRange.GetText(600)
    print("  the page as text:", repr(page_text))
    slider = find(hwnd, U.UIA_SliderControlTypeId)
    reach = pattern(slider, U.UIA_RangeValuePatternId, U.IUIAutomationRangeValuePattern)
    try:
        reach.SetValue(100)
        print("  slider took a value:", reach.CurrentValue)
    except Exception as e:
        print("  slider:", repr(e))
    subprocess.Popen([exe, *flags, page.as_uri() + "#big"])
    time.sleep(3)
    hwnd = wait_window(lambda h: "Test page" in text_of(h), 5)
    timed(hwnd)
    timed(hwnd, onscreen=True)
    subprocess.run(["taskkill", "/f", "/im", "msedge.exe"], capture_output=True)


@part("firefox, step by step")
def firefox():
    exe, page = where(r"Mozilla Firefox\firefox.exe"), page_file()
    subprocess.Popen([exe, "-no-remote", "-profile", os.path.abspath("ff-profile"), page.as_uri()]) if os.makedirs("ff-profile", exist_ok=True) is None else None
    hwnd = wait_window(lambda h: "Test page" in text_of(h), 40)
    print("  window", hwnd)
    time.sleep(3)
    for n in range(6):
        for scope, name in ((U.TreeScope_Element, "itself"), (U.TreeScope_Element | U.TreeScope_Children, "children"), (U.TreeScope_Subtree, "all")):
            start = time.perf_counter()
            try:
                root = uia.ElementFromHandleBuildCache(hwnd, few(scope))
                print(f"  {n} {name}: {count(root)} in {time.perf_counter() - start:.2f} s")
            except Exception as e:
                print(f"  {n} {name}: {e!r} after {time.perf_counter() - start:.2f} s")
        time.sleep(1)
    print("  timeouts now", uia.ConnectionTimeout, uia.TransactionTimeout)
    uia.TransactionTimeout = 60000
    uia.ConnectionTimeout = 20000
    start = time.perf_counter()
    try:
        root = uia.ElementFromHandleBuildCache(hwnd, few())
        print(f"  with a long time-out: {count(root)} in {time.perf_counter() - start:.2f} s")
        show(root, 60)
    except Exception as e:
        print(f"  with a long time-out: {e!r} after {time.perf_counter() - start:.2f} s")
    walker = uia.ControlViewWalker
    start = time.perf_counter()
    try:
        el, seen = uia.ElementFromHandle(hwnd), 0
        queue = [el]
        while queue and seen < 60 and time.perf_counter() - start < 20:
            el = queue.pop(0)
            seen += 1
            print("   ", KINDS.get(el.CurrentControlType), repr((el.CurrentName or "")[:50]), el.CurrentFrameworkId)
            child = walker.GetFirstChildElement(el)
            while child:
                queue.append(child)
                child = walker.GetNextSiblingElement(child)
        print(f"  one by one: {seen} in {time.perf_counter() - start:.2f} s")
    except Exception as e:
        print("  one by one:", repr(e))
    shot("firefox")
    uia.TransactionTimeout = 5000
    uia.ConnectionTimeout = 2000
    subprocess.run(["taskkill", "/f", "/im", "firefox.exe"], capture_output=True)


@part("explorer: the few properties, and a right click")
def explorer():
    subprocess.Popen(["explorer.exe", os.environ["USERPROFILE"]])
    hwnd = wait_window(lambda h: class_of(h) == "CabinetWClass", 15)
    time.sleep(2)
    timed(hwnd)
    timed(hwnd, onscreen=True)
    show(uia.ElementFromHandleBuildCache(hwnd, few(onscreen=True)), 150)
    row = find(hwnd, U.UIA_ListItemControlTypeId, "Documents")
    r = row.CurrentBoundingRectangle
    user32.SetCursorPos(r.left + 60, (r.top + r.bottom) // 2)
    i, j = INPUT(type=0), INPUT(type=0)
    i.mi, j.mi = MOUSEINPUT(0, 0, 0, 8, 0, 0), MOUSEINPUT(0, 0, 0, 16, 0, 0)
    send(i, j)
    time.sleep(1.5)
    show_windows()
    shot("explorer-menu")
    for other in windows():
        if pid_of(other) == pid_of(hwnd) and other != hwnd and class_of(other) not in ("Progman", "Shell_TrayWnd"):
            print("  -- window", class_of(other))
            try:
                show(uia.ElementFromHandleBuildCache(other, few()), 30)
            except Exception as e:
                print("   ", repr(e))
    press(0x1B)
    time.sleep(0.5)
    invoke = pattern(find(hwnd, U.UIA_ListItemControlTypeId, "Documents"), U.UIA_SelectionItemPatternId, U.IUIAutomationSelectionItemPattern)
    invoke.Select()
    time.sleep(0.4)
    print("  after Select:", text_of(hwnd), invoke.CurrentIsSelected)
    pattern(find(hwnd, U.UIA_ListItemControlTypeId, "Documents"), U.UIA_InvokePatternId, U.IUIAutomationInvokePattern).Invoke()
    time.sleep(1.5)
    print("  after Invoke:", text_of(hwnd))
    user32.PostMessageW(hwnd, 0x0010, 0, 0)


@part("notepad: access keys, marks, new lines")
def notepad():
    subprocess.Popen(["notepad.exe"])
    hwnd = wait_window(lambda h: class_of(h) == "Notepad")
    time.sleep(1)
    user32.SetForegroundWindow(hwnd)
    show(uia.ElementFromHandleBuildCache(hwnd, few()), 40)
    area = find(hwnd, U.UIA_DocumentControlTypeId)
    write("first")
    press(0x10, 0x0D)
    write("second")
    press(0x0D)
    write("third 😀 word")
    time.sleep(0.4)
    text = pattern(area, U.UIA_TextPatternId, U.IUIAutomationTextPattern)
    print("  text", repr(text.DocumentRange.GetText(-1)))
    found = text.DocumentRange.FindText("word", False, False)
    print("  found", bool(found))
    if found:
        found.Select()
        time.sleep(0.2)
        write("NEW")
        time.sleep(0.3)
        print("  now", repr(text.DocumentRange.GetText(-1)))
    part = text.DocumentRange.Clone()
    part.MoveEndpointByRange(U.TextPatternRangeEndpoint_End, part, U.TextPatternRangeEndpoint_Start)
    print("  moved", part.MoveEndpointByUnit(U.TextPatternRangeEndpoint_End, U.TextUnit_Character, 8), repr(part.GetText(-1)))
    pattern(find(hwnd, U.UIA_MenuItemControlTypeId, "File"), U.UIA_ExpandCollapsePatternId, U.IUIAutomationExpandCollapsePattern).Expand()
    time.sleep(0.5)
    show(uia.ElementFromHandleBuildCache(hwnd, few()), 12)
    press(0x1B)
    subprocess.run(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True)


@part("what Echodive itself asks of Windows")
def ours():
    sys.path.insert(0, "src")
    sys.modules.setdefault("echodive.win", type(sys)("echodive.win")).__path__ = ["src/echodive/win"]
    from echodive.win import computer

    print("  memory", computer.memory(), "alive", computer.alive(os.getpid()), computer.alive(999999))
    print("  key saved", computer.write_key("echodive/test", "a secret é"), repr(computer.read_key("echodive/test")), repr(computer.read_key("echodive/none")))
    ctypes.WinDLL("advapi32").CredDeleteW("echodive/test", 1, 0)
    for vk in (0x11, 0x10, 0x12, 0x2E, 0x0D, 0x08, 0x1B, 0x20, 0x5B):
        scan = user32.MapVirtualKeyW(vk, 0)
        buffer = ctypes.create_unicode_buffer(60)
        user32.GetKeyNameTextW(scan << 16 | (1 << 24 if vk in (0x2E, 0x5B) else 0), buffer, 60)
        print("  key", hex(vk), repr(buffer.value))
    for char in "-+=[],./":
        print("  char", char, hex(user32.VkKeyScanW(ord(char)) & 0xFFFF))


@part("which language is it")
def language():
    class GUID(ctypes.Structure):
        _fields_ = [("a", w.DWORD), ("b", w.WORD), ("c", w.WORD), ("d", ctypes.c_ubyte * 8)]

    class Options(ctypes.Structure):
        _fields_ = [("size", ctypes.c_size_t)] + [(n, w.LPWSTR) for n in "abcdefg"] + [("guid", ctypes.POINTER(GUID)), ("bits", ctypes.c_uint)]

    class Range(ctypes.Structure):
        _fields_ = [("start", w.DWORD), ("end", w.DWORD), ("about", w.LPWSTR), ("length", w.DWORD), ("data", ctypes.c_void_p),
                    ("size", w.DWORD), ("kind", w.LPWSTR), ("ids", ctypes.c_void_p), ("actions", w.DWORD), ("names", ctypes.c_void_p)]

    class Bag(ctypes.Structure):
        _fields_ = [("size", ctypes.c_size_t), ("ranges", ctypes.POINTER(Range)), ("count", w.DWORD), ("a", ctypes.c_void_p),
                    ("b", w.DWORD), ("c", ctypes.c_void_p), ("d", w.DWORD), ("e", ctypes.c_void_p)]

    els = ctypes.WinDLL("elscore")
    guid = GUID(0xCF7E00B1, 0x909B, 0x4D95, (ctypes.c_ubyte * 8)(0xA8, 0xF4, 0x61, 0x1F, 0x7C, 0x37, 0x77, 0x02))
    options = Options(size=ctypes.sizeof(Options), guid=ctypes.pointer(guid))
    services, many = ctypes.c_void_p(), w.DWORD()
    print("  services", hex(els.MappingGetServices(ctypes.byref(options), ctypes.byref(services), ctypes.byref(many)) & 0xFFFFFFFF), many.value)
    for text in ("Où est la facture de mars ?", "open the notes and write milk", "Wo ist die Rechnung vom März?", "abre las notas y escribe leche", "ouvre YouTube", "افتح الملاحظات"):
        bag, start = Bag(size=ctypes.sizeof(Bag)), time.perf_counter()
        code = els.MappingRecognizeText(services, text, len(text), 0, None, ctypes.byref(bag))
        found = []
        if code == 0 and bag.count:
            data = ctypes.wstring_at(bag.ranges[0].data, bag.ranges[0].size // 2)
            found = [x for x in data.split("\0") if x]
        name = ctypes.create_unicode_buffer(100)
        if found:
            kernel32.GetLocaleInfoEx(found[0], 0x1001, name, 100)
        print(f"  {text!r}: {hex(code & 0xFFFFFFFF)} {found[:4]} {name.value!r} in {(time.perf_counter() - start) * 1000:.1f} ms")
        els.MappingFreePropertyBag(ctypes.byref(bag))


@part("our own bar in a picture, and the front window from behind")
def ours_in_a_picture():
    import tkinter as tk

    subprocess.Popen(["notepad.exe"])
    note = wait_window(lambda h: class_of(h) == "Notepad")
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.geometry("400x60+200+200")
    root.configure(bg="red")
    entry = tk.Entry(root)
    entry.pack(padx=10, pady=15, fill="x")
    result = {}

    def work():
        time.sleep(1)
        hwnd = user32.GetAncestor(root.winfo_id(), 2)
        result["affinity"] = user32.SetWindowDisplayAffinity(hwnd, 0x11), ctypes.get_last_error()
        time.sleep(0.3)
        shot("bar-hidden")
        print("  the dot is", ImageGrab.grab(all_screens=True).getpixel((205, 205)))
        user32.SetWindowDisplayAffinity(hwnd, 0)
        time.sleep(0.3)
        print("  and without that", ImageGrab.grab(all_screens=True).getpixel((205, 205)))
        root.after(0, entry.focus_force)
        time.sleep(0.4)
        print("  our bar has the keys", user32.GetForegroundWindow() == hwnd)
        print("  Notepad comes back", user32.SetForegroundWindow(note), user32.GetForegroundWindow() == note)
        time.sleep(0.3)
        print("  is in front", user32.GetForegroundWindow() == note)
        at = w.POINT(300, 230)
        user32.WindowFromPoint.argtypes = [w.POINT]
        print("  under the point", class_of(user32.WindowFromPoint(at)))
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x20 | 0x80000)
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, 2)
        print("  let through", class_of(user32.WindowFromPoint(at)))
        user32.SetWindowLongW(hwnd, -20, style)
        print("  and again", class_of(user32.WindowFromPoint(at)))
        root.after(0, root.destroy)

    threading.Thread(target=work, daemon=True).start()
    root.mainloop()
    print("  affinity", result)
    subprocess.run(["taskkill", "/f", "/im", "notepad.exe"], capture_output=True)
