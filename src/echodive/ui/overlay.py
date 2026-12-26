"""What is drawn over your screen: the cursor of Echodive, which goes to the next button and says what it
does, and a small pill with the results. Clicks go straight through both. A drawing problem is printed and
never stops a move.

macOS moves the cursor by itself (Core Animation): Python only says where to, so listening and thinking do
not make it stutter. See it: python -m echodive.ui.overlay

Every call to macOS lets the other threads of Python run first. That is why the drawings below make few
calls: colors, fonts and displays are kept, and what did not change is not said again."""

import json
import math
import re
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache

import Quartz as Q
from AppKit import (
    NSApplication,
    NSApplicationDidChangeScreenParametersNotification,
    NSAttributedString,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSForegroundColorAttributeName,
    NSMakeRect,
    NSMutableAttributedString,
    NSObject,
    NSPanel,
    NSScreen,
    NSTextField,
    NSView,
    NSWindow,
    NSWorkspace,
)
from Foundation import (
    NSArray,
    NSDate,
    NSDictionary,
    NSJSONSerialization,
    NSNotificationCenter,
    NSNull,
    NSRunLoop,
    NSRunLoopCommonModes,
    NSTimer,
)
from PyObjCTools import AppHelper

from . import motion
from .motion import Flight

LISTENING, BLUE = (0.12, 0.56, 1.0), (0.09, 0.17, 0.58)
EVERY_SPACE, STAYS_PUT, NOT_IN_TURN, OVER_FULL_SCREEN = 1 << 0, 1 << 4, 1 << 6, 1 << 8
STATUS_LEVEL = 25
KEEPS_YOUR_APP_IN_FRONT = 1 << 7
LINES = 1 << 0 | 1 << 1  # text in lines, each as high as its font

COLORS = {  # light, plain, deep: from the tip of the cursor to its tail
    "act": (0x5FF0E4, 0x1F8FFF, 0x3A35E8),
    "ask": (0xFFE08A, 0xFFB020, 0xE07A00),
    "warn": (0xFFE08A, 0xFFB020, 0xE07A00),
    "done": (0x9BF5C4, 0x22C07A, 0x0B8F62),
    "bad": (0xFF9DAE, 0xF2415F, 0xB81440),
}
WHITE, INK, SHADE, CARD = 0xFFFFFF, 0x0A1024, 0x050A1E, 0x0E1430
SPEAKS = ("act", "say", "ask", "warn")  # its card has something to tell you, so your voice does not take it away
PARTS = ("card", "echo", "sweep", "check", "glow")  # what a state can switch on, next to the cursor
SHOWS = {"listen": {"echo"}, "think": {"sweep"}, "done": {"check"}, "ask": {"glow"}, "warn": {"glow"}}
SILENCE = 2.0  # seconds without a voice, then it stops listening beside your pointer
STAYS = {
    "act": 12,
    "say": 130,
    "warn": 20,
    "ask": 95,
    "think": 60,
    "press": 1.2,
    "done": 1.2,
    "bad": 2.0,
}  # seconds, then it fades out
SEEN = 0.5  # seconds that a press or a message needs before your voice may take the cursor away
APPEARS, FADES, TURNS_COLOR = 0.12, 0.25, 0.18
JUMP, JUMPED = 0.2, 0.12  # with Reduce Motion: the whole change of place, and when it is there
ONE_PICTURE = 1 / 60  # seconds that macOS takes to show what it was told
CARD_HEIGHT, WIDEST, MARGIN = 26, 260, 8
MOST_LINES = 6  # of a sentence that explains something
BESIDE, ROOM = (22, 18), 48  # from your pointer to the cursor, and what the cursor and its arcs need
TOUCH = 0.5  # seconds that the light of a press needs to spread and to go


def _color(red, green, blue):
    return NSColor.colorWithCalibratedRed_green_blue_alpha_(red, green, blue, 0.96)


@cache
def _rgb(color, alpha=1.0):
    return Q.CGColorCreateSRGB((color >> 16) / 255, (color >> 8 & 255) / 255, (color & 255) / 255, alpha)


def _window(radius, kind=NSWindow, style=0):
    w = kind.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, 10, 10), style, 2, False)
    w.setOpaque_(False)
    w.setBackgroundColor_(NSColor.clearColor())
    w.setIgnoresMouseEvents_(True)
    w.setReleasedWhenClosed_(False)
    w.setLevel_(STATUS_LEVEL)
    w.setCollectionBehavior_(EVERY_SPACE | OVER_FULL_SCREEN)
    w.contentView().setWantsLayer_(True)
    w.contentView().layer().setCornerRadius_(radius)
    return w


def safely(draw):
    def run(*args):
        try:
            draw(*args)
        except Exception as e:
            print("overlay:", e)

    return run


# ---- the shapes, y down, with the tip of the cursor at (0, 0)


def _dart():
    path = Q.CGPathCreateMutable()
    Q.CGPathMoveToPoint(path, None, 1.7, 0.25)
    for curve in (
        (8.6, 2.0, 16.0, 4.6, 22.6, 7.4),
        (24.9, 8.4, 24.8, 11.2, 22.4, 11.9),
        (16.6, 13.5, 13.5, 16.6, 11.9, 22.4),
        (11.2, 24.8, 8.4, 24.9, 7.4, 22.6),
        (4.6, 16.0, 2.0, 8.6, 0.25, 1.7),
        (-0.15, 0.55, 0.55, -0.15, 1.7, 0.25),
    ):
        Q.CGPathAddCurveToPoint(path, None, *curve)
    Q.CGPathCloseSubpath(path)
    return path


def _through(points):
    path = Q.CGPathCreateMutable()
    Q.CGPathAddLines(path, None, points, len(points))
    return path


def _arc(radius, half, middle=math.pi / 4):
    path = Q.CGPathCreateMutable()
    Q.CGPathAddArc(path, None, 0, 0, radius, middle - half, middle + half, False)
    return path


@cache
def _circle(radius):
    return Q.CGPathCreateWithEllipseInRect(((-radius, -radius), (2 * radius, 2 * radius)), None)


def _rounded(x, y, w, h, radius=9):
    radius = min(radius, w / 2, h / 2)  # CoreGraphics stops the whole app when it is more
    return Q.CGPathCreateWithRoundedRect(((x, y), (w, h)), radius, radius, None)


def _layer(kind=Q.CALayer, inside=None):
    layer = kind.layer()
    layer.setAnchorPoint_((0, 0))
    if inside is not None:
        inside.addSublayer_(layer)
    return layer


def _line(inside, path, color, width, fill=None):
    line = _layer(Q.CAShapeLayer, inside)
    line.setPath_(path)
    line.setStrokeColor_(color)
    line.setFillColor_(fill)
    line.setLineWidth_(width)
    line.setLineCap_("round")
    line.setLineJoin_("round")
    return line


def _light(inside, radius, at=(0, 0)):
    """A round light without an edge."""
    light = _layer(Q.CAGradientLayer, inside)
    light.setType_("radial")
    light.setAnchorPoint_((0.5, 0.5))  # it grows from its middle
    light.setBounds_(((0, 0), (2 * radius, 2 * radius)))
    light.setPosition_(at)
    light.setStartPoint_((0.5, 0.5))
    light.setEndPoint_((1, 1))
    light.setLocations_([0, 0.35, 1])
    light.setOpacity_(0.0)
    return light


def _sharpen(layer, scale):
    """New layers are made for old screens. Without this, the shapes and the words are blurry."""
    layer.setContentsScale_(scale)
    for part in (*(layer.sublayers() or ()), *([layer.mask()] if layer.mask() else ())):
        _sharpen(part, scale)


@contextmanager
def drawing(seconds=0.0):
    """The changes inside appear together: at once, or softly in this time."""
    Q.CATransaction.begin()
    Q.CATransaction.setDisableActions_(not seconds)
    Q.CATransaction.setAnimationDuration_(seconds)
    try:
        yield
    finally:
        Q.CATransaction.commit()


def _values(key, values, seconds, times=None):
    change = Q.CAKeyframeAnimation.animationWithKeyPath_(key)
    change.setValues_(values)
    if times:
        change.setKeyTimes_(times)
    change.setDuration_(seconds)
    return change


def _from_now(change):
    """Without a start time, macOS starts again when the panel gets its first picture, up to 0.06 s later. The
    press would then come before the cursor."""
    change.setBeginTime_(Q.CACurrentMediaTime())
    return change


def _together(seconds, *changes):
    group = _from_now(Q.CAAnimationGroup.animation())
    group.setDuration_(seconds)
    group.setAnimations_(NSArray.arrayWithObjects_(*changes))
    group.setPreferredFrameRateRange_(Q.CAFrameRateRangeMake(80, 120, 120))
    return group


def _native(**lists):
    """The same lists of numbers, made by macOS. It reads a Python list one number at a time."""
    return NSJSONSerialization.JSONObjectWithData_options_error_(json.dumps(lists).encode(), 0, None)[0]


# ---- the words on the card


@cache
def _style(size, weight, white):
    look = NSFont.systemFontOfSize_weight_(size, weight), NSColor.colorWithWhite_alpha_(1.0, white)
    return NSDictionary.dictionaryWithObjects_forKeys_(look, (NSFontAttributeName, NSForegroundColorAttributeName))


def _words(text, menu="", newest=False):
    """The words of a card, cut when they are too long: at the end, or at the start to keep the newest words.
    (A text layer that has to cut them shows nothing.)"""
    words = _written(text, menu)
    while (wide := words.size().width) > WIDEST and len(text) > 2:
        keep = min(len(text) - 2, int(len(text) * WIDEST / wide))
        text = "…" + text[-keep:].lstrip() if newest else text[:keep].rstrip() + "…"
        words = _written(text, menu)
    return words


def _sentence(text):
    """A whole sentence in a few lines, and its size. (A text layer breaks the lines at the same places.)"""
    text = re.sub(r" (?=[€$£%:;!?»])", "\u00a0", text)  # "10 €" stays in one line
    while True:
        words = NSAttributedString.alloc().initWithString_attributes_(text, _style(13, 0.23, 1.0))
        (_, (wide, high)) = words.boundingRectWithSize_options_((WIDEST, 1000), LINES)
        if high <= MOST_LINES * 16.5 or len(text) < 20:
            return words, (math.ceil(wide) + 2, math.ceil(high))
        text = text[: int(len(text) * 0.9)].rstrip(" ….,") + "…"


def _written(text, menu):
    words = NSAttributedString.alloc().initWithString_attributes_(text, _style(12.5, 0.23, 1.0))
    if not menu:
        return words
    both = NSMutableAttributedString.alloc().initWithString_attributes_(menu + "   ", _style(11, 0, 0.62))
    both.appendAttributedString_(words)
    return both


def _card_height(high):
    return max(CARD_HEIGHT, high + 14) if high else CARD_HEIGHT


def _width(words):
    return min(math.ceil(words.size().width), WIDEST) + 32


def _one_line(text, longest=200):
    return " ".join(str(text or "").split())[:longest]


def _tail(words, longest=40):
    """The last words you said, from the start of a word."""
    words = " ".join(str(words or "").split())
    if len(words) <= longest:
        return words
    return "…" + words[-longest:].split(" ", 1)[-1]


# ---- places, in points from the top left of the main display, as Accessibility gives them


def _your_pointer():
    at = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return at.x, at.y


@cache
def _areas():
    """x, y, w, h of every display, the main one first."""
    _, numbers, count = Q.CGGetActiveDisplayList(16, None, None)
    main = Q.CGMainDisplayID()
    numbers = [main, *(n for n in (numbers or ())[:count] if n != main)]
    return [tuple(n for pair in Q.CGDisplayBounds(number) for n in pair) for number in numbers]


def _display_at(point):
    """The display with this point, or the main one."""
    px, py = point
    return next((a for a in _areas() if 0 <= px - a[0] < a[2] and 0 <= py - a[1] < a[3]), _areas()[0])


def _beside_pointer():
    x, y = _your_pointer()
    left, top, w, h = _display_at((x, y))
    return min(x + BESIDE[0], left + w - ROOM), min(y + BESIDE[1], top + h - ROOM)


def _area(box):
    """The box when it has a place and a size."""
    if box and len(box) == 4 and all(math.isfinite(n) for n in box) and box[2] > 0 and box[3] > 0:
        return tuple(float(n) for n in box)
    return None


def _card_at(near, x, below, above, width, right=MARGIN, height=CARD_HEIGHT):
    """The corner of a card: below the thing, or above when there is no room, and always whole on the display."""
    left, top, w, h = _display_at(near)
    y = below if below + height + MARGIN <= top + h else above - height
    x = max(left + MARGIN, min(x, left + w - right - width))
    return x, max(top + MARGIN, y)


def _card_for_button(box, width, height=CARD_HEIGHT):
    """Under the button and under the cursor on it, so that neither hides the words."""
    x, y, w, h = box
    tip = (x + w / 2, y + h / 2)
    below = min(max(y + h + 12, tip[1] + 32), tip[1] + 64)  # in a very big box: near the cursor
    above = max(y - 12, tip[1] - 40)
    return _card_at(tip, tip[0] - width / 2, below, above, width, height=height)


def _card_for_menu(title, width):
    """Where the menu would open, or near the top of the main display when the title has no place."""
    if title:
        x, y, _, h = title
        return _card_at((x, y), x, y + h + 6, y - 6, width, right=30)  # the cursor hangs from its end
    left, top, w, _ = _areas()[0]
    return _card_at((left, top), left + (w - width) / 2, top + 90, top + 90 + CARD_HEIGHT, width)


def _end_of(corner, width):
    """The tip on a card: at its right end, where there are no words."""
    return corner[0] + width - 5.0, corner[1] + 16.0


def _calm():
    return NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()


def _strong():
    return NSWorkspace.sharedWorkspace().accessibilityDisplayShouldIncreaseContrast()


# ---- the parts on one display


class Stage:
    """The cursor on one display, as layers. Every display has all of it: what is outside is not visible, so
    the cursor can fly from one display to another. Main thread only."""

    def __init__(self, area, scale):
        self.sky = _layer()
        self.sky.setGeometryFlipped_(True)  # from now on y goes down
        self.sky.setBounds_(area)
        self.sky.setOpacity_(0.0)
        self.scale, self.panel = scale, None
        self.wake = _line(self.sky, None, _rgb(COLORS["act"][1], 0.45), 3)
        self.wake.setOpacity_(0.0)
        self._make_card()
        self.touch = _light(self.sky, 30)
        self.ring = _line(self.sky, _circle(24), None, 1.5)
        self.ring.setOpacity_(0.0)
        self._make_cursor()
        _sharpen(self.sky, scale)
        self.shown, self.alpha = None, 0.0  # what macOS was told last
        self.look("act", ())

    def _make_card(self):
        self.card = _layer(inside=self.sky)
        self.card.setCornerRadius_(9)
        self.card.setCornerCurve_("continuous")
        self.card.setBorderWidth_(0.75)
        self.card.setBorderColor_(_rgb(WHITE, 0.22))
        self._shadow(self.card, 0.35, 5)
        self.dot = _layer(inside=self.card)
        self.dot.setFrame_(((10, 9.5), (7, 7)))
        self.dot.setCornerRadius_(3.5)
        self.words = _layer(Q.CATextLayer, self.card)
        self.words.setActions_({"contents": NSNull.null()})  # new words at once, not through the old ones
        self.write(_words(" "), 32)  # the first words of an app are slow, so not when it matters

    def _make_cursor(self):
        """The body goes to a place and leans. The dart in it is squashed and shaken, so both can happen."""
        self.body = _layer(inside=self.sky)
        self.echo = _layer(inside=self.body)
        self.echo.setPosition_((8, 8))
        for radius, alpha in ((21, 0.9), (27, 0.55), (33, 0.28)):
            self._seen_on_blue(self.echo, _arc(radius, 0.62), alpha, 2.4)
        self.sweep = _layer(inside=self.body)
        self.sweep.setPosition_((9, 9))
        self._seen_on_blue(self.sweep, _arc(23, math.radians(70)), 1.0, 2.6)
        self.glow = _light(self.body, 32, (9, 9))
        self.dart = _layer(inside=self.body)
        shape = _dart()
        shadow = _line(self.dart, shape, None, 0, _rgb(INK))
        self._shadow(shadow, 0.42, 4)
        shadow.setShadowPath_(shape)
        self.edge = _line(self.dart, shape, None, 5)
        self.white = _line(self.dart, shape, _rgb(WHITE), 3.6, _rgb(WHITE))
        self.paint = _layer(Q.CAGradientLayer, self.dart)
        self.paint.setFrame_(((-2, -2), (28, 28)))
        self.paint.setLocations_([0, 0.45, 1])
        self.paint.setStartPoint_((0.05, 0.05))
        self.paint.setEndPoint_((0.8, 0.8))
        mask = _line(None, shape, None, 0, _rgb(WHITE))
        mask.setPosition_((2, 2))
        self.paint.setMask_(mask)
        self.check = _line(self.dart, _through(((6.2, 9.6), (8.9, 12.2), (13.2, 7.4))), _rgb(WHITE), 2)

    def _seen_on_blue(self, inside, path, alpha, width):
        """With a thin white edge, or the arcs are lost in a blue window. The edge is under a solid blue, so
        that it does not make it grey."""
        arc = _layer(inside=inside)
        arc.setOpacity_(alpha)
        _line(arc, path, _rgb(WHITE, 0.6), width + 1.6)
        _line(arc, path, _rgb(COLORS["act"][1]), width)

    def _shadow(self, layer, alpha, radius):
        layer.setShadowColor_(_rgb(SHADE))
        layer.setShadowOpacity_(alpha)
        layer.setShadowRadius_(radius)
        layer.setShadowOffset_((0, 3))

    # what is visible
    def look(self, color, parts):
        parts, strong, calm = frozenset(parts), _strong(), _calm()
        if self.shown == (color, parts, strong, calm):
            return
        before = self.shown[1] if self.shown else set(PARTS)
        same_color = self.shown and self.shown[0] == color and self.shown[2] == strong
        self.shown = color, parts, strong, calm
        with drawing(TURNS_COLOR if self.alpha else 0.0):  # when it appears, the whole of it does
            if not same_color:
                self._dress(color, strong)
            for name in parts ^ before:
                getattr(self, name).setOpacity_(1.0 if name in parts else 0.0)
        self._repeat(self.sweep, "transform.rotation.z", (0, 2 * math.pi), 1.1, "sweep" in parts and not calm)
        self._repeat(self.glow, "opacity", (1.0, 0.45, 1.0), 1.6, "glow" in parts and not calm)

    def _dress(self, color, strong):
        light, plain, deep = COLORS[color]
        self.paint.setColors_([_rgb(light), _rgb(plain), _rgb(deep)])
        self.dot.setBackgroundColor_(_rgb(plain))
        self.glow.setColors_([_rgb(plain, 0.6), _rgb(plain, 0.32), _rgb(plain, 0.0)])
        self.touch.setColors_([_rgb(WHITE, 0.95), _rgb(plain, 0.55), _rgb(plain, 0.0)])  # white: on a blue button
        self.ring.setStrokeColor_(_rgb(light))
        self.edge.setStrokeColor_(_rgb(INK, 0.8 if strong else 0.3))
        self.edge.setLineWidth_(7 if strong else 5)
        self.white.setLineWidth_(5 if strong else 3.6)
        self.card.setBackgroundColor_(_rgb(CARD, 1.0 if strong else 0.94))

    def _repeat(self, layer, key, values, seconds, on):
        if not on:
            layer.removeAnimationForKey_("again")
        elif layer.animationForKey_("again") is None:
            change = _values(key, values, seconds)
            change.setRepeatCount_(math.inf)
            layer.addAnimation_forKey_(change, "again")

    def fade(self, alpha, seconds):
        if alpha == self.alpha:
            return
        self.alpha, before = alpha, (self.sky.presentationLayer() or self.sky).opacity()
        with drawing():
            self.sky.setOpacity_(alpha)
            self.sky.removeAnimationForKey_("fade")
            if seconds:
                self.sky.addAnimation_forKey_(_from_now(_values("opacity", [before, alpha], seconds)), "fade")

    def clear(self):
        self.look("act", ())
        for layer in (self.body, self.dart, self.wake, self.touch, self.ring):
            layer.removeAllAnimations()

    # where things are
    def write(self, words, width, high=0):
        """`high`: of a sentence in several lines."""
        height, card = high or words.size().height, _card_height(high)
        with drawing():
            self.card.setBounds_(((0, 0), (width, card)))
            self.card.setShadowPath_(_rounded(0, 0, width, card))
            self.words.setWrapped_(bool(high))
            self.words.setString_(words)
            middle = round((card - height) / 2 * self.scale) / self.scale  # between two pixels it is blurry
            self.words.setFrame_(((22, middle), (width - 30, height)))
            self.dot.setPosition_((10, middle + 5 if high else 9.5))  # beside the first line

    def put(self, place=None, card=None, voice=None):
        """`voice`: how strong the arcs are, and how big."""
        with drawing():
            if place:
                self.body.setPosition_(place)
            if card:  # between two pixels the words are blurry
                self.card.setPosition_(tuple(round(n * self.scale) / self.scale for n in card))
            if voice:
                self.echo.setOpacity_(voice[0])
                self.echo.setTransform_(Q.CATransform3DMakeScale(voice[1], voice[1], 1))

    def place(self):
        """Where the tip is on the screen at this moment, also in the middle of a flight."""
        at = (self.body.presentationLayer() or self.body).position()
        return at.x, at.y

    # what moves
    def fly(self, flight):
        total, count = flight.total, max(12, round(flight.total * 120))
        poses = [flight.at(n / count) for n in range(count + 1)]
        places = [p[:2] for p in poses]
        walked = [0.0]
        for a, b in zip(places, places[1:], strict=False):
            walked.append(walked[-1] + math.dist(a, b))
        done, late = [w / (walked[-1] or 1.0) for w in walked], round(motion.WAKE * count)
        body = {
            "position.x": [p[0] for p in poses],
            "position.y": [p[1] for p in poses],
            "transform.rotation.z": [math.radians(p[2]) for p in poses],
            "transform.scale": [p[3] for p in poses],
        }
        wake = {
            "strokeEnd": done,
            "strokeStart": [0.0] * late + done[: len(done) - late],
            "opacity": [1.0, 1.0, 0.0],
        }
        lists = _native(**body, **wake)
        with drawing():
            self.body.setPosition_(flight.end)
            self.wake.setPath_(_through(places))
            for layer, keys in ((self.body, body), (self.wake, wake)):
                layer.addAnimation_forKey_(_together(total, *(_values(k, lists[k], total) for k in keys)), "flight")

    def jump(self, start, end):
        """With Reduce Motion: it fades out here and in there. Nothing crosses the screen."""
        times = [0.0, 0.4, 0.4, 1.0]
        with drawing():
            self.body.setPosition_(end)
            move = _together(
                JUMP,
                _values("position.x", [start[0], start[0], end[0], end[0]], JUMP, times),
                _values("position.y", [start[1], start[1], end[1], end[1]], JUMP, times),
                _values("opacity", [1.0, 0.0, 0.0, 1.0], JUMP, times),
            )
            self.body.addAnimation_forKey_(move, "flight")

    def stop(self, place):
        self.body.removeAnimationForKey_("flight")
        self.wake.removeAnimationForKey_("flight")
        self.put(place)

    def press(self, at, calm):
        """A light where the tip touches. It spreads and goes, and nothing stays around the button."""
        fades = _values("opacity", [0.0, 1.0, 0.0], TOUCH, [0.0, 0.15, 1.0])
        with drawing():
            self.touch.setPosition_(at)
            self.ring.setPosition_(at)
        spreads = () if calm else (_values("transform.scale", [0.3, 1.0], TOUCH),)
        self.touch.addAnimation_forKey_(self._slows_down(_together(TOUCH, fades, *spreads)), "press")
        if calm:
            return
        spring = Q.CASpringAnimation.animationWithKeyPath_("transform.scale")
        spring.setStiffness_(900)
        spring.setDamping_(26)
        spring.setMass_(1)
        spring.setFromValue_(0.82)
        spring.setToValue_(1.0)
        spring.setDuration_(spring.settlingDuration())
        self.dart.addAnimation_forKey_(spring, "press")
        wave = _together(
            TOUCH, _values("path", [_circle(3), _circle(24)], TOUCH), _values("opacity", [0.9, 0.0], TOUCH)
        )
        self.ring.addAnimation_forKey_(self._slows_down(wave), "press")

    def _slows_down(self, change):
        change.setTimingFunction_(Q.CAMediaTimingFunction.functionWithName_("easeOut"))
        return change

    def shake(self):
        steps = [5 * math.sin(6 * math.pi * n / 24) * (1 - n / 24) for n in range(25)]
        self.dart.addAnimation_forKey_(_values("transform.translation.x", steps, 0.36), "shake")

    def draw_check(self):
        self.check.addAnimation_forKey_(_values("strokeEnd", [0.0, 1.0], 0.22), "draw")


def _panel(frame, sky):
    """A see-through sheet over a whole display, above open menus. It takes no click, and asks to be left out
    of screenshots and of Accessibility, so that Echodive does not find itself on the screen."""
    panel = _window(0, NSPanel, KEEPS_YOUR_APP_IN_FRONT)
    panel.setFrame_display_(frame, False)
    panel.setLevel_(Q.CGWindowLevelForKey(Q.kCGScreenSaverWindowLevelKey))
    panel.setCollectionBehavior_(EVERY_SPACE | STAYS_PUT | NOT_IN_TURN | OVER_FULL_SCREEN)
    panel.setHasShadow_(False)
    panel.setHidesOnDeactivate_(False)
    panel.setSharingType_(0)
    view = NSView.alloc().initWithFrame_(((0, 0), frame[1]))
    view.setLayer_(Q.CALayer.layer())  # AppKit decides which way is up in this one, so the sky is inside it
    view.setWantsLayer_(True)
    view.layer().addSublayer_(sky)
    panel.setContentView_(view)
    for part in (panel, view):
        part.setAccessibilityElement_(False)
        part.setAccessibilityHidden_(True)
    return panel


def _displays():
    """The frame of every display as AppKit counts it, from the bottom, and its sharpness."""
    return [(s.frame(), s.backingScaleFactor()) for s in NSScreen.screens()]


def _when_displays_change(draw):
    NSNotificationCenter.defaultCenter().addObserverForName_object_queue_usingBlock_(
        NSApplicationDidChangeScreenParametersNotification, None, None, lambda _: safely(draw)()
    )


def _later(seconds, draw):
    """Also while a menu is open, when AppHelper.callLater sleeps."""
    timer = NSTimer.timerWithTimeInterval_repeats_block_(seconds, False, lambda _timer: safely(draw)())
    NSRunLoop.mainRunLoop().addTimer_forMode_(timer, NSRunLoopCommonModes)


class EchodiveBeat(NSObject):
    def tick_(self, _link):
        safely(self.step)()


def _every_picture(step):
    """Calls `step` before each new picture of the screen, until invalidate()."""
    beat = EchodiveBeat.alloc().init()
    beat.step = step
    link = NSScreen.mainScreen().displayLinkWithTarget_selector_(beat, "tick:")
    link.addToRunLoop_forMode_(NSRunLoop.mainRunLoop(), NSRunLoopCommonModes)
    return link


# ---- the cursor


@dataclass(frozen=True, eq=False)
class Aim:
    """One answer of show(): the thing, and the flight to it."""

    box: tuple | None
    menu: str
    flight: Flight
    began: float
    contact: float  # seconds until the tip is inside


class Halo:
    """The cursor that goes to the next button and says its name. Nothing is drawn around the button. Your own
    pointer stays where your hand left it. Every method can be called from any thread, returns at once and never
    fails."""

    def __init__(self):
        # any thread, with the lock
        self.lock = threading.RLock()
        self.aim = self.asked = None
        # changed by the main thread only
        self.stages, self.displays = [], None
        self.state, self.turn, self.since = None, 0, 0.0  # None: nothing is on the screen
        self.drawn, self.flown = None, None  # an Aim, and (the flight, when it left)
        self.goal = self.heads_for = (0.0, 0.0)  # where the tip must be, and where its last flight ends
        self.text, self.width, self.height = "", 0, CARD_HEIGHT  # of the card
        self.link, self.at, self.pace, self.ticked = None, (0.0, 0.0), (0.0, 0.0), 0.0
        self.level, self.heard, self.heard_at = 0.0, 0.0, 0.0
        self._soon(self._ready)  # the first cursor must not wait for its sheets
        _when_displays_change(self._ready)
        sys.setswitchinterval(0.0005)  # seconds, not 5 ms: how long a busy thread may keep Python from the drawing

    # ---- for everybody
    def show(self, box, label="", menu=None, says=""):
        """Go to the box. Returns the seconds until the tip is inside it, 0.0 when it is there or when
        there is nowhere to go. `menu`: the box is the title of a closed menu, and the label is in it. The
        whole path, "View > Zoom In", without a label is fine too. `says`: a sentence about it, instead of its name."""
        try:
            label, menu = _one_line(label), _one_line(menu)
            if menu and not label and ">" in menu:
                menu, _, label = (part.strip() for part in menu.rpartition(">"))
            return self._show(_area(box), label, menu[:24], _one_line(says, 600))
        except Exception as e:
            print("overlay:", e)
            return 0.0

    def pressed(self):
        """The press happened."""
        self._soon(self._press)

    def leave(self):
        """What it points at will not be pressed."""
        self._end_with(self._leave)

    def says(self, text):
        """A sentence that is about no place: it stays where it is."""
        self._soon(self._say, "say", _one_line(text, 600))

    def warns(self, text):
        """Somebody tries to trick you."""
        self._soon(self._say, "warn", _one_line(text, 600))

    def asks(self, text):
        """It waits for your yes or no."""
        self._soon(self._say, "ask", _one_line(text))

    def done(self, text=""):
        self._soon(self._say, "done", _one_line(text))

    def fails(self, text=""):
        self._soon(self._say, "bad", _one_line(text))

    def listens(self, level, words=""):
        """Your voice, from 0 to 1, and the words so far. It never disturbs a flight or a question."""
        self._soon(self._listen, level, _tail(words))

    def thinks(self):
        self._soon(self._think)

    def hide(self):
        self._end_with(self._fade)

    # ---- on the thread that asks
    def _soon(self, draw, *args):
        safely(AppHelper.callAfter)(safely(draw), *args)

    def _end_with(self, draw):
        with self.lock:  # or it could take away what another thread shows after it
            self.asked = None  # the same box is a new flight from now on
            self._soon(draw)

    def _show(self, box, label, menu, says=""):
        if box is None and not menu:
            self.says(says) if says else self.leave()
            return 0.0
        asked, now = (box, menu, label if menu else ""), time.monotonic()
        with self.lock:  # so that the drawings come in the same order as the plans
            if self.asked != asked:
                self.aim, self.asked = self._plan(box, label, menu, now), asked
            aim = self.aim
            self._soon(self._go, aim, label, says)
        return max(0.0, aim.began + aim.contact - now)

    def _plan(self, box, label, menu, now):
        target = box
        end = box and (box[0] + box[2] / 2, box[1] + box[3] / 2)
        if menu:
            width = _width(_words(label, menu))
            corner = _card_for_menu(box, width)
            target, end = (*corner, width, CARD_HEIGHT), _end_of(corner, width)
        start, pace = self._leaves_from(now)
        flight = Flight(start, end, motion.seconds(math.dist(start, end), min(target[2:])), pace)
        contact = flight.arrives(target) if box else 0.0  # 0.0: it is there already
        if contact:
            contact = JUMPED if _calm() else min(flight.total, contact + ONE_PICTURE)
        return Aim(box, menu, flight, now, contact)

    def _leaves_from(self, now):
        """The place and the pace of the cursor, as far as another thread can know them."""
        if self.aim:  # it points at something, or is on its way
            part = (now - self.aim.began) / self.aim.flight.total
            return self.aim.flight.at(part)[:2], self.aim.flight.velocity(part)
        if self.state is None:
            return _your_pointer(), (0.0, 0.0)
        return (self.at, self.pace) if self.link else (self.goal, (0.0, 0.0))

    # ---- on the main thread
    def _ready(self):
        """One stage for each display, new ones when a display comes or goes."""
        displays = _displays()
        if displays == self.displays:
            return
        _areas.cache_clear()
        self._gone()
        for stage in self.stages:
            stage.panel.close()
        self.displays, self.stages = displays, []
        for frame, scale in displays:
            (x, y), (w, h), top = *frame, displays[0][0].size.height
            stage = Stage(((x, top - y - h), (w, h)), scale)
            stage.panel = _panel(frame, stage.sky)
            self.stages.append(stage)

    def _go(self, aim, label, says=""):
        self._ready()
        new = aim is not self.drawn
        self.drawn = aim
        says = "" if aim.menu else says  # there the name shows which entry of the menu it is
        self._enter("say" if says else "act", says or label, aim.menu, aim if new else None)

    def _head_for(self, end, hidden, aim=None):
        """Fly there from where it is, as fast as it goes now. With an aim: in the time that show() promised."""
        place, pace = (_your_pointer(), (0.0, 0.0)) if hidden else self._here()
        self._stop_following()
        self.goal = self.heads_for = end
        if (aim and not aim.box) or _calm():
            self.flown = None
            self._each("put", end) if hidden else self._each("jump", place, end)
            return
        total = motion.seconds(math.dist(place, end))
        if aim:
            total = aim.flight.total
        if aim and aim.contact:  # what Python lost before this moment, the flight wins back
            total = max(0.1, total - (time.monotonic() - aim.began) * total / aim.contact)
        flight = Flight(place, end, total, pace)
        self._each("fly", flight)
        self.flown = flight, time.monotonic()

    def _here(self):
        """The place and the pace of the cursor on the screen at this moment."""
        if self.link:
            return self.at, self.pace
        pace = (0.0, 0.0)
        if self.flown:
            flight, began = self.flown
            pace = flight.velocity((time.monotonic() - began) / flight.total)
        return self.stages[0].place(), pace

    def _press(self):
        if self.drawn and self.state in ("act", "ask", "press"):
            self._enter("press")
            self._each("press", self.goal, _calm())

    def _say(self, state, text):
        self._ready()
        if self.state is None:
            self._follow()  # it points at nothing: it says it beside your pointer
        self._enter(state, text or None)
        if state == "done" and not _calm():
            self._each("draw_check")
        elif state == "bad" and not _calm():
            self._each("shake")

    def _listen(self, level, words):
        level = min(1.0, max(0.0, float(level)))
        if self.state != "listen" and (
            not level or self.state in ("act", "say", "ask", "warn") or self._to_be_seen() > 0
        ):
            return  # a level of 0 is the end of a voice: it comes when the button is perhaps pressed already
        self.heard, self.heard_at = level, time.monotonic()
        if self.state == "listen":
            if words != self.text:
                self._enter("listen", words)
            return
        self._ready()
        self.level = 0.0
        self._follow()
        self._enter("listen", words)

    def _to_be_seen(self):
        """Seconds that a press or a message must still stay."""
        return self.since + SEEN - time.monotonic() if self.state in ("press", "done", "bad") else 0.0

    def _think(self):
        if self.state in ("act", "ask", "think"):
            return
        if (left := self._to_be_seen()) > 0:
            self._then(left, self._think)
            return
        self._ready()
        if self.state is None:
            self._follow()
        self._forget()
        self._enter("think", None if self.link else "")

    def _leave(self):
        if self.state in (*SPEAKS, "think"):
            self._fade()

    def _fade(self):
        if self.state in (None, "fade"):
            return
        self._stop_following()
        with self.lock:
            if self.aim is self.drawn:
                self.asked = None
        self.state, self.turn = "fade", self.turn + 1
        self._then(FADES + 0.05, self._faded)
        self._each("fade", 0.0, FADES)

    def _faded(self):
        with self.lock:  # another thread may have planned a flight from here, and its drawing comes next
            wanted = self.aim is not None and self.aim is not self.drawn
        if not wanted:
            self._gone()

    def _gone(self):
        self._stop_following()
        self._forget()
        self.state, self.turn, self.text = None, self.turn + 1, ""
        self.flown = self.heads_for = None
        for stage in self.stages:
            stage.panel.orderOut_(None)
        self._each("fade", 0.0, 0.0)
        self._each("clear")

    def _forget(self):
        """It points at nothing any more. A newer aim of another thread stays."""
        with self.lock:
            if self.aim is self.drawn:
                self.aim = self.asked = None
        self.drawn = None

    # what every state does
    def _enter(self, state, text=None, menu="", aim=None):
        """`text` None: the card stays as it is."""
        hidden = self.state is None
        self.state, self.turn, self.since = state, self.turn + 1, time.monotonic()
        # first, so that a problem below never leaves it on the screen
        self._then(STAYS.get(state, SILENCE), self._time_is_up)
        if text is not None:
            self.text = text
            self._write(text, menu)
        parts = set(SHOWS.get(state, ()))
        if self.text:
            parts.add("card")
        self._each("look", state if state in COLORS else "act", parts)
        self._each("fade", 1.0, APPEARS)
        if hidden:
            for stage in self.stages:
                stage.panel.orderFrontRegardless()
        if self.drawn and self.goal != self.heads_for:
            self._head_for(self.goal, hidden, aim)  # the last thing, so that nothing slow comes after it
        Q.CATransaction.flush()  # now, not at the end of this turn of the loop

    def _time_is_up(self):
        """While it listens, the time counts from your last sound."""
        left = self.heard_at + SILENCE - time.monotonic() if self.state == "listen" else 0.0
        if left > 0:
            self._then(left, self._time_is_up)
        else:
            self._fade()

    def _write(self, text, menu):
        if self.state in ("say", "warn") and text:
            words, (wide, high) = _sentence(text)
            width = wide + 32
        else:
            words, high = _words(text, menu, newest=self.state == "listen"), 0
            width = _width(words)
        self.height = _card_height(high)
        self._each("write", words, width, high)
        if self.drawn is None:
            corner = self._card_beside(width)
        elif self.drawn.menu:
            corner = _card_for_menu(self.drawn.box, width)
            self.goal = _end_of(corner, width)
        else:
            corner = _card_for_button(self.drawn.box, width, self.height)
            self.goal = self.drawn.flight.end
        self.width = width
        self._each("put", None, corner)

    def _card_beside(self, width):
        x, y = self.at if self.link else self.goal
        return _card_at((x, y), x - 6, y + 54, y - 12, width, height=self.height)

    def _each(self, name, *args):
        for stage in self.stages:
            getattr(stage, name)(*args)

    def _then(self, seconds, draw, *args):
        """Later, unless something else is shown by then."""
        turn = self.turn
        _later(seconds, lambda: draw(*args) if self.turn == turn else None)

    # beside your pointer
    def _follow(self):
        if self.link:
            return
        self.at, self.pace = (_beside_pointer(), (0.0, 0.0)) if self.state is None else self._here()
        self._forget()
        self.flown = self.heads_for = None
        self._each("stop", self.at)
        self.ticked = time.monotonic()
        self.link = _every_picture(self._tick)

    def _stop_following(self):
        if self.link:
            self.link.invalidate()
            self.goal, self.link = self.at, None

    def _tick(self):
        now = time.monotonic()
        since, self.ticked = now - self.ticked, now
        steps = [motion.follow(*xy, since) for xy in zip(self.at, self.pace, _beside_pointer(), strict=True)]
        self.at, self.pace = tuple(s[0] for s in steps), tuple(s[1] for s in steps)
        voice = None
        if self.state == "listen":
            heard = self.heard if now - self.heard_at < 0.15 else 0.0
            self.level = motion.swell(self.level, heard, since)
            voice = 0.35 + 0.65 * self.level, 1.0 if _calm() else 1 + 0.35 * self.level
        self._each("put", self.at, self._card_beside(self.width) if self.text else None, voice)


class Pill:
    """Main thread only."""

    def __init__(self):
        self.window, self.label, self.text = None, None, ""
        self.show = safely(self._show)

    def _show(self, text):
        if text == self.text:
            return
        self.text = text
        if self.window is None:
            self.window = _window(15)
            layer = self.window.contentView().layer()
            layer.setBackgroundColor_(_rgb(CARD, 0.94))
            layer.setBorderWidth_(0.75)
            layer.setBorderColor_(_rgb(WHITE, 0.22))
            self.label = NSTextField.labelWithString_("")
            self.label.setTextColor_(NSColor.whiteColor())
            self.label.setFont_(NSFont.systemFontOfSize_(13))
            self.window.contentView().addSubview_(self.label)
        if not text:
            self.window.orderOut_(None)
            return
        self.label.setStringValue_(text)
        self.label.sizeToFit()
        size, area = self.label.frame().size, NSScreen.mainScreen().visibleFrame()
        width = size.width + 32
        x = area.origin.x + (area.size.width - width) / 2
        self.window.setFrame_display_(NSMakeRect(x, area.origin.y + area.size.height - 38, width, 30), True)
        self.label.setFrameOrigin_((16, (30 - size.height) / 2))
        self.window.orderFrontRegardless()


def _play(halo, beat, wait=time.sleep):
    """Every state, one after the other, on things that are not there."""
    left, top, w, h = _areas()[0]
    button = (left + w * 0.62, top + h * 0.4, 110, 32)
    for n in range(30):
        halo.listens(abs(math.sin(n / 3)), "open the first conversation"[: n + 6])
        wait(beat / 30)
    halo.thinks()
    wait(beat)
    wait(max(beat / 2, halo.show((left + w * 0.3, top + h * 0.3, 90, 30), "Send")))
    halo.pressed()
    wait(beat)
    halo.show((left + w * 0.15, top + h * 0.75, 200, 40), "Not this one")
    wait(0.1)  # it changes its mind on the way
    halo.show(button, "Delete")
    wait(beat / 2)
    halo.asks("Press “Delete”?")
    wait(beat)
    halo.done("Deleted")
    wait(beat)
    halo.show((left + 60, top + 2, 45, 22), "Previous Chat", "View")
    wait(beat / 2)
    halo.pressed()
    wait(beat)
    halo.fails("I see no “first”")
    wait(beat)
    halo.hide()


def demo(seconds=8):
    """Plays the whole cursor on your real screen, over what you do. It presses nothing."""
    NSApplication.sharedApplication().setActivationPolicy_(1)  # no icon in the Dock
    halo = Halo()
    threading.Thread(target=safely(_play), args=(halo, seconds / 9), daemon=True).start()
    NSRunLoop.mainRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds + 1))


if __name__ == "__main__":
    demo()
