"""Shortcuts made of modifier keys only, so they never type a letter into your app.

Hold Ctrl+Option          talk, until you let go
Tap  Ctrl+Option twice    talk without holding a key, until you do it again
Tap  Ctrl+Option+Cmd      switch on or off
Esc Esc                   stop
Esc                       stop talking
"""

CTRL, ALT, CMD = "ctrl", "alt", "cmd"
TALK, SWITCH = {CTRL, ALT}, {CTRL, ALT, CMD}


class Chords:
    HOLD, TAP, DOUBLE = 0.35, 1.0, 1.0

    def __init__(self):
        self.held, self.since, self.spoiled = set(), 0.0, False
        self.talking, self.escape, self.tapped = False, -9.0, -9.0

    def modifiers(self, held, now):
        """The held modifier keys changed. Returns an event name or None."""
        before, self.held = self.held, set(held)
        event = None
        if self.talking:
            self.talking, self.spoiled, event = False, True, "talk_end"
        elif before == SWITCH and not self.spoiled and now - self.since < self.TAP:
            self.spoiled, event = True, "switch"
        elif before == TALK and self.held < TALK and not self.spoiled and now - self.since < self.HOLD:
            self.spoiled = True
            event, self.tapped = ("live", -9.0) if now - self.tapped < self.DOUBLE else (None, now)
        elif self.held in (TALK, SWITCH) and len(self.held) > len(before):
            self.since = now
        elif not self.held <= SWITCH:
            self.spoiled = True
        if not self.held:
            self.spoiled = False
        return event

    def key(self, escape, now):
        """Any other key went down. It cancels a chord that has not started."""
        if self.held:
            self.spoiled = True
        if not escape:
            self.escape = -9.0
            return None
        double = now - self.escape < self.DOUBLE
        self.escape = -9.0 if double else now
        return "stop" if double else "quiet"

    def tick(self, now):
        ready = self.held == TALK and not self.spoiled and not self.talking
        if ready and now - self.since >= self.HOLD:
            self.talking = True
            return "talk_start"
        return None
