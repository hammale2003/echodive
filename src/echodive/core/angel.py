"""Your guardian. While your voice is on, the model on this Mac reads the window in front. It warns you when somebody in
it tries to trick you out of money, a password or a code: a parcel that costs 1.99 €, a "new number" of your child, a
page that looks like your bank. It touches nothing. What it reads never leaves this Mac and is not saved."""

import re
import threading

from .tricks import a_window

MOST = 4000  # characters of a window
LEAST = 15  # characters that must be new in it. A clock is nothing new, but “tell me the code” is
KNOWN = 5000  # lines that it remembers


class Angel:
    def __init__(self, diver, warn, language=lambda: "", talking=lambda: False):
        """`warn` shows and says the warning. `language`: the one that you speak. `talking`: do you talk right now?
        Then the model is yours."""
        self.diver, self.warn, self.language, self.talking = diver, warn, language, talking
        self.known, self.warned, self.working = {}, set(), threading.Lock()

    def look(self, screen):
        """Read it on a thread of its own, when something new stands there. You never wait for this."""
        if not self.may_look(screen) or not self.working.acquire(blocking=False):
            return False
        lines = [line for line in screen.read(MOST).splitlines() if line.strip()]
        if sum(len(line) for line in lines if line not in self.known) < LEAST:
            self.working.release()
            return False
        threading.Thread(target=self._read, args=(screen, lines), daemon=True).start()
        return True

    def may_look(self, screen):
        """Only with a model on this Mac: a window that you did not ask about goes to no cloud."""
        d = self.diver
        return bool(d.cfg["guard"] and screen and not screen.hidden and d.on and d.listens and not d.busy.locked())

    def _still_there(self, screen):
        return not self.diver.busy.locked() and self.diver.seen_ahead[0] is screen

    def _read(self, screen, lines):
        try:
            window = a_window(screen.app, screen.title, screen.page, "\n".join(lines))
            notes = self.diver.model.trick(window, lambda: self._still_there(screen) and not self.talking())
            if notes is None or not self._still_there(screen):
                return  # you went on, so this is read again later
            self.known |= dict.fromkeys(lines)
            for line in list(self.known)[:-KNOWN]:
                del self.known[line]
            who = tuple(re.findall(r"^(?:FROM|ADDRESS): (.*?) *$", notes, re.M))
            if notes and who not in self.warned and (text := self.diver.model.warning(notes, self.language())):
                self.warned.add(who)
                self.warn(text)
        except Exception as e:  # it is an extra pair of eyes. Nothing else may stop because of it
            print("guardian:", e, flush=True)
        finally:
            self.working.release()
