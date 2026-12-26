"""The bar of Echodive on a PC, at the bottom of your screen. You write an order in it, and see what is being done.

Your app stays in front: only a click into the field takes the keys, and they go back with Enter. Only the thread that
made the bar may draw, so all others put into a queue what they want to show."""

import contextlib
import queue
import threading
import time
import tkinter as tk

from . import api

WIDE, EDGE, ABOVE = 600, 12, 14  # how wide it is, the space inside, and between it and the taskbar
BACK, FIELD, WHITE, GREY, BLUE = "#17181d", "#24262d", "#ffffff", "#a5a9b5", "#1f8fff"
LETTERS = "Segoe UI"
WRITE = "For example: open Notepad and write hello"
ANSWER = "Write your answer"
TICK = 25  # milliseconds between two looks at what is new, and at the Escape key
TWICE = 0.6  # seconds between the two Escapes that stop everything
SETTLES = 0.4  # seconds. A click so soon was meant for what is under the question
QUIET, THROUGH = 0x80 | 0x8000000, 0x80000 | 0x20  # window styles: no button in the taskbar and no keys, and no mouse
UNSEEN = 0x11  # it is on no picture of the screen
ROUND = 2
HOTKEY, WIN_ALT, LETTER_E, WAS_PRESSED = 1, 0x8 | 0x1 | 0x4000, 0x45, 0x312


class Bar:
    """`app` gets what you do: go(text), stop(), practise(on), leave(). And it says what is going on: status()."""

    def __init__(self, app, practice=True):
        api.in_pixels()
        self.app, self.todo, self.question, self.since = app, queue.SimpleQueue(), None, 0.0
        self.works, self.note, self.practice = True, "", practice  # `works`: it is there, so you can answer
        self.lock, self.passes = threading.Lock(), 0
        self.down, self.escaped = False, -9.0
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Echodive")
        self.scale = api.scale(self.root.winfo_id())
        self.root.tk.call("tk", "scaling", self.scale * 96 / 72)  # Tk only knows how it was when you signed in
        self._build()
        self.root.update_idletasks()
        self.id = api.user32.GetAncestor(self.root.winfo_id(), 2)
        self._style()
        self.root.after(TICK, self._tick)
        threading.Thread(target=self._wait_for_the_keys, daemon=True).start()

    # what it looks like
    def _size(self, points):
        return round(points * self.scale)

    def _text(self, inside, size=10, colour=WHITE, bold=False, **more):
        return tk.Label(
            inside, font=(LETTERS, size, "bold" if bold else "normal"), fg=colour, bg=inside["bg"], bd=0, **more
        )

    def _button(self, inside, text, colour, chosen, bold=False):
        button = self._text(inside, 10, WHITE, bold, text=text, padx=self._size(12), pady=self._size(5), cursor="hand2")
        button["bg"] = colour
        button.bind("<ButtonRelease-1>", lambda _: chosen())
        return button

    def _build(self):
        edge, root = self._size(EDGE), self.root
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=BACK)
        self.above = tk.Frame(root, bg=BACK)  # the question, when there is one
        wrap = self._size(WIDE) - 2 * edge
        self.what = self._text(self.above, 12, bold=True, justify="left", anchor="w", wraplength=wrap)
        self.why = self._text(self.above, 10, GREY, justify="left", anchor="w", wraplength=wrap)
        self.written = self._text(self.above, 11, justify="left", anchor="w", wraplength=wrap)
        self.choice = tk.Frame(self.above, bg=BACK)
        self._button(self.choice, "Yes", BLUE, lambda: self._choose(True), bold=True).pack(side="right")
        self._button(self.choice, "No", FIELD, lambda: self._choose(False)).pack(side="right", padx=self._size(8))
        line = self.line = tk.Frame(root, bg=BACK)
        self._button(line, "✕", BACK, self.app.leave).pack(side="right")
        self._button(line, "Stop", FIELD, self.app.stop).pack(side="right", padx=self._size(6))
        self.tick = self._button(line, "", FIELD, self._practise)
        self.tick.pack(side="right")
        self.field = tk.Entry(
            line, font=(LETTERS, 11), bg=FIELD, fg=GREY, insertbackground=WHITE, relief="flat", bd=self._size(7)
        )
        self.field.pack(side="left", fill="x", expand=True, padx=(0, self._size(8)))
        self.field.bind("<Button-1>", lambda _: self._take_the_keys())
        self.field.bind("<Return>", self._enter)
        self.field.bind("<Escape>", lambda _: self._give_back())
        self.field.bind("<FocusIn>", lambda _: self._hint(False))
        self.field.bind("<FocusOut>", lambda _: self._hint(True))
        self.now = self._text(root, 9, GREY, justify="left", anchor="w", wraplength=wrap)
        self.now.pack(side="bottom", fill="x", padx=edge, pady=(self._size(4), self._size(8)))
        line.pack(side="bottom", fill="x", padx=edge, pady=(edge, 0))
        self.hint = ""
        self._hint(True)
        self._show_practice()

    def _style(self):
        """The things that only Windows itself can do."""
        self.root.deiconify()
        self._place()
        self.root.update()
        style = api.user32.GetWindowLongW(self.id, -20)
        api.user32.SetWindowLongW(self.id, -20, style | QUIET | 0x80000)
        api.user32.SetLayeredWindowAttributes(self.id, 0, 255, 2)
        api.user32.SetWindowDisplayAffinity(self.id, UNSEEN)
        api.round_corners(self.id, ROUND)

    def _place(self):
        """At the bottom, in the middle. It grows upwards."""
        self.root.update_idletasks()
        left, top, right, bottom = api.free_screen()
        wide, high = self._size(WIDE), self.root.winfo_reqheight()
        x, y = left + (right - left - wide) // 2, bottom - high - self._size(ABOVE)
        self.root.geometry(f"{wide}x{high}+{x}+{max(top, y)}")

    def _hint(self, shown):
        """What stands in the empty field, in grey. It goes when you begin to write."""
        if shown and not self.field.get():
            self.hint = ANSWER if self.question and self.question.kind == "text" else WRITE
            self.field.insert(0, self.hint)
            self.field["fg"] = GREY
        elif not shown and self.hint:
            self.field.delete(0, "end")
            self.field["fg"], self.hint = WHITE, ""

    def _show_practice(self):
        self.tick["text"] = "Practice" if self.practice else "For real"
        self.tick["bg"] = BLUE if self.practice else FIELD

    # what you do
    def _practise(self):
        self.practice = not self.practice
        self._show_practice()
        self.app.practise(self.practice)

    def _take_the_keys(self):
        """The field is the only part of the bar that you write in."""
        api.to_front(self.id)
        self.field.focus_force()

    def _give_back(self):
        """The keys go to your app again."""
        self.root.focus_set()
        if window := api.front():
            api.to_front(window.id)

    def _enter(self, _event):
        text = "" if self.hint else self.field.get().strip()
        self.field.delete(0, "end")
        self._give_back()
        if text:
            threading.Thread(target=self.app.go, args=(text,), daemon=True).start()

    def _choose(self, answer):
        if self.question and time.monotonic() - self.since > SETTLES:
            self.question.put(answer)
            self._hide()

    def _wait_for_the_keys(self):
        """Win+Alt+E puts the cursor into the field, wherever you are."""
        user32 = api.user32
        if not user32.RegisterHotKey(None, HOTKEY, WIN_ALT, LETTER_E):
            return  # another program has it
        message = api.w.MSG()
        while user32.GetMessageW(api.byref(message), None, 0, 0) > 0:
            if message.message == WAS_PRESSED:
                self.todo.put(self._take_the_keys)

    # what others show
    def _tick(self):
        with contextlib.suppress(queue.Empty):
            while self.works:
                self.todo.get_nowait()()
        if not self.works:
            return
        self._look_for_escape()
        text = self.note or self.app.status()
        if self.now["text"] != text:
            self.now["text"] = text
            self._place()
        self.root.after(TICK, self._tick)

    def _look_for_escape(self):
        down, now = api.escape_is_down(), time.monotonic()
        if down and not self.down:
            if now - self.escaped < TWICE:
                self.app.stop()
            self.escaped = now
        self.down = down

    def show(self, box, name, says="", menu=None):
        """What is meant now, in words. A cursor that flies there is for later. No time is needed for that."""
        self.note = says or ""
        return 0.0

    def says(self, text):
        self.note = text

    def leave(self):
        self.note = ""

    def pressed(self):
        self.note = ""

    @contextlib.contextmanager
    def aside(self):
        """The mouse goes through the bar for a moment, because it may stand in front of a button."""
        with self.lock:
            self.passes += 1
            self._pass(True)
        try:
            yield
        finally:
            with self.lock:
                self.passes -= 1
                self._pass(self.passes > 0)

    def _pass(self, through):
        style = api.user32.GetWindowLongW(self.id, -20)
        api.user32.SetWindowLongW(self.id, -20, style | THROUGH if through else (style | THROUGH) & ~0x20)

    # questions
    def ask(self, question):
        self.todo.put(lambda: self._show(question))

    def close(self):
        self.todo.put(self._hide)

    def _show(self, question):
        if question.done:
            return
        self.question, self.since = question, time.monotonic()
        for part, text in zip((self.what, self.why, self.written), question.parts, strict=True):
            part["text"] = text
            part.pack_forget()
            if text:
                part.pack(fill="x", pady=(0, self._size(4)))
        self.choice.pack_forget()
        if question.kind == "confirm":
            self.choice.pack(fill="x", pady=(self._size(6), 0))
        self.above.pack(side="top", fill="x", padx=self._size(EDGE), pady=(self._size(EDGE), 0))
        self._place()
        if question.kind == "text":
            self._hint(False)
            self._take_the_keys()

    def _hide(self):
        self.question = None
        self.above.pack_forget()
        self._place()

    def run(self):
        self.root.mainloop()

    def end(self):
        self.todo.put(self._end)

    def _end(self):
        self.works = False
        self.root.destroy()
