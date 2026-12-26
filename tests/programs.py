"""What a Mac and a PC do in different ways, for the tests."""

import sys

import pytest


def program(path, code):
    """A small program in Python that can be started by its name. A PC does not read the first line of a file, so there
    it gets the same .exe that pip makes."""
    path.write_text(code, encoding="utf-8")
    path.chmod(0o755)
    if sys.platform != "win32":
        return path
    maker = pytest.importorskip("pip._vendor.distlib.scripts").ScriptMaker(str(path.parent), str(path.parent))
    maker.force = True
    maker.make(path.name)
    return path.with_name(path.name + ".exe")


def takes_no_space(file):
    """An empty file of 5 GB is only that big on a Mac by its name. A PC has to be asked for it."""
    if sys.platform == "win32":
        import ctypes
        import msvcrt

        handle, done = ctypes.c_void_p(msvcrt.get_osfhandle(file.fileno())), ctypes.c_ulong()
        ctypes.windll.kernel32.DeviceIoControl(handle, 0x900C4, None, 0, None, 0, ctypes.byref(done), None)
