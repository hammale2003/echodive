"""The round button on your screen. One click and Echodive hears you until the next click. Drag it to
another place when it is in the way. Main thread only."""

from AppKit import (
    NSColor,
    NSEvent,
    NSImage,
    NSImageSymbolConfiguration,
    NSImageView,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSView,
)

from .overlay import BLUE, LISTENING, _color, _window, safely

SIZE, ABOVE_THE_DOCK = 46, 18
KEEPS_YOUR_APP_IN_FRONT = 1 << 7  # Echodive works in the front window, so a click here must not change it
STILL = 4  # points. A hand that moves less than this wanted to click, not to drag


class EchodiveKnob(NSView):
    def acceptsFirstMouse_(self, _event):
        return True

    def mouseDown_(self, event):
        self.grip, self.start, self.dragged = event.locationInWindow(), NSEvent.mouseLocation(), False

    def mouseDragged_(self, _event):
        at = NSEvent.mouseLocation()
        self.dragged = self.dragged or abs(at.x - self.start.x) + abs(at.y - self.start.y) > STILL
        if self.dragged:
            self.window().setFrameOrigin_((at.x - self.grip.x, at.y - self.grip.y))

    def mouseUp_(self, _event):
        if not self.dragged:
            safely(self.pressed)()


class Button:
    def __init__(self, pressed):
        self.pressed, self.window, self.on = pressed, None, None
        self.show = safely(self._show)

    def _show(self, on):
        if on == self.on:
            return
        self.on = on
        if self.window is None:
            self._build()
        self.window.contentView().layer().setBackgroundColor_(_color(*(LISTENING if on else BLUE)).CGColor())
        name, says = (
            ("mic.fill", "Listening. Click to switch your voice off") if on else ("mic.slash.fill", "Click and talk")
        )
        picture = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, says)
        self.picture.setImage_(picture.imageWithSymbolConfiguration_(self.look))
        self.knob.setToolTip_(says)
        self.window.orderFrontRegardless()

    def _build(self):
        self.window = _window(SIZE / 2, NSPanel, KEEPS_YOUR_APP_IN_FRONT)
        self.window.setIgnoresMouseEvents_(False)
        self.window.setHidesOnDeactivate_(False)
        self.window.setBecomesKeyOnlyIfNeeded_(True)
        area = NSScreen.mainScreen().visibleFrame()
        middle = area.origin.x + (area.size.width - SIZE) / 2
        self.window.setFrame_display_(NSMakeRect(middle, area.origin.y + ABOVE_THE_DOCK, SIZE, SIZE), True)
        whole = NSMakeRect(0, 0, SIZE, SIZE)
        self.picture = NSImageView.alloc().initWithFrame_(whole)
        self.picture.setContentTintColor_(NSColor.whiteColor())
        self.look = NSImageSymbolConfiguration.configurationWithPointSize_weight_(19, 0)
        self.knob = EchodiveKnob.alloc().initWithFrame_(whole)  # above the picture, so it gets the clicks
        self.knob.pressed = self.pressed
        self.window.contentView().addSubview_(self.picture)
        self.window.contentView().addSubview_(self.knob)
