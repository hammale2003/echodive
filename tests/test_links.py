import asyncio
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
