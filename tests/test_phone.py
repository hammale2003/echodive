import hashlib
import hmac
import json
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from importlib.resources import files

import pytest

from echodive.links.phone import Phone, qr
from echodive.sim import PretendMac


class PatientMac(PretendMac):
    """Leaves every question open, so only the phone can answer."""

    def ask(self, question, stopping):
        while not question.done and not stopping.is_set():
            time.sleep(0.01)


@pytest.fixture
def remote(diver):
    d = diver([["click 1\n"], ["click 4\n"], ['done "sent" seen "Message sent"']], PatientMac())
    phone = Phone(d, lambda goal: threading.Thread(target=d.tell, args=(goal,)).start(), host="127.0.0.1")
    base, secret = phone.start().split("#")
    count = iter(range(1000))

    def send(message, key=secret, stamp=None, nonce=None):
        body = json.dumps(message).encode()
        stamp, nonce = str(stamp or int(time.time() * 1000)), nonce or f"nonce-{next(count):04}"
        sign = hmac.new(key.encode(), f"{stamp}\n{nonce}\n".encode() + body, hashlib.sha256).hexdigest()
        request = urllib.request.Request(base + "do", body, {"X-Time": stamp, "X-Nonce": nonce, "X-Sign": sign})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5) as r:
            return json.load(r)

    send.diver, send.base = d, base
    yield send
    d.stop()
    phone.stop()


def until(check):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if found := check():
            return found
        time.sleep(0.02)
    raise AssertionError("it never happened")


def test_a_dive_approved_from_the_phone(remote):
    remote({"do": "tell", "text": "write to Sam"})
    q = until(lambda: remote({"do": "state"})["question"])
    assert "Send" in q["text"]
    remote({"do": "answer", "id": "old", "answer": True})
    assert remote.diver.hands.did == [("click", "New Message")]
    remote({"do": "answer", "id": q["id"], "answer": True})
    assert until(lambda: remote({"do": "state"})["result"]) == "sent"


@pytest.mark.parametrize("answer", [False, None, "true", 1])
def test_only_a_real_yes_is_yes(remote, answer):
    remote({"do": "tell", "text": "write to Sam"})
    q = until(lambda: remote({"do": "state"})["question"])
    remote({"do": "answer", "id": q["id"], "answer": answer})
    assert "you said no" in until(lambda: remote({"do": "state"})["result"])


def test_stop_closes_an_open_question(remote):
    remote({"do": "tell", "text": "write to Sam"})
    until(lambda: remote({"do": "state"})["question"])
    remote({"do": "stop"})
    assert until(lambda: remote({"do": "state"})["result"]) == "Stopped."


def test_forged_old_and_repeated_requests_are_refused(remote):
    now = int(time.time() * 1000)
    remote({"do": "state"}, stamp=now, nonce="only-once")
    for bad in ({"key": "wrong"}, {"stamp": now - 60_000}, {"stamp": now, "nonce": "only-once"}, {"nonce": "short"}):
        with pytest.raises(urllib.error.HTTPError, match="403"):
            remote({"do": "state"}, **bad)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_page_signs_like_python():
    page = files("echodive.links").joinpath("phone.html").read_text()
    code = page[page.index("// Browsers only offer") : page.index("let skew")]
    texts = ["", "é🙂", "a" * 55, "a" * 56, "a" * 64, "x" * 1000]
    script = "const bytes = s => new TextEncoder().encode(s);" + code
    script += f"console.log(JSON.stringify({json.dumps(texts)}.map(t => hmac('key', t))))"
    out = json.loads(subprocess.check_output(["node", "-e", script]))
    assert out == [hmac.new(b"key", t.encode(), hashlib.sha256).hexdigest() for t in texts]


def test_qr():
    assert qr("http://192.168.1.20:50000/#" + "x" * 32).count("▀") > 400


def test_the_phone_sees_the_steps_and_the_question_in_parts(remote):
    d = remote.diver
    d.log.teach(
        "write that {body}",
        ["open Mail", 'click "New Message"', 'type "Body" = "{body}"', 'click "Send"'],
        "write that I am well",
    )
    d.log.learn("write that all is well", ["open Mail"])
    d.log.learn("play music", ["press space"])
    assert remote({"do": "state"})["memory"] == [
        [["write that ", False], ["I am well", True]],
        [["play music", False]],
    ]
    remote({"do": "tell", "text": "write that I am late"})
    state = until(lambda: (s := remote({"do": "state"}))["question"] and s)
    assert state["done"] == ["Open Mail", "New Message", "Write Body"] and state["ahead"] == ["Send"]
    q = state["question"]
    assert q["what"] == "Click “Send”" and q["app"] == "Mail" and q["written"] == ["I am late"]


def test_the_font_is_served(remote):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(remote.base + "saira.woff2") as r:
        assert r.read(4) == b"wOF2" and "font-src 'self'" in r.headers["Content-Security-Policy"]
