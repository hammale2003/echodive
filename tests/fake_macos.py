"""Just enough of the macOS libraries to run the Mac code on any computer."""

import sys
import types


class AXValueRef:
    def __init__(self, kind, value):
        self.kind, self.value = kind, value


class Point:
    def __init__(self, x, y):
        self.x = self.width = x
        self.y = self.height = y


def shown(pid, window, name="Notes", layer=0, width=800, height=600):
    """What macOS says about one window on the screen."""
    return {"kCGWindowLayer": layer, "kCGWindowOwnerPID": pid, "kCGWindowNumber": window, "kCGWindowOwnerName": name,
            "kCGWindowBounds": {"X": 0, "Y": 0, "Width": width, "Height": height}}  # fmt: skip


def node(role, title="", box=(10, 10, 50, 20), children=(), **more):
    a = {"AXRole": role, "AXTitle": title, "AXPosition": AXValueRef(1, Point(*box[:2])),
         "AXSize": AXValueRef(2, Point(*box[2:])), "AXChildren": list(children)}  # fmt: skip
    return a | more


class World:
    def __init__(self):
        self.app, self.name, self.pressed, self.events = {}, "Notes", [], []
        self.press_result = 0
        self.under = None  # what is under the mouse
        self.mouse = 400, 300
        self.may_see = False  # did you allow pictures of the screen

    def windows(self):
        """The top one first."""
        return [shown(7, 1, self.name)]


def install(world):
    ax = types.ModuleType("ApplicationServices")
    ax.AXValueRef = AXValueRef
    ax.kAXValueAXErrorType, ax.kAXValueCGPointType, ax.kAXValueCGSizeType = 5, 1, 2
    ax.AXIsProcessTrustedWithOptions = lambda o: True
    ax.AXUIElementCreateSystemWide = dict
    ax.AXUIElementSetMessagingTimeout = lambda e, t: 0
    ax.AXUIElementCreateApplication = lambda pid: world.app
    ax.AXUIElementCopyAttributeValue = lambda e, n, _: (0, e[n]) if n in e else (-25212, None)
    ax.AXUIElementSetAttributeValue = lambda e, n, v: e.__setitem__(n, v) or 0
    ax.AXUIElementCopyMultipleAttributeValues = lambda e, names, o, _: (
        0, [e.get(n, AXValueRef(5, -25212)) for n in names],
    )  # fmt: skip
    ax.kAXValueTypeCFRange = 4
    ax.AXValueCreate = AXValueRef
    ax.AXValueGetType = lambda v: v.kind
    ax.AXValueGetValue = lambda v, kind, _: (v.kind == kind, v.value)
    ax.AXUIElementCopyActionNames = lambda e, _: (0, e.get("actions", []))
    ax.AXUIElementIsAttributeSettable = lambda e, n, _: (0, n in e.get("settable", ()))
    ax.AXUIElementCopyParameterizedAttributeValue = lambda e, n, about, _: (-25212, None)
    ax.AXUIElementPerformAction = lambda e, n: world.pressed.append(e["AXTitle"]) or world.press_result

    ax.AXUIElementCopyElementAtPosition = lambda s, x, y, _: (0, world.under) if world.under else (-25212, None)
    ax.AXUIElementGetPid = lambda e, _: (0, e.get("pid", 7))

    class Quartz(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("k"):
                return hash(name) & 0xFFFF
            raise AttributeError(name)

    q = Quartz("Quartz")
    q.CGWindowListCopyWindowInfo = lambda *a: world.windows()
    q.CGEventCreateKeyboardEvent = lambda s, code, down: {"key": code, "down": down}
    q.CGEventCreateMouseEvent = lambda s, kind, at, b: {"at": (at.x, at.y)}
    q.CGEventCreateScrollWheelEvent = lambda *a: {"scroll": a[-1]}
    q.CGEventKeyboardSetUnicodeString = lambda e, n, t: e.update(text=t, size=n)
    q.CGEventSetIntegerValueField = lambda e, f, v: e.update(
        {"clicks" if f == q.kCGMouseEventClickState else "mark": v}
    )
    q.CGSessionCopyCurrentDictionary = lambda: {}
    q.CGEventGetFlags = lambda e: e.get("flags", 0)
    q.CGEventSetFlags = lambda e, f: e.update(flags=f)
    q.CGEventPost = lambda tap, e: world.events.append(e)
    q.CGEventCreate = lambda source: None
    q.CGEventGetLocation = lambda e: Point(*world.mouse)
    q.CGPointMake = Point
    q.CGPreflightScreenCaptureAccess = q.CGRequestScreenCaptureAccess = lambda: world.may_see
    sys.modules |= {"ApplicationServices": ax, "Quartz": q}
