"""Which words of a text are meant, and which value of a slider. Plain code: when it is not certain, nothing is
touched, and the model reads why."""

import difflib
import re

# A model writes plain quotes and spaces where a mail has round quotes and fixed spaces. One letter for one letter, so
# that a place in the one is the same place in the other.
_ALIKE = str.maketrans("’‘“”\u00a0\u202f\u2028\r", "''\"\"  \n\n")


def number(n):
    """As short as it can be written: 0, 42.25, 36000."""
    return f"{round(n, 2):.12g}"


def clock(seconds):
    """0:42, 9:05 or 1:24:02."""
    minutes, seconds = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


def counts_seconds(value, limits, told):
    """Is this slider the time of a video or a song? What it says about itself proves it, in any language: "7 Minutes
    11 Seconds of 10 Minutes 34 Seconds" is 431 of 634."""
    parts = [int(n) for n in re.findall(r"\d+", told)]

    def is_time(some, wanted):
        total = 0
        for part in some:
            total = total * 60 + part
        return 0 < len(some) < 4 and abs(total - wanted) < 2

    ways = range(1, len(parts))
    return any(is_time(parts[:n], value) and is_time(parts[n:], limits[1]) and len(parts) - n > 1 for n in ways)


def same_words(a, b):
    """Is it the same text, whatever kind of quotes and spaces it has?"""
    return a.translate(_ALIKE).split() == b.translate(_ALIKE).split()


def only_place(text, old):
    """(where they begin, how long they are) for words that stand in a text exactly once."""
    flat, words = text.translate(_ALIKE), old.translate(_ALIKE)
    for wanted in dict.fromkeys((words, words.strip())):
        if not wanted:
            break
        pattern = "".join(r"\s+" if p.isspace() else re.escape(p) for p in re.split(r"(\s+)", wanted))
        for how in (0, re.I):
            found = [m.span() for m in re.finditer(pattern, flat, how)]
            if len(found) > 1:  # "am" is in "same" too
                whole = [m.span() for m in re.finditer(rf"(?<!\w){pattern}(?!\w)", flat, how)]
                found = whole if len(whole) == 1 else found
            if len(found) == 1:
                return found[0][0], found[0][1] - found[0][0]
            if found:
                raise RuntimeError(f"“{old}” is there {len(found)} times. Quote more of the words around the right one")
    raise RuntimeError(f"“{old}” is not in that text. Quote it exactly as it stands there")


def _with_its_lines(before, after):
    """A small model may lose an empty line while it changes something else. Between two words that stayed next to
    each other everything stays as it was, and so do the empty lines beside what is new."""
    old, new = re.split(r"(\s+)", before), re.split(r"(\s+)", after)  # words, and what stands between them
    if old[1::2] == new[1::2]:
        return after
    for how, a, b, c, d in difflib.SequenceMatcher(None, old[::2], new[::2], autojunk=False).get_opcodes():
        if how == "equal":
            new[2 * c + 1 : 2 * d - 2 : 2] = old[2 * a + 1 : 2 * b - 2 : 2]
            continue
        sides = [(old[2 * a - 1 : 2 * a], 2 * c - 1), (old[2 * b - 1 : 2 * b], 2 * d - 1)]  # before it, and behind it
        if how == "insert":  # there was only one place, and the new words come before the empty line
            sides = sides[1:] if "\n" in "".join(new[2 * d - 1 : 2 * d]) else sides[:1]
        elif how == "delete":
            sides.sort(key=lambda side: "".join(side[0]).count("\n"))
        for gap, at in sides:
            if gap and 0 < at < len(new) and "\n" in gap[0] and "\n" in new[at]:
                new[at] = gap[0]
    return "".join(new)


def correction(before, after):
    """(the words that go, the words that come) for a text that a model wrote again: as few as possible, and enough
    of them to be found only once. ("", all of it) when nothing smaller will do, and None when nothing changed."""
    lines = {line.rstrip(): line for line in before.split("\n")}  # with the spaces that end some of them
    after = "\n".join(lines.get(line.rstrip(), line.rstrip()) for line in after.split("\n"))
    if same_words(before, after):
        return None
    after = _with_its_lines(before, after)
    start = end = 0
    most = min(len(before), len(after))
    while start < most and before[start] == after[start]:
        start += 1
    while end < most - start and before[-1 - end] == after[-1 - end]:
        end += 1
    while True:
        while start and not before[start - 1].isspace():  # whole words
            start -= 1
        while end and not before[len(before) - end].isspace():
            end -= 1
        old, new = before[start : len(before) - end], after[start : len(after) - end]
        try:
            if old.strip() and only_place(before, old) == (start, len(old)):
                return old, new
        except RuntimeError:
            pass  # it is there more than once, so a word more on both sides
        if not start and not end:
            return "", after
        start, end = max(0, start - 1), max(0, end - 1)


def nearest(text, part, place):
    """Where `part` stands in the text, as near as possible to a place, or None."""
    flat, wanted, found, at = text.translate(_ALIKE), part.translate(_ALIKE), None, -1
    while wanted and (at := flat.find(wanted, at + 1)) >= 0:
        if found is None or abs(at - place) < abs(found - place):
            found = at
    return found


def value_of(asked, now, limits):
    """The value that a slider should get: "540", "50%" of its range, or "+30" from where it is now. "9:00" is a
    moment of a video, which counts in seconds."""
    low, high = limits or (None, None)
    if ":" in asked:
        seconds = 0
        for part in asked.strip("+-").split(":"):
            seconds = seconds * 60 + int(part)
        asked = asked[: len(asked) - len(asked.lstrip("+-"))] + str(seconds)
    number = float(asked.strip("+%").replace(",", "."))
    by = asked[0] == "+" or asked[0] == "-" and not (limits and low < 0)
    if asked.endswith("%"):
        if limits is None:
            raise RuntimeError("the range of this slider is not known")
        number = (high - low) * number / 100 + (0 if by else low)
    if by:
        if now is None:
            raise RuntimeError("this slider does not say where it is, so give it a value of its range")
        number += now
    if limits and not low <= number <= high:
        if not by:
            raise RuntimeError(f"{asked} is outside of its range, which goes from {low:g} to {high:g}")
        number = min(max(number, low), high)
    return number
