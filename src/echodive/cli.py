"""The echodive command."""

import argparse
import sys
import tempfile
import time
from pathlib import Path

from . import __version__, brains, system
from .config import HOME, ConfigError, load, remember

ON_WINDOWS = sys.platform == "win32"


def need_mac():
    if ON_WINDOWS:
        sys.exit("This does not work on Windows yet. Type your orders into the window of: echodive app")
    if sys.platform != "darwin":
        sys.exit("This needs macOS or Windows. Try: echodive demo")


def app(args):
    if ON_WINDOWS:
        from .win.app import main

        print("Echodive is the small bar at the bottom of your screen. Keep this window open. Results appear here too.")
        return main()
    need_mac()
    from .ui.app import main

    print("Echodive is in the menu bar, at the top right. Keep this window open. Results appear here too.")
    main()


def check(args):
    if ON_WINDOWS:
        from .win.check import main
    else:
        need_mac()
        from .check import main

    sys.exit(main())


def listen(args):
    """Try your voice: shows your words and the steps while you talk, and touches nothing."""
    need_mac()
    from .core.choose import Perhaps
    from .core.diver import Diver
    from .core.talk import Talk
    from .mac import sounds
    from .mac.hands import MacHands
    from .ui import NO_VOICE, load_live, load_voice

    cfg = load() | {"mode": "act"}
    voice = load_voice(cfg)
    if voice is None:
        sys.exit(NO_VOICE)

    class OnlyShow(Diver):
        def add(self, steps, *_, **__):
            for step in steps:
                what = "the model would decide" if isinstance(step, Perhaps) else "now I would do"
                print(f"\r\033[K  {what}: {step}", flush=True)

    def words(said):
        print(f"\r\033[K{said[-70:]}", end="", flush=True)

    def end(said, answer):
        if said or answer:
            print(f"\r\033[KHeard: {said}" + (f"   ({answer})" if answer else ""), flush=True)

    def begin():
        call = sounds.who_calls(mine=live.process)
        if call:
            print(f"\r\033[K(You are in a call in {call}, so say “Echodive” first)", flush=True)
        return Talk(diver, live=True, loud=bool(sounds.who_talks()), call=bool(call))

    diver = OnlyShow(cfg, MacHands(cfg))
    print("One moment...", flush=True)
    voice.warm_up()
    try:
        diver.wake_model()
    except (brains.BrainError, OSError) as e:
        print("No model on this Mac to understand what you say, so only simple orders work:", e, flush=True)
    live = load_live(voice, begin, words, end, lambda: bool(sounds.who_talks() or sounds.who_calls(live.process)))
    print("Talk, for example: open Chrome, then YouTube, and search for cats. Ctrl+C ends it.", flush=True)
    try:
        live.program.join()
    except KeyboardInterrupt:
        live.stop()
        live.program.join(2)
        print("\nThe microphone is off.")


def demo(args):
    system.HERE = system.MAC  # it shows a pretend Mac, also on a PC
    from .sim import demo

    with tempfile.TemporaryDirectory() as tmp:
        sys.exit(0 if demo(Path(tmp)) else 1)


def bench(args):
    system.HERE = system.MAC  # its small screens are those of a Mac
    from .bench import run, tasks

    cfg = load()
    name = args.brain or cfg["brain"]
    brain = brains.make(cfg, name)
    if hasattr(brain, "resolve"):
        brain.resolve()
    print(f"Brain: {name} {brain.model}\n")
    run(brain)
    if brains.on_this_mac(cfg, name) or args.tasks:
        print()
        tasks(brain)


def models(args):
    from .brains import engine
    from .brains.openai import scan

    cfg, here = load(), f"on this {system.HERE.computer}"
    print("Brains (the arrow is the one in use)")
    for name, brain in cfg["brains"].items():
        place = f"stays {here}" if brains.on_this_mac(cfg, name) else brains.missing(cfg, name) or "set up"
        arrow = "->" if name == cfg["brain"] else "  "
        print(f" {arrow} {name:<11} {brain.get('model') or 'its own default':<34} {place}")
    print(f"\nModel files {here} that Echodive can start by itself")
    found, local = engine.files(), cfg["brains"]["local"]
    chosen, eyes = engine.choose(found, local.get("file", "auto")), local.get("eyes", "auto")
    eyes = chosen if chosen and chosen.eyes else engine.choose(engine.with_eyes(), eyes) if eyes else None
    for m in found:
        print(f" {'->' if m == chosen else '  '} {m}" + ("  looks at your windows" if m == eyes and cfg["see"] else ""))
    if not found:
        print("    none")
    elif not engine.program():
        print(f"    The program to run them is missing: {system.HERE.llama}")
    for s in scan(brains.base.key_for("local", {})):
        state = "needs a key: echodive key local" if s.locked else ", ".join(s.models) or "no model loaded"
        print(f"\nAlready running: {s.url}  (port of {s.name})\n    {state}")
    print("\nChange with: echodive use NAME [MODEL]")


def use(args):
    from .brains import engine

    cfg = load()
    if args.brain not in cfg["brains"]:
        sys.exit(f"There is no brain called {args.brain!r}. You have: {', '.join(cfg['brains'])}")
    if args.model and args.brain == "local":
        if args.model != "auto" and engine.choose(engine.files(), args.model) is None:
            sys.exit(f"There is no model file {args.model!r} on this {system.HERE.computer}. See: echodive models")
        remember("file", args.model, "local")
    elif args.model:
        remember("model", args.model, args.brain)
    remember("brain", args.brain)
    print(f"Echodive now uses {args.brain}" + (f" with {args.model}." if args.model else "."))
    if not brains.on_this_mac(cfg, args.brain):
        print("The text of the front window goes to that company during a dive.")
    if brains.missing(cfg, args.brain) == "needs a key":
        print(f"It still needs a key. Run: echodive key {args.brain}")
    print("If the app is open, quit it and start it again.")


def key(args):
    if not ON_WINDOWS:
        need_mac()
    cfg = load()
    if args.brain not in cfg["brains"]:
        sys.exit(f"There is no [brains.{args.brain}] in {HOME / 'config.toml'}")
    print(f"Paste the key when {system.HERE.name} asks. It is saved in {system.HERE.keychain}.")
    sys.exit(brains.base.save_key(args.brain))


def history(args):
    from .core.logbook import Logbook

    load()
    for d in Logbook().history(args.number):
        first = f", first move {d['first_move']}s" if d.get("first_move") else ""
        print(f"{d['time']}  {d['goal']}\n  {d['result']}  ({d['seconds']}s{first}, {d['brain']}, {d['mode']})")


def mcp(args):
    from .links.mcp_server import main

    main()


def send(args):
    from .links import bridge

    if args.name == "look" and sys.stdout.isatty():
        print("Click the window you want to see (3 seconds)...", file=sys.stderr)
        time.sleep(3)
    try:
        print(bridge.ask({"do": "tell"}.get(args.name, args.name), " ".join(getattr(args, "goal", []))))
    except ConnectionError as e:
        sys.exit(str(e))


def parser():
    p = argparse.ArgumentParser(
        prog="echodive", description=f"A local desktop agent for {system.HERE.name}, with any brain."
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="name", metavar="command", required=True)

    def add(name, run, help, *arguments):
        c = sub.add_parser(name, help=help)
        for flags, options in arguments:
            c.add_argument(flags, **options)
        c.set_defaults(run=run)

    add("app", app, f"start the {'small bar at the bottom' if ON_WINDOWS else 'menu bar app'}")
    add("check", check, f"test every part on this {system.HERE.computer}")
    add("listen", listen, "try your voice: shows what it hears, touches nothing")
    add("demo", demo, "a pretend dive: no model, no permission")
    add("bench", bench, "score a model as a driver", ("--brain", {"help": "a name from config.toml"}),
        ("--tasks", {"action": "store_true", "help": "whole tasks too, also for a cloud brain"}))  # fmt: skip
    add("models", models, "list the models and tools found on this computer")
    add("use", use, "choose the brain, and its model", ("brain", {}), ("model", {"nargs": "?"}))
    add("key", key, f"save a key in {system.HERE.keychain}", ("brain", {}))
    add("do", send, "send a goal, or a note to the running dive", ("goal", {"nargs": "+"}))
    add("look", send, "print the map of the front window")
    add("stop", send, "stop the current dive")
    add("status", send, "on or off, brain and mode")
    add("history", history, "past dives", ("-n", {"dest": "number", "type": int, "default": 10}))
    add("mcp", mcp, "server for Claude Code, Codex and other MCP clients")
    return p


def main(argv=None):
    if ON_WINDOWS:  # when it is written into a file, Windows only takes the letters of one language
        for out in filter(None, (sys.stdout, sys.stderr)):
            out.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    try:
        args.run(args)
    except (ConfigError, brains.BrainError, RuntimeError) as e:
        sys.exit(str(e))
