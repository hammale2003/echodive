"""How the cursor of Echodive moves: where it is at every moment of a flight. Only numbers: no window, no macOS.

Points are counted from the top left, so the cursor, which points up and to the left, leads with its tip
when it moves up and to the left. `u` is the part of the flight that is over, from 0 to 1."""

import math
from dataclasses import dataclass
from functools import cached_property

SETTLE = 7.5  # how far the spring runs in one flight: it is 99.5 % there before the last correction
LEAN = 22.0  # degrees, at full speed
WAKE = 0.16  # the light behind the cursor is this part of the flight later
CLOSE = 14  # points from the middle of the button: near enough to press
PULL = 22.0  # how hard it is pulled to your pointer: 90 % there after 0.18 s
RISES, FALLS = 0.04, 0.18  # seconds: the arcs jump up with your voice and come down slowly


def seconds(distance, size=24):
    """Longer for a far and small target, like a hand: 0.2 s next door, 0.4 s across the screen."""
    return min(0.42, 0.11 + 0.052 * math.log2(1 + distance / max(16, min(size, 80))))


def glide(u):
    """From 0 to 1 as a spring without a bounce: it leaves at once and lands softly."""
    x = SETTLE * min(1.0, max(0.0, u))
    return (1 - (1 + x) * math.exp(-x)) / (1 - (1 + SETTLE) * math.exp(-SETTLE))


def speed(u):
    """How fast glide() goes, 1.0 at the fastest moment."""
    x = SETTLE * min(1.0, max(0.0, u))
    return x * math.exp(1 - x)


def bend(start, end):
    """The middle point of the curve, on the side that lets the cursor arrive point first."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    far = math.hypot(dx, dy) or 1.0
    lift = min(0.14 * far, 70)
    side = lift if dx > dy else -lift  # the last stretch then goes up and to the left as much as it can
    return (start[0] + end[0]) / 2 - dy / far * side, (start[1] + end[1]) / 2 + dx / far * side


@dataclass(frozen=True)
class Flight:
    start: tuple
    end: tuple
    total: float  # seconds
    push: tuple = (0.0, 0.0)  # points per second: the speed it had when it changed its mind

    @cached_property
    def middle(self):
        return bend(self.start, self.end)

    def at(self, u):
        """x, y, lean in degrees and size. The push fades away, so the end is always exact."""
        u = min(1.0, max(0.0, u))
        s, v, carry = glide(u), speed(u), self.total * u * (1 - u) ** 3
        a, b, c = (1 - s) ** 2, 2 * (1 - s) * s, s * s
        (x0, y0), (x1, y1), (x2, y2) = self.start, self.middle, self.end
        x = a * x0 + b * x1 + c * x2 + self.push[0] * carry
        y = a * y0 + b * y1 + c * y2 + self.push[1] * carry
        back_x = (1 - s) * (x0 - x1) + s * (x1 - x2)
        back_y = (1 - s) * (y0 - y1) + s * (y1 - y2)
        drag = math.atan2(back_y, back_x) - math.pi / 4  # at rest its tail is down and to the right
        short = min(1.0, math.dist(self.start, self.end) / 40)  # a tiny step is not worth a wag of the tail
        return x, y, LEAN * v * short * math.sin(drag), 1 + 0.08 * v * short

    def velocity(self, u):
        """Points per second at that moment, for the push of the next flight."""
        if not 0 <= u < 1:
            return 0.0, 0.0
        moment = 0.00001
        (x0, y0), (x1, y1) = self.at(u)[:2], self.at(u + moment)[:2]
        return (x1 - x0) / (moment * self.total), (y1 - y0) / (moment * self.total)

    def arrives(self, box):
        """Seconds until the tip is inside the box and stays there: press then, the last points can wait."""
        x, y, w, h = box

        def inside(u):
            px, py = self.at(u)[:2]
            return x <= px <= x + w and y <= py <= y + h and math.dist((px, py), self.end) < CLOSE

        steps = 100
        while steps > 0 and inside((steps - 1) / 100):
            steps -= 1
        return self.total * steps / 100


def follow(place, pace, target, dt):
    """One step beside your pointer: the new place and pace. A spring that never swings past, and that gives
    the same path for short and long steps, so a busy Mac does not make it shake."""
    away = place - target
    turn, left = (pace + PULL * away) * dt, math.exp(-PULL * dt)
    return target + (away + turn) * left, (pace - PULL * turn) * left


def swell(shown, heard, dt):
    """The strength of the arcs, a moment later."""
    return heard + (shown - heard) * math.exp(-dt / (RISES if heard > shown else FALLS))
