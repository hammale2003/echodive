"""Your phone as a remote: send a goal, follow it, answer questions, stop.

It is a web page served by the Mac on your own network, so there is no app to install
and no account. It is off until you choose it in the menu.

A QR code carries a fresh secret in the part of the address that browsers never send.
Every request is signed with it and works once, so somebody listening on the Wi-Fi
cannot send commands. The traffic is signed, not encrypted: use a network you trust.
"""

import hashlib
import hmac
import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

from ..core.lesson import match, parts

WINDOW = 30  # seconds a signature stays valid
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
    "font-src 'self'; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


def my_address():
    """This Mac's address on the local network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError as e:
            raise RuntimeError("This Mac is not on a network.") from e


class Phone:
    def __init__(self, diver, start_goal, host=None):
        self.diver, self.start_goal, self.host = diver, start_goal, host
        self.server, self.secret, self.used = None, "", {}
        self.lock = threading.Lock()

    @property
    def on(self):
        return self.server is not None

    def start(self):
        """Returns the address for the QR code. Each start makes a new secret."""
        self.stop()
        self.secret, self.used = secrets.token_urlsafe(24), {}
        host = self.host or my_address()
        self.server = ThreadingHTTPServer((host, 0), self._handler())
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return f"http://{host}:{self.server.server_port}/#{self.secret}"

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        self.server, self.secret = None, ""

    # requests
    def genuine(self, stamp, nonce, sign, body):
        if not self.secret or not stamp.isdigit() or not 8 <= len(nonce) <= 64:
            return False
        now = time.time()
        if abs(now - int(stamp) / 1000) > WINDOW:
            return False
        text = f"{stamp}\n{nonce}\n".encode() + body
        good = hmac.new(self.secret.encode(), text, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(good.encode(), sign.encode()):
            return False
        with self.lock:
            self.used = {n: t for n, t in self.used.items() if now - t < 2 * WINDOW + 5}
            if nonce in self.used:
                return False
            self.used[nonce] = now
        return True

    def handle(self, request):
        do, d = request.get("do"), self.diver
        if do == "tell":
            text = str(request.get("text", "")).strip()[:1000]
            if text:
                self.start_goal(text)
        elif do == "stop":
            d.stop()
        elif do == "off":
            d.switch(False)
        elif do == "answer":
            q, said = d.question, request.get("answer")
            if q and request.get("id") == q.id:
                q.put(said is True if q.kind == "confirm" else str(said)[:1000])
        return self.state()

    def state(self):
        d, q = self.diver, self.diver.question
        return {
            "on": d.on,
            "busy": d.busy.locked(),
            "status": d.status,
            "mode": d.cfg["mode"],
            "result": d.last_result,
            "proof": d.last_proof,
            "dives": d.dives,
            "done": d.done,
            "ahead": d.plan[len(d.done) :],
            "memory": self.memory(),
            "question": {"id": q.id, "kind": q.kind, "text": q.text, **q.details} if q else None,
        }

    def memory(self):
        """What the owner can ask again: lessons first, then dives that worked."""
        log = self.diver.log
        lessons = log.lessons()[-20:][::-1]
        taught = [parts(x["goal"], x.get("example", "")) for x in lessons]
        return taught + [
            [[goal, False]] for goal in log.goals() if not any(match(x["goal"], goal) is not None for x in lessons)
        ]

    def _handler(phone):  # noqa: N805
        page = files(__package__).joinpath("phone.html").read_bytes()
        font = files(__package__).joinpath("fonts", "saira.woff2").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            timeout = 10

            def log_message(self, *args):
                pass

            def reply(self, code, data, kind="application/json"):
                self.send_response(code)
                for name, value in HEADERS.items():
                    self.send_header(name, value)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if self.path == "/":
                    self.reply(200, page, "text/html; charset=utf-8")
                elif self.path == "/saira.woff2":
                    self.reply(200, font, "font/woff2")
                elif self.path == "/time":  # so a phone with a wrong clock still works
                    self.reply(200, str(int(time.time() * 1000)).encode())
                else:
                    self.reply(404, b"{}")

            def do_POST(self):
                size = self.headers.get("Content-Length", "")
                if self.path != "/do" or not size.isdigit() or int(size) > 10_000:
                    return self.reply(404, b"{}")
                body = self.rfile.read(int(size))
                signed = [self.headers.get(h, "") for h in ("X-Time", "X-Nonce", "X-Sign")]
                if not phone.genuine(*signed, body):
                    return self.reply(403, b"{}")
                try:
                    answer = phone.handle(json.loads(body))
                except (ValueError, AttributeError):
                    return self.reply(400, b"{}")
                self.reply(200, json.dumps(answer).encode())

        return Handler


def qr(address):
    """The address as a QR code for the terminal, always black on white."""
    import segno

    rows = [list(row) for row in segno.make(address, error="l").matrix_iter(border=3)]
    if len(rows) % 2:
        rows.append([0] * len(rows[0]))
    shade = ("255", "16")
    out = []
    for top, bottom in zip(rows[::2], rows[1::2], strict=True):
        cells = (f"\033[38;5;{shade[bool(a)]};48;5;{shade[bool(b)]}m▀" for a, b in zip(top, bottom, strict=True))
        out.append("".join(cells) + "\033[0m")
    return "\n".join(out)
