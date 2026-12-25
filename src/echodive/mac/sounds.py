"""Is another app playing sound, or in a call? Then the words in the room may not be yours, or not for the Mac.

macOS says it for each program. Nothing is recorded here. The Mac can also be muted while you talk.
"""

import ctypes
import os
import re

CORE_AUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
SYSTEM = 1  # the sound system itself
# Parts of macOS that you talk to other people with, and the app that you see
SYSTEM_PARTS = ("/System/", "/usr/")
CALLS = {"avconferenced": "FaceTime", "FaceTime": "FaceTime", "com.apple.WebKit": "Safari"}


class Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _ask(audio, thing, what, room=1, scope=b"glob"):
    where = Address(int.from_bytes(what, "big"), int.from_bytes(scope, "big"), 0)
    answer, size = (ctypes.c_uint32 * room)(), ctypes.c_uint32(4 * room)
    failed = audio.AudioObjectGetPropertyData(thing, ctypes.byref(where), 0, None, ctypes.byref(size), answer)
    return [] if failed else list(answer)[: size.value // 4]


def _mute(audio, device, on):
    where = Address(int.from_bytes(b"mute", "big"), int.from_bytes(b"outp", "big"), 0)
    value = ctypes.c_uint32(on)
    return audio.AudioObjectSetPropertyData(device, ctypes.byref(where), 0, None, 4, ctypes.byref(value)) == 0


def hush():
    """Mute this Mac while you talk over a video. Returns what gives the sound back, or None when there
    was nothing to mute. Never in a call: you would miss what the others say."""
    playing = [listens for _, _, plays, listens in programs() if plays]
    if not playing or any(playing):
        return None
    audio = ctypes.CDLL(CORE_AUDIO)
    speaker = _ask(audio, SYSTEM, b"dOut")
    if not speaker or _ask(audio, speaker[0], b"mute", scope=b"outp") != [0]:
        return None  # you muted it yourself, or it has no such switch
    return (lambda: _mute(audio, speaker[0], 0)) if _mute(audio, speaker[0], 1) else None


def _path(pid):
    name = ctypes.create_string_buffer(4096)
    ctypes.CDLL("/usr/lib/libproc.dylib").proc_pidpath(pid, name, len(name))
    return name.value.decode(errors="replace")


def programs():
    """(process id, path, plays, listens) for each program that uses sound now, without Echodive itself."""
    audio = ctypes.CDLL(CORE_AUDIO)
    for thing in _ask(audio, SYSTEM, b"prs#", 512):
        plays, listens = _ask(audio, thing, b"piro") == [1], _ask(audio, thing, b"piri") == [1]
        pid = _ask(audio, thing, b"ppid") if plays or listens else []
        if pid and pid[0] != os.getpid():
            yield pid[0], _path(pid[0]), plays, listens


def _system_app(path):
    """The app that you see, when a part of macOS does its sound: FaceTime, or a page in Safari."""
    return next((app for part, app in CALLS.items() if os.path.basename(path).startswith(part)), "")


def _only_siri(path):
    """The parts of macOS that always wait for their own name."""
    return path.startswith(SYSTEM_PARTS) and not _system_app(path)


def in_a_call():
    """Does another app listen to you? Then the others would hear Echodive talk."""
    return any(listens and not _only_siri(path) for _, path, _, listens in programs())


def _name(path):
    app = re.search(r"/([^/]+)\.app/", path)  # "Google Chrome", not "Google Chrome Helper"
    return _system_app(path) or (app[1] if app else os.path.basename(path)) or "another app"


def who_talks():
    """The name of an app that plays sound, or an empty string."""
    return next((_name(path) for _, path, plays, _ in programs() if plays), "")


def who_calls(mine=()):
    """The name of the app in which you talk to other people, or an empty string: it plays what they say and listens to
    you. An app that only listens, for example to write down what you say, is no call. `mine`: process ids."""
    for pid, path, plays, listens in programs():
        if pid not in mine and listens and (plays or _system_app(path) == "FaceTime"):
            return _name(path)
    return ""
