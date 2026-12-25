"""A private local socket to the running app.

Claude Code, Codex and the command line all come through here, so the same switch,
gate and stop key apply to everyone, and only one program needs permissions.
"""

import json
import os
import socket
import socketserver
import threading

from ..config import HOME

SOCK = HOME / "link.sock"
NOT_RUNNING = "Echodive is not running. Start it with: echodive app"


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


def serve(diver, path=SOCK):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            try:
                reply = answer(diver, json.loads(self.rfile.readline(100_000)))
            except (ValueError, AttributeError):
                reply = "Bad request."
            try:
                self.wfile.write(json.dumps(reply).encode() + b"\n")
            except BrokenPipeError:
                pass

    class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    if os.path.exists(path):
        try:
            ask("status", path=path, timeout=2)
        except ConnectionError:
            os.unlink(path)  # left behind by a crash
        else:
            raise RuntimeError("Echodive is already running. Look at the top right of your screen.")
    old = os.umask(0o177)  # only you can open the socket
    try:
        server = Server(str(path), Handler)
    finally:
        os.umask(old)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ask(do, text="", path=SOCK, timeout=600):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(timeout)
        try:
            s.connect(str(path))
            s.sendall(json.dumps({"do": do, "text": text}).encode() + b"\n")
            with s.makefile() as f:
                return json.loads(f.readline())
        except (OSError, ValueError) as e:
            raise ConnectionError(NOT_RUNNING) from e
