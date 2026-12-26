import asyncio
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client

from echodive.links import bridge


def test_mcp_client_to_hands(diver):
    folder = None if sys.platform == "win32" else "/tmp"
    with tempfile.TemporaryDirectory(dir=folder) as short:  # macOS allows 104 letters for a socket
        _client_to_hands(diver([["done"]]), Path(short))


def _client_to_hands(d, tmp_path):
    path = tmp_path / bridge.SOCK.name
    server = bridge.serve(d, path)
    assert sys.platform == "win32" or stat.S_IMODE(os.stat(path).st_mode) == 0o600  # your own folder on a PC

    async def talk():
        env = {**os.environ, "ECHODIVE_HOME": str(tmp_path)}
        params = StdioServerParameters(command=sys.executable, args=["-m", "echodive", "mcp"], env=env)
        async with Client(stdio_client(params)) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            view = await c.call_tool("look", {})
            did = await c.call_tool("act", {"move": "click 1"})
            return names, view.content[0].text, did.content[0].text

    names, view, did = asyncio.run(talk())
    server.shutdown()
    assert names == {"look", "act", "dive", "stop", "status"}
    assert "New Message" in view and did == "done" and d.hands.did == [("click", "New Message")]


def test_on_windows_only_who_knows_the_secret_is_heard(diver, tmp_path):
    """Any program of the PC can reach a port. Only yours can read your folder."""
    d, path = diver([["done"]]), tmp_path / "link.json"
    server = bridge.serve(d, path, by_file=False)
    try:
        assert bridge.ask("status", path=path, by_file=False).startswith("ready")
        known = json.loads(path.read_text(encoding="utf-8"))
        assert server.server_address[0] == "127.0.0.1" and len(known["secret"]) > 40
        for wrong in ("", "secret", known["secret"][:-1]):
            path.write_text(json.dumps(known | {"secret": wrong}), encoding="utf-8")
            assert bridge.ask("act", "click 1", path=path, by_file=False) == "Bad request."
    finally:
        server.shutdown()
    assert d.hands.did == []
