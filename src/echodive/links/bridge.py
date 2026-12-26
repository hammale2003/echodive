"""A private local socket to the running app.

Claude Code, Codex and the command line all come through here, so the same switch,
gate and stop key apply to everyone, and only one program needs permissions.

On a Mac it is a file that only you can open. Python has no such socket on a PC, so there it listens on a port that
only this PC can reach, and takes nothing without the secret in a file of your own folder.
"""

import hmac
import json
import os
import secrets
import socket
import socketserver
import threading

from ..config import HOME

BY_FILE = hasattr(socket, "AF_UNIX")
SOCK = HOME / ("link.sock" if BY_FILE else "link.json")
NOT_RUNNING = "Echodive is not running. Start it with: echodive app"
WHERE = "the top right of your screen" if BY_FILE else "the bottom of your screen"


def answer(diver, request):
    do, text = request.get("do"), str(request.get("text", ""))
    if do == "status":
        return f"{diver.status} | brain: {diver.cfg['brain']} | mode: {diver.cfg['mode']}"
    if do == "stop":
        diver.stop()
        return "Stopped."
    if do == "look":
        return diver.look()
    if do in ("act", "dive", "tell"):
        return getattr(diver, do)(text)
    return "Unknown request."


def serve(diver, path=SOCK, by_file=BY_FILE):
    secret = "" if by_file else secrets.token_urlsafe(32)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                request = json.loads(self.rfile.readline(100_000))
                ours = hmac.compare_digest(str(request.get("secret", "")).encode(), secret.encode())
                reply = answer(diver, request) if ours else "Bad request."
            except (ValueError, AttributeError):
                reply = "Bad request."
            try:
                self.wfile.write(json.dumps(reply).encode() + b"\n")
            except ConnectionError:
                pass

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer if by_file else socketserver.TCPServer):
        daemon_threads = True

    if os.path.exists(path):
        try:
            ask("status", path=path, timeout=2, by_file=by_file)
        except ConnectionError:
            os.unlink(path)  # left behind by a crash
        else:
            raise RuntimeError(f"Echodive is already running. Look at {WHERE}.")
    old = os.umask(0o177)  # only you can open the socket, or read the secret
    try:
        server = Server(str(path) if by_file else ("127.0.0.1", 0), Handler)
        if not by_file:
            path.write_text(json.dumps({"port": server.server_address[1], "secret": secret}), encoding="utf-8")
    finally:
        os.umask(old)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ask(do, text="", path=SOCK, timeout=600, by_file=BY_FILE):
    request = {"do": do, "text": text}
    with socket.socket(socket.AF_UNIX if by_file else socket.AF_INET) as s:
        s.settimeout(timeout)
        try:
            place = str(path)
            if not by_file:
                known = json.loads(path.read_text(encoding="utf-8"))
                place, request["secret"] = ("127.0.0.1", int(known["port"])), known["secret"]
            s.connect(place)
            s.sendall(json.dumps(request).encode() + b"\n")
            with s.makefile(encoding="utf-8") as f:
                return json.loads(f.readline())
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ConnectionError(NOT_RUNNING) from e
