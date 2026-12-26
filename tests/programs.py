"""What a Mac and a PC do in different ways, for the tests."""

import re
import sys
from pathlib import Path

import pytest


def program(path, code):
    """A small program in Python that can be started by its name. A PC does not read the first line of a file, so there
    it gets the same .exe that pip makes."""
    if sys.platform != "win32":
        path.write_text(code)
        path.chmod(0o755)
        return path
    folder = path.parent / "code"
    folder.mkdir(exist_ok=True)
    (folder / path.name).write_text(re.sub(r"\A#!.*", "#!python", code), encoding="utf-8")
    scripts = pytest.importorskip("pip._vendor.distlib.scripts")
    return Path(scripts.ScriptMaker(str(folder), str(path.parent)).make(path.name)[0])


def empty_file(path, size):
    """It takes no real space, also when it is 5 GB. A PC has to be asked for that, or it writes all of it."""
    with open(path, "wb") as f:
        if sys.platform != "win32":
            f.truncate(size)
            return
        import ctypes
        import msvcrt

        handle, done = ctypes.c_void_p(msvcrt.get_osfhandle(f.fileno())), ctypes.c_ulong()
        ctypes.windll.kernel32.DeviceIoControl(handle, 0x900C4, None, 0, None, 0, ctypes.byref(done), None)
        f.seek(size - 1)
        f.write(b"\0")
