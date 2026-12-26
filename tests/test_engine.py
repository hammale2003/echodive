"""Echodive finds and starts a model by itself. A small script plays the llama-server program."""

import json
import os
import subprocess
import sys
import textwrap
import threading
import time

import pytest
from programs import empty_file, program

from echodive.brains import BrainError, engine, openai
from echodive.brains.base import NoRoom

SERVER = """\
#!{python}
import json, os, sys
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer  # an HTTPServer first asks the network for its own name, and that can take a minute
port, name = (int(sys.argv[sys.argv.index("--port") + 1]), sys.argv[sys.argv.index("--alias") + 1])
if "broken" in name:
    sys.exit("cannot read this file")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        good = self.headers.get("Authorization") == "Bearer " + os.environ["LLAMA_API_KEY"]
        self.send_response(200 if good else 401)
        self.end_headers()
        about = {{"default_generation_settings": {{}}, "modalities": {{"vision": "--mmproj" in sys.argv}}}}
        self.wfile.write(json.dumps({{"data": [{{"id": name}}], **about, "started": sys.argv[1:]}}).encode())
TCPServer.allow_reuse_address = True
TCPServer(("127.0.0.1", port), H).serve_forever()
"""


def model(folder, name, size=engine.SMALLEST):
    path = folder / f"{name}.gguf"
    path.parent.mkdir(parents=True, exist_ok=True)
    empty_file(path, size)
    return path


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A Mac with one Qwen, a program to run it, and no server open."""
    server = program(tmp_path / "llama-server", textwrap.dedent(SERVER).format(python=sys.executable))
    folder = tmp_path / "models"
    model(folder, "Qwen-small")
    real = engine.files
    monkeypatch.setattr(engine, "files", lambda: real([folder], room=10**10))
    monkeypatch.setattr(engine, "program", lambda: str(server))
    monkeypatch.setattr(engine, "can_give", lambda: 100)
    monkeypatch.setattr(engine, "is_short", lambda: False)
    e = engine.Engine(tmp_path / "home")
    eyes = engine.Engine(tmp_path / "home", looks=True)
    monkeypatch.setattr(openai, "ENGINE", e)
    monkeypatch.setattr(openai, "EYES", eyes)
    monkeypatch.setattr(openai, "scan", lambda key="", ports=None: [])
    e.folder, e.beside = folder, eyes
    yield e
    e.stop()
    eyes.stop()


def test_which_files_count_as_models(tmp_path):
    model(tmp_path, "gemma-big", 5 * 10**9)
    model(tmp_path, "Qwen-4B", 10**9)
    model(tmp_path, "Qwen-9B", 3 * 10**9)
    model(tmp_path, "Qwen-too-big", 7 * 10**9)
    model(tmp_path, "bge-embed-Qwen", 10**9)
    model(tmp_path, "mmproj-Qwen", 10**9)
    model(tmp_path, "tiny", 1000)
    model(tmp_path, "Whole-00001-of-00002")
    model(tmp_path, "Whole-00002-of-00002")
    model(tmp_path, "Unfinished-00001-of-00003")
    names = [m.name for m in engine.files([tmp_path], room=10**10)]
    assert names == ["Qwen-9B", "Qwen-4B", "Whole", "gemma-big"]


def test_a_model_that_sees_has_a_second_file(tmp_path):
    for name in ("Qwen3VL-4B-Q4", "Other-4B", "Alone-4B"):
        model(tmp_path / name, name, 10**9)
    model(tmp_path / "Qwen3VL-4B-Q4", "mmproj-Qwen3VL-4B-F16", 9 * 10**8)
    small = model(tmp_path / "Qwen3VL-4B-Q4", "mmproj-Qwen3VL-4B-Q8", 4 * 10**8)
    seen = {m.name: m.eyes for m in engine.files([tmp_path], room=10**10)}
    assert seen == {"Qwen3VL-4B-Q4": small, "Other-4B": None, "Alone-4B": None}
    # all of them in one folder: the name says whose it is
    for path in list(tmp_path.glob("*/*.gguf")):
        path.rename(tmp_path / path.name)
    seen = {m.name: m.eyes and m.eyes.name for m in engine.files([tmp_path], room=10**10)}
    assert seen == {"Qwen3VL-4B-Q4": small.name, "Other-4B": None, "Alone-4B": None}
    assert "sees pictures" in str(next(m for m in engine.files([tmp_path], room=10**10) if m.eyes))


def test_the_better_one_with_words_goes_first(tmp_path):
    model(tmp_path / "a", "Qwen3VL-4B", 25 * 10**8 + 500)
    model(tmp_path / "a", "mmproj-Qwen3VL-4B", 4 * 10**8)
    model(tmp_path / "b", "Qwen3-4B", 25 * 10**8)
    assert [m.name for m in engine.files([tmp_path], room=10**10)] == ["Qwen3-4B", "Qwen3VL-4B"]


def started(e):
    """What the program was started with."""
    with openai._call(e.url + "/models", key=e.key) as r:
        return json.load(r)["started"]


def test_eyes_run_beside_a_model_that_only_reads(mac):
    seeing = model(mac.folder / "eyes", "Seeing-Qwen")
    files = model(mac.folder / "eyes", "mmproj-Seeing-Qwen")
    brain = openai.OpenAIBrain("local", {})
    brain.resolve()
    assert brain.model == "Qwen-small" and not brain.vision and not mac.beside.running()
    eyes = brain.eyes()
    assert eyes.model == "Seeing-Qwen" and eyes.vision and mac.beside.running() and mac.running()
    assert brain.eyes() is eyes and eyes.url != brain.url
    with_what = started(mac.beside)
    assert str(seeing) in with_what and with_what[with_what.index("--mmproj") + 1] == str(files)
    assert (mac.home / "eyes.json").exists() and (mac.home / "engine.json").exists()
    mac.beside.stop()
    assert not (mac.home / "eyes.json").exists() and mac.running()


def test_eyes_only_start_when_enough_memory_is_free(mac, monkeypatch):
    model(mac.folder / "eyes", "Seeing-Qwen")
    model(mac.folder / "eyes", "mmproj-Seeing-Qwen")
    needs = 100 * (2 * engine.SMALLEST + engine.BESIDE) / engine.memory()
    brain = openai.OpenAIBrain("local", {})
    monkeypatch.setattr(engine, "can_give", lambda: needs + engine.KEPT - 0.1)
    with pytest.raises(NoRoom, match="Seeing-Qwen needs 2 GB of memory, and too little is free now"):
        brain.eyes()
    assert mac.running() and not mac.beside.running()  # it still understands your words
    monkeypatch.setattr(engine, "can_give", lambda: needs + engine.KEPT + 0.1)
    assert brain.eyes().model == "Seeing-Qwen" and mac.beside.running()


def test_eyes_make_room_for_your_other_programs(mac, monkeypatch, capfd):
    model(mac.folder / "eyes", "Seeing-Qwen")
    model(mac.folder / "eyes", "mmproj-Seeing-Qwen")
    brain = openai.OpenAIBrain("local", {})
    brain.eyes()
    monkeypatch.setattr(engine, "is_short", lambda: True)
    looks = threading.Thread(target=mac.beside._make_room, args=(mac.beside.process, 0.01), daemon=True)
    looks.start()
    looks.join(5)
    assert mac.running() and not mac.beside.running() and "memory gets short" in capfd.readouterr().out
    monkeypatch.setattr(engine, "is_short", lambda: False)
    with pytest.raises(NoRoom):  # not at once: what it gave back is what the others need
        openai.OpenAIBrain("local", {}).eyes()
    mac.beside.back = time.monotonic()
    assert openai.OpenAIBrain("local", {}).eyes().vision and mac.beside.running()


def test_a_short_moment_is_nothing(mac, monkeypatch):
    model(mac.folder / "eyes", "Seeing-Qwen")
    model(mac.folder / "eyes", "mmproj-Seeing-Qwen")
    openai.OpenAIBrain("local", {}).eyes()
    process, seen = mac.beside.process, iter([True, True, True, False, True, True, True])

    def is_short():
        if (now := next(seen, None)) is None:
            mac.beside.process = None  # the end of this test
        return bool(now)

    monkeypatch.setattr(engine, "is_short", is_short)
    mac.beside._make_room(process, every=0)
    running, mac.beside.process = process.poll() is None, process
    assert running


@pytest.mark.parametrize("percent, state, short", [(30, 2, False), (11, 1, False), (9, 1, True), (30, 4, True)])
def test_when_memory_is_short(monkeypatch, percent, state, short):
    monkeypatch.setattr(engine, "_from_windows", lambda: (0, 0))
    numbers = {"kern.memorystatus_level": percent, "kern.memorystatus_vm_pressure_level": state}
    monkeypatch.setattr(engine, "_from_macos", numbers.get)
    assert engine.is_short() == short


def test_the_numbers_of_macos():
    assert engine._from_macos("kern.no.such.number") is None
    if sys.platform == "darwin":
        assert 0 < engine.can_give() == engine._from_macos("kern.memorystatus_level") <= 100
        assert engine._from_macos("kern.memorystatus_vm_pressure_level") in (1, 2, 4)


def test_the_only_model_looks_itself(mac):
    model(mac.folder, "mmproj-Qwen-small")
    brain = openai.OpenAIBrain("local", {})
    assert brain.eyes() is brain and brain.vision and not mac.beside.running()


def test_a_mac_without_eyes_says_so_once(mac, monkeypatch):
    brain = openai.OpenAIBrain("local", {})
    with pytest.raises(BrainError, match="No model on this Mac looks at pictures"):
        brain.eyes()
    with pytest.raises(BrainError, match="No model on this Mac looks at pictures"):
        mac.beside.start("Qwen-small")  # this one cannot
    model(mac.folder / "eyes", "Big-Qwen", 3 * 10**9)
    model(mac.folder / "eyes", "mmproj-Big-Qwen")
    monkeypatch.setattr(engine, "memory", lambda: 10**10)  # two of this size would not fit
    with pytest.raises(BrainError, match="No model on this Mac looks at pictures"):
        brain.eyes()
    monkeypatch.setattr(engine, "memory", lambda: 10**11)
    assert openai.OpenAIBrain("local", {}).eyes().model == "Big-Qwen"
    with pytest.raises(BrainError, match="No model on this Mac looks at pictures"):
        openai.OpenAIBrain("local", {"file": "Qwen-small", "eyes": ""}).eyes()  # switched off in the settings


def test_a_model_starts_by_itself_and_stops(mac):
    brain = openai.OpenAIBrain("local", {})
    brain.resolve()
    assert brain.model == "Qwen-small" and brain.grammar and mac.running()
    assert sys.platform == "win32" or oct(mac.note.stat().st_mode)[-3:] == "600"  # there, your folder is yours alone
    process = mac.process
    again = openai.OpenAIBrain("local", {})
    again.resolve()
    assert again.url == brain.url and mac.process is process  # still the same one
    mac.stop()
    assert process.poll() is not None and not mac.note.exists()


def test_choosing_another_file_replaces_the_model(mac):
    model(mac.folder, "gemma-e2b")
    mac.start()
    first = mac.process
    assert mac.start("gemma")[2] == "gemma-e2b" and first.poll() is not None


def test_two_programs_share_one_model(mac):
    url, key, _ = mac.start()
    other = engine.Engine(mac.home)
    assert other.start()[:2] == (url, key) and other.process is None
    other.stop()
    assert mac.running()


def test_a_model_left_by_a_crash_is_stopped(mac):
    mac.start()
    gone = subprocess.Popen([sys.executable, "-c", ""])
    gone.wait()
    mac.note.write_text(json.dumps(json.loads(mac.note.read_text()) | {"owner": gone.pid}))
    new = engine.Engine(mac.home)
    try:
        new.start()
        assert mac.process.wait(5) is not None and new.running()
    finally:
        new.stop()


def test_what_is_missing_is_said_plainly(mac, monkeypatch):
    with pytest.raises(BrainError, match="no model 'llama'. You have: Qwen-small"):
        mac.start("llama")
    model(mac.folder, "broken")
    with pytest.raises(BrainError, match="did not start. The reason is in"):
        mac.start("broken")
    assert "cannot read" in (mac.home / "engine.log").read_text()
    monkeypatch.setattr(engine, "program", lambda: None)
    with pytest.raises(BrainError, match="brew install llama.cpp"):
        mac.start()
    os.unlink(mac.folder / "Qwen-small.gguf")
    os.unlink(mac.folder / "broken.gguf")
    with pytest.raises(BrainError, match="No model file was found.*Or load a model"):
        openai.OpenAIBrain("local", {}).resolve()


def test_the_list_says_which_file_looks_at_your_windows(mac, monkeypatch, capsys):
    from echodive import cli
    from echodive.config import defaults

    model(mac.folder, "eyes/Qwen-VL")
    model(mac.folder, "eyes/mmproj-Qwen-VL")
    cfg = defaults()
    monkeypatch.setattr(cli, "load", lambda: cfg)

    def lines():
        cli.models(None)
        return [line.strip() for line in capsys.readouterr().out.splitlines() if "GB" in line]

    assert [line for line in lines() if "looks at your windows" in line] == [
        "Qwen-VL  (0.3 GB, sees pictures)  looks at your windows"
    ]
    assert lines()[0].startswith("-> Qwen-small")
    cfg["brains"]["local"]["eyes"] = ""  # you want none
    assert not any("looks at" in line for line in lines())
