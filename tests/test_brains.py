import json
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from programs import program

from echodive import bench, brains, config
from echodive.brains import BrainError, command, openai
from echodive.brains.command import explain
from echodive.core.language import grammar
from echodive.core.picture import Picture
from echodive.sim import ScriptedBrain


class FakeServer(BaseHTTPRequestHandler):
    strict = locked = llama = blind = False
    refuse, places = 0, None  # places: how many questions a llama.cpp server keeps ready
    rows = [{"id": "bge-embed"}, {"id": "gemma"}, {"id": "Qwen-test"}]
    bodies = []

    def log_message(self, *a):
        pass

    def _send(self, code, data=b""):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.locked and self.headers.get("Authorization") != "Bearer right":
            return self._send(401)
        if self.path == "/props":
            props = {"default_generation_settings": {}} | ({"total_slots": self.places} if self.places else {})
            return self._send(200 if self.llama else 404, json.dumps(props).encode())
        self._send(200, json.dumps({"data": self.rows}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.bodies.append(body)
        if self.refuse:
            return self._send(self.refuse)
        if self.strict and "reasoning_effort" in body:
            return self._send(400)
        if self.blind and not isinstance(body["messages"][-1]["content"], str):
            return self._send(400)
        if not body.get("stream"):  # a short question
            guess = [{"token": "yes", "logprob": -0.1}, {"token": "no", "logprob": -2.5}]
            choice = {"message": {"content": " yes "}} | (
                {"logprobs": {"content": [{"token": "yes", "top_logprobs": guess}]}} if "logprobs" in body else {}
            )
            return self._send(200, json.dumps({"choices": [choice]}).encode())
        events = [{"choices": [{"delta": {"content": t}}]} for t in ("cli", "ck 1\n")]
        self._send(200, b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events) + b"data: [DONE]\n\n")


@pytest.fixture
def server():
    kind = type("Server", (FakeServer,), {"bodies": []})
    s = ThreadingHTTPServer(("127.0.0.1", 0), kind)
    threading.Thread(target=s.serve_forever, args=(0.01,), daemon=True).start()
    kind.port = s.server_port
    kind.url = f"http://127.0.0.1:{s.server_port}/v1"
    yield kind
    s.shutdown()


def think(cfg):
    return "".join(openai.OpenAIBrain("local", cfg).think("s", "p", "root ::= move"))


def test_it_finds_qwen(server):
    assert think({"url": server.url}) == "click 1\n"
    assert server.bodies[0]["model"] == "Qwen-test" and "grammar" not in server.bodies[0]


def test_loaded_models_come_first(server):
    server.rows = [{"id": "Qwen-on-disk", "loaded": False}, {"id": "gemma", "loaded": True}]
    think({"url": server.url})
    assert server.bodies[0]["model"] == "gemma"


def test_llama_cpp_gets_the_grammar(server):
    server.llama = True
    think({"url": server.url})
    assert server.bodies[0]["grammar"] == "root ::= move"


def test_short_questions_keep_their_own_place_in_llama_cpp(server):
    """The beginning of each kind of question stays ready there, so only your words have to be read."""
    server.llama, server.places, turns = True, 5, [{"role": "user", "content": "Is it an order?"}]
    brain = openai.OpenAIBrain("local", {"url": server.url})
    answer = brain.ask(turns, 'root ::= "yes" | "no"', slot=2, chances=2)
    assert answer.text == "yes" and round(answer.words[0][1]["no"], 2) == 0.08
    body = server.bodies[-1]
    assert body["id_slot"] == 2 and body["cache_prompt"] and body["grammar"] and body["temperature"] == 0
    brain.ask(turns, slot=4)
    assert "id_slot" not in server.bodies[-1]  # the last place is for long questions
    "".join(brain.think("s", "p"))
    assert server.bodies[-1]["id_slot"] == 4
    brain.ask(turns, slot=1, most=0)  # it only reads the question ahead
    assert server.bodies[-1]["max_tokens"] == server.bodies[-1]["n_predict"] == 0


def test_other_servers_answer_short_questions_too(server):
    brain, turns = openai.OpenAIBrain("local", {"url": server.url}), [{"role": "user", "content": "Is it?"}]
    assert brain.ask(turns, 'root ::= "yes"', slot=2, chances=2).text == "yes" and not brain.grammar
    assert not {"grammar", "id_slot", "cache_prompt"} & set(server.bodies[-1])
    asked = len(server.bodies)
    assert brain.ask(turns, most=0).text == "" and len(server.bodies) == asked  # it cannot read ahead
    server.refuse = 429
    with pytest.raises(BrainError, match="its limit"):
        brain.ask(turns)


def test_a_strict_server_gets_a_plain_request(server):
    server.strict = True
    assert think({"url": server.url}) == "click 1\n"
    assert len(server.bodies) == 2


def test_keys(server, monkeypatch):
    server.locked = True
    assert openai.scan("", {server.port: "x"})[0].locked
    assert openai.scan("wrong", {server.port: "x"})[0].locked
    assert openai.scan("right", {server.port: "x"})[0].models
    with pytest.raises(brains.BrainError, match="echodive key local"):
        think({"url": server.url})
    monkeypatch.setenv("ECHODIVE_KEY_LOCAL", "right")
    assert think({"url": server.url}) == "click 1\n"


def test_your_own_command():
    code = "import sys; print('done \"' + str('GOAL' in sys.stdin.read()) + '\"')"
    cfg = {"brains": {"mine": {"kind": "command", "command": [sys.executable, "-c", code]}}}
    assert "".join(brains.make(cfg, "mine").think("rules", "GOAL: x")).strip() == 'done "True"'


def test_settings_mistakes_are_explained(tmp_path):
    (tmp_path / "config.toml").write_text('brain = "qwen"')
    with pytest.raises(config.ConfigError, match="no \\[brains.qwen\\]"):
        config.load(tmp_path)


def test_bench_counts():
    right, valid, _ = bench.run(ScriptedBrain([["click 1\n"]]), say=lambda t: None)
    assert valid == len(bench.CASES) and 0 < right < valid


def test_grammar_only_offers_what_is_on_the_map():
    text = grammar(bench.LOGIN)
    assert 'click ::= "click " ("1" | "2" | "3")' in text
    assert 'type ::= "type " ("1") " " string' in text  # 2 is the password field
    assert "click ::=" not in grammar(bench._screen("Empty"))


@pytest.mark.parametrize("code, words", [(402, "no credit"), (404, "echodive use local MODEL"), (429, "its limit")])
def test_a_refusal_is_explained(server, code, words):
    server.refuse = code
    with pytest.raises(brains.BrainError, match=words):
        think({"url": server.url})


def test_extra_settings_reach_the_service(server):
    think({"url": server.url, "extra": {"thinking": {"type": "disabled"}}})
    assert server.bodies[0]["thinking"] == {"type": "disabled"}


def test_errors_of_claude_and_codex_in_plain_words():
    expired = "Failed to authenticate: OAuth session expired and could not be refreshed"
    assert "claude auth login" in explain("claude", "claude", expired)
    # Codex prints the whole request first. Words from your screen must not decide, or be repeated.
    screen = "GOAL: log in\nTEXT: 401 rate limit, private words\n\nuser\n\n"
    limit = explain("codex", "codex", screen + "ERROR: exceeded retry limit, last status: 429 Too Many Requests")
    assert "limit for now" in limit
    other = explain("codex", "codex", screen + "ERROR: one\nERROR: two")
    assert other == "codex failed: ERROR: one ERROR: two"


def test_every_ready_made_brain_is_complete():
    cfg = config.defaults()
    assert [n for n in cfg["brains"] if brains.on_this_mac(cfg, n)] == ["local"]
    for name in cfg["brains"]:
        brains.make(cfg, name)
    assert brains.on_this_mac({"brains": {"x": {"kind": "openai", "url": "http://127.0.0.1:1/v1"}}}, "x")
    assert not brains.on_this_mac({"brains": {"x": {"kind": "command", "command": ["y"]}}}, "x")


def test_what_a_brain_still_needs(monkeypatch):
    cfg = config.defaults()
    monkeypatch.setattr(brains, "key_for", lambda name, brain: "")
    monkeypatch.setattr(brains, "find", lambda tool: None)
    assert brains.missing(cfg, "deepseek") == "needs a key" and brains.missing(cfg, "claude") == "not installed"
    assert brains.missing(cfg, "local") == ""


def test_a_choice_is_written_and_your_comments_stay(tmp_path):
    config.load(tmp_path)
    before = (tmp_path / "config.toml").read_text()
    config.remember("brain", "openrouter", home=tmp_path)
    config.remember("model", 'a/"b"', "openrouter", tmp_path)
    cfg = config.load(tmp_path)
    assert cfg["brain"] == "openrouter" and cfg["brains"]["openrouter"]["model"] == 'a/"b"'
    assert cfg["brains"]["deepseek"]["model"] == "deepseek-flash"
    after = (tmp_path / "config.toml").read_text()
    assert len(after.splitlines()) == len(before.splitlines()) and "# who drives" in after


def test_a_switch_in_the_menu_is_written_too(tmp_path):
    config.load(tmp_path)
    config.remember("see", False, home=tmp_path)
    config.remember("talk", "never", home=tmp_path)
    cfg, text = config.load(tmp_path), (tmp_path / "config.toml").read_text()
    assert cfg["see"] is False and cfg["talk"] == "never"
    assert re.search(r"^see     = false +# look at the window", text, re.M)  # what it means still stands beside it
    config.remember("see", True, home=tmp_path)
    assert config.load(tmp_path)["see"] is True


@pytest.mark.parametrize("old, now", [("speak = true", "everything"), ("speak = false", "answers"), ("", "answers"),
                                      ('speak = true\ntalk = "never"', "never")])  # fmt: skip
def test_a_settings_file_from_before_it_could_answer(tmp_path, old, now):
    (tmp_path / "config.toml").write_text(old + "\n")
    cfg = config.load(tmp_path)
    assert cfg["talk"] == now and "speak" not in cfg
    (tmp_path / "config.toml").write_text('talk = "loudly"\n')
    with pytest.raises(config.ConfigError, match="talk must be one of"):
        config.load(tmp_path)


def test_an_empty_model_means_the_usual_one(tmp_path):
    (tmp_path / "config.toml").write_text('[brains.claude]\nkind = "claude"\nmodel = ""\n')
    claude = config.load(tmp_path)["brains"]["claude"]
    assert claude["model"] == config.defaults()["brains"]["claude"]["model"] and claude["effort"] == "low"


def test_an_old_or_short_settings_file_still_works(tmp_path):
    (tmp_path / "config.toml").write_text('[brains.local]\nmodel = "gemma"\n')
    config.remember("brain", "glm", home=tmp_path)
    config.remember("model", "glm-5.4", "glm", tmp_path)
    cfg = config.load(tmp_path)
    assert cfg["brain"] == "glm" and cfg["brains"]["glm"]["model"] == "glm-5.4"
    assert cfg["brains"]["glm"]["url"].startswith("https://api.z.ai")  # the rest comes from the ready-made one
    assert cfg["brains"]["local"] | {"model": "gemma", "file": "auto"} == cfg["brains"]["local"]


def test_a_server_that_was_closed_is_found_again(server, monkeypatch):
    gone = "http://127.0.0.1:9/v1"  # nothing listens there
    places = iter([gone, server.url])
    monkeypatch.setattr(openai.OpenAIBrain, "_find", lambda self: setattr(self, "url", next(places)))
    assert think({"model": "Qwen-test"}) == "click 1\n"
    with pytest.raises(brains.BrainError, match="Cannot reach"):
        think({"url": gone, "model": "Qwen-test"})  # your own address is never replaced by another


CLAUDE = """#!{python}
import json, os, sys, time
open(f"{log}-{{os.getpid()}}", "w").close()  # each has its own: two that add to one file at once lose a line on a PC
question = json.loads(sys.stdin.readline())["message"]["content"]
if not isinstance(question, str):
    parts = [part.get("text") or part["source"]["media_type"] + " " + part["source"]["data"] for part in question]
    print(json.dumps(dict(type="result", is_error=False, result=" + ".join(parts))), flush=True)
if question == "signed out":
    print(json.dumps(dict(type="result", is_error=True, result="Not logged in. Please run /login")), flush=True)
    sys.exit(1)
if question == "crash":
    sys.exit("something broke")
for words in ("click", " 1\\n", "click 2"):
    print(json.dumps(dict(type="stream_event", event=dict(delta=dict(text=words)))), flush=True)
    time.sleep(0.05)
print(json.dumps(dict(type="result", is_error=False, result="click 1\\nclick 2")), flush=True)
time.sleep(60)
"""


@pytest.fixture
def claude(tmp_path, monkeypatch):
    log = tmp_path / "log"
    program(tmp_path / "claude", CLAUDE.format(python=sys.executable, log=str(log).replace("\\", "/")))
    monkeypatch.setattr(command, "PATH", str(tmp_path))
    monkeypatch.setattr(command, "READY", command.Ready())
    yield brains.make({"brains": {"claude": {"kind": "claude"}}}, "claude"), log
    command.READY.stop()


def started(log, times):
    end = time.monotonic() + 5
    while (n := len(list(log.parent.glob("log-*")))) < times and time.monotonic() < end:
        time.sleep(0.01)
    return n


def test_claude_code_waits_ready_and_answers_word_by_word(claude):
    brain, log = claude
    brain.get_ready("rules")
    assert started(log, 2) == 2  # one for your words so far, and one in case you change them
    brain.get_ready("rules")
    first = command.READY.programs[0]
    answer = brain.think("rules", "a screen")
    assert next(answer) == "click" and first.poll() is None  # the first word, long before the end
    assert "".join(answer) == " 1\nclick 2" and first.poll() is not None
    assert started(log, 3) == 3 and first not in command.READY.programs  # the next one is already starting
    ready = list(command.READY.programs)
    assert "".join(brain.think("other rules", "a screen")) == "click 1\nclick 2"
    assert command.READY.programs == ready  # those with your usual rules still wait


def test_an_answer_that_nobody_needs_ends_its_claude(claude):
    brain, _ = claude
    answer = brain.think("rules", "a screen")
    next(answer)
    brain.cancel()
    assert brain.program.wait(3) != 0


def test_problems_of_claude_code_are_explained(claude):
    brain, _ = claude
    with pytest.raises(BrainError, match="claude auth login"):
        list(brain.think("rules", "signed out"))
    with pytest.raises(BrainError, match="something broke"):
        list(brain.think("rules", "crash"))


SHOT = Picture(b"a picture", (10, 10), (0, 0, 10, 10))


def test_a_model_that_can_look_gets_the_picture(server):
    brain = openai.OpenAIBrain("local", {"url": server.url, "model": "Qwen-test"})
    assert "".join(brain.think("s", "p", picture=SHOT)) == "click 1\n" and brain.sees
    image, text = server.bodies[0]["messages"][-1]["content"]
    assert image["image_url"]["url"].startswith("data:image/jpeg;base64,") and text == {"type": "text", "text": "p"}
    list(brain.think("s", "p"))
    assert server.bodies[1]["messages"][-1]["content"] == "p"


def test_a_model_that_only_reads_refuses_it_once(server):
    server.blind = True
    cfg = {"kind": "openai", "url": server.url, "model": "Qwen-blind"}
    brain, settings = openai.OpenAIBrain("mine", cfg), {"brains": {"mine": cfg}}
    assert brain.sees and brains.sees(settings, "mine")
    assert "".join(brain.think("s", "p", picture=SHOT)) == "click 1\n"  # you do not notice it
    assert not brain.sees and not brains.sees(settings, "mine")
    list(brain.think("s", "p", picture=SHOT))
    assert [type(b["messages"][-1]["content"]) for b in server.bodies] == [list, str, str]


def test_a_server_that_refuses_everything_is_not_called_blind(server):
    server.refuse = 400
    brain = openai.OpenAIBrain("mine", {"url": server.url, "model": "Qwen-broken"})
    with pytest.raises(BrainError, match="400"):
        list(brain.think("s", "p", picture=SHOT))
    assert brain.sees


def test_you_can_keep_the_pictures_from_a_model(server):
    brain = openai.OpenAIBrain("mine", {"url": server.url, "model": "Qwen-test", "sees": False})
    list(brain.think("s", "p", picture=SHOT))
    assert server.bodies[0]["messages"][-1]["content"] == "p"
    known = {"a": {"kind": "claude"}, "b": {"kind": "codex", "sees": False}, "c": {"kind": "command"}}
    assert [brains.sees({"brains": known}, name) for name in "abc"] == [True, False, False]


def test_claude_code_gets_the_picture_before_the_words(claude):
    brain, _ = claude
    assert "".join(brain.think("rules", "a screen", picture=SHOT)) == "image/jpeg YSBwaWN0dXJl + a screen"


CODEX = """#!{python}
import sys
args = sys.argv[1:]
seen = open(args[args.index("--image") + 1]).read() if "--image" in args else "nothing"
with open(args[args.index("-o") + 1], "w") as f:
    f.write(f"saw {{seen}}, read {{sys.stdin.read().split()[-1]}}")
"""


def test_codex_gets_the_picture_as_a_file(tmp_path, monkeypatch):
    program(tmp_path / "codex", CODEX.format(python=sys.executable))
    monkeypatch.setattr(command, "PATH", str(tmp_path))
    brain = brains.make({"brains": {"codex": {"kind": "codex"}}}, "codex")
    assert "".join(brain.think("rules", "map", picture=SHOT)) == "saw a picture, read map"
    assert "".join(brain.think("rules", "map")) == "saw nothing, read map"
