<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.png">
    <img src="docs/images/logo-light.png" alt="Echodive" width="380">
  </picture>
</h1>

<p align="center"><b>Talk to your Mac. It sees the window, does what you say, and answers you.</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-14%2B-11173a?logo=apple&logoColor=white" alt="macOS 14 or later">
  <a href="docs/windows.md"><img src="https://img.shields.io/badge/Windows-first%20version-11173a" alt="Windows: first version"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-2a4fe0?logo=python&logoColor=white" alt="Python 3.11 or later">
  <img src="https://img.shields.io/badge/works-offline-0b8f62" alt="Works offline">
  <img src="https://img.shields.io/badge/brain-any%20model-3a35e8" alt="Any model">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-ff6b2c" alt="MIT license"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/demo.png">
    <img src="docs/images/demo.webp" width="100%" alt="Four scenes. “Go to minute nine, and pause”: the cursor moves the slider while you still say “pause”. “Tell Sam that I am late, and send it”: it writes the mail and asks before it sends. “Explain this bill to me”: the cursor goes to each line and says what it means. Last, a fake parcel message, and Echodive warns you before you pay.">
  </picture>
  <br>
  <sub>Drawn, not filmed. The cursor, its colors and the way it flies are the real ones. <a href="docs/images/demo.mp4">Watch it as a video</a></sub>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#what-you-can-say">What you can say</a> &nbsp;·&nbsp;
  <a href="#choose-its-brain">Choose its brain</a> &nbsp;·&nbsp;
  <a href="#how-it-works">How it works</a> &nbsp;·&nbsp;
  <a href="#safety-and-privacy">Safety</a> &nbsp;·&nbsp;
  <a href="docs/guide.md">Full guide</a>
</p>

Echodive is a desktop agent that you switch on and off. Click one button and just talk, one order after the other. It
looks at the window in front, asks the model that you choose for the next move, checks it, and does it. Then it looks
again to see what happened. It works without internet too: nothing leaves your Mac unless you choose a cloud brain.

> [!NOTE]
> Early version. It starts in practice mode, where it shows its moves and touches nothing.

## Quick start

You need macOS 14 or later, and Python 3.11 or later (or [uv](https://docs.astral.sh/uv/)).

**1. Download it and install it**

```bash
git clone https://github.com/hammale2003/echodive.git
cd echodive
bash install.sh voice
```

Run the next commands in this folder too.

**2. Test every part on your Mac**

```bash
.venv/bin/echodive check
```

It asks for permission to control the Mac. Allow your terminal, quit it with Cmd+Q, open it again, and run `check` once
more.

**3. Start it**

```bash
.venv/bin/echodive app
```

Click the **round button** at the bottom of your screen and talk. Or type, with **Tell Echodive…** in the menu bar. When
you trust it, untick **Practice mode** there.

<details>
<summary><b>Where macOS hides the permissions</b></summary>
<br>

All of them are in **System Settings > Privacy & Security**.

| For | Allow your terminal under |
|---|---|
| Pressing and typing, up to macOS 26 | **Accessibility** |
| The same, macOS 27.0 to 27.2 | **Device Control and Data Access** |
| The same, macOS 27.3 and later | **System & App Protection Override** |
| Seeing photos, symbols and drawings (you can leave this out) | **Screen & System Audio Recording** |
| Your voice | **Microphone** |

Your voice becomes text on your Mac, with Whisper. The first start downloads that model once (1.6 GB). After all this,
you can also double-click `Start Echodive.command`.

</details>

<details>
<summary><b>Only look at it first: no model, no permission, no voice</b></summary>
<br>

```bash
git clone https://github.com/hammale2003/echodive.git
cd echodive
bash install.sh
.venv/bin/echodive demo
```

This is a pretend dive in the Terminal. It touches nothing. To see the cursor on your own screen, also without a press:
`.venv/bin/python -m echodive.ui.overlay`.

</details>

### On Windows

There is a first version for Windows. You write your orders in a small bar, and it does them in the window in front.
There is no voice yet. [How to start it, what works, and what was tested](docs/windows.md). Testers are very welcome.

## What you can say

There is no list of orders to learn. Use your own words, in French, in English, or in another language.

| | You say | Echodive |
|---|---|---|
| **Do** | *Open YouTube, search for cats, and play the first video* | does each step as soon as you begin the next one |
| **Use any app** | *Put the window on the left*, *turn on dark mode* | finds the button or the menu by itself |
| **Move in a video** | *Go to minute nine*, *two minutes further* | moves the slider, then reads where it really is |
| **Write** | *Write to Sam that I am late* | writes it, and asks before it sends |
| **Correct** | *Change Monday to Tuesday*, *make it shorter* | changes only those words |
| **Ask** | *What does this mail say?*, *how much is it?* | reads the page and tells you out loud |
| **Explain** | *Explain this bill to me*, *what is this?* | goes to each thing with its cursor while it talks |
| **Learn** | *Show me how, I want to do it myself* | shows one step, waits for you, shows the next one |
| **Be warned** | nothing at all | warns you when a message or a page tries to trick you |

"This" is what is under your mouse, or the words that you marked. To stop, say *stop* or press Esc twice. More in the
[guide](docs/guide.md#talk-to-it).

## Choose its brain

Change it in **Settings > Driver**, or in the Terminal:

```bash
.venv/bin/echodive use local      # your own model, nothing leaves the Mac
.venv/bin/echodive use claude     # or codex: the login that you already have
.venv/bin/echodive use deepseek   # or glm, qwen-cloud, openrouter: asks for a key once
```

A big model understands far more, a local one is quicker and private. The same 128 sentences, in windows that neither had
seen before:

| | Claude Sonnet | Qwen 4B on your Mac |
|---|---|---|
| Found the right thing | **93 of 96** | 70 of 96 |
| Pressed a wrong thing | **3 of 128** | 16 of 128 |
| From your last word to the press | about 1.2 s | **about 0.5 s** |
| Text and picture of the window | go to Anthropic | **stay on your Mac** |

A local model needs no setup: Echodive uses LM Studio, Ollama, Unsloth or another server when one is open. If not, it
starts a model file that it finds on your Mac. All brains, and how to add your own: [docs/brains.md](docs/brains.md).

## How it works

```mermaid
flowchart LR
    V([Your voice]) --> D
    W[The window in front] --> S[A numbered map<br/>and a picture]
    S --> D[The brain<br/>that you choose]
    D -->|one move| G{Plain code<br/>checks it}
    G -->|safe| H[Echodive does it]
    G -->|risky| Y[It asks you]
    Y -->|yes| H
    H -->|looks again| W
```

- **It starts before you finish.** The window is read while you talk, and the cursor flies to the button that you mean.
  Each step is done as soon as you begin the next one.
- **It presses real buttons.** macOS says the name and the place of everything in a window. The picture shows the rest: a
  photo, a symbol, a drawing.
- **It looks after each press.** When nothing changed, it says so. A press that did not work is not called done.
- **A small model can drive.** Plain code does the counting and the checking, so a 4B model on your Mac is enough to
  begin with.

The whole story is in the [guide](docs/guide.md#what-happens-inside), and the code in
[docs/architecture.md](docs/architecture.md).

## Safety and privacy

| | What you can count on |
|---|---|
| **It asks first** | before it sends, publishes, pays, deletes or agrees to something, and before everything in a terminal. No answer for a minute means no |
| **It keeps out** | of password fields and password apps |
| **Your voice** | never leaves the Mac |
| **Your screen** | stays on the Mac with a local brain. With a cloud brain, the text and a picture of the window in front go to that company, with password fields painted black |
| **The guardian** | reads your windows with the model on your Mac only, and keeps nothing |
| **What is kept** | your requests and results, in `~/.echodive`. Not the text that it typed, and no pictures. There is no telemetry |

> [!WARNING]
> Echodive judges a button by its name, so **it can miss a risky button with a harmless name**. Set `ask = "always"` to
> confirm every move. The guardian saw 51 of 55 invented tricks and raised no alarm in 169 normal windows, so **it can
> miss a trick** as well. Stay careful yourself.

<details>
<summary><b>The fine print</b></summary>
<br>

- It also asks before it opens a web address that you did not mention. The words for Send, Delete, Pay and Allow are known
  in other languages too.
- It does not ask to quit an app or to close windows. The app still asks you about what is not saved.
- When Claude Code or Codex calls `look`, the text of the front window goes to that company.
- A cloud brain also gets the names of the menu commands, your last three requests, your words so far when you pause, and
  with a request what is under your mouse and the words that you marked. It gets the picture only when you allowed it.
- The phone remote is off until you start it. Its requests are signed but not encrypted, so use it only on a network that
  you trust.

More in [SECURITY.md](SECURITY.md).

</details>

## Controls

| Do this | It does this |
|---|---|
| Click the round button, or tap Ctrl+Option twice | your voice on, until you do it again |
| Hold Ctrl+Option | talk, until you let go. Better beside a loud video |
| Say or type "stop" or "arrête" | stops |
| Esc | its voice is quiet at once |
| Esc Esc | stop now, or forget the lesson that you are showing |
| Tap Ctrl+Option+Cmd | switch on or off |
| Use the mouse or keyboard | Echodive waits until you finish |
| Tell it something while it works | your note changes what it does |

## More that it can do

<details>
<summary><b>Teach it by showing</b></summary>
<br>

Choose **Teach by showing**, do the task yourself, and choose **Finish the lesson**. Say in one sentence what you did, such
as *write to Sam that I am late*. Now ask *write to Lea that the train is stuck*: it finds by itself which words change.
[More in the guide](docs/guide.md#teach-by-showing).

</details>

<details>
<summary><b>Use your phone as a remote</b></summary>
<br>

Choose **Use my phone as a remote** in the menu, and scan the code in the Terminal window. There is no app to install.
[More in the guide](docs/guide.md#your-phone-as-a-remote).

![Four phone screens: ask, the steps under way, the question before sending, and the proof](docs/images/phone.png)

</details>

<details>
<summary><b>Use it from Claude Code or Codex</b></summary>
<br>

Start the app, then run one of these in this folder:

```bash
claude mcp add --scope user echodive -- "$PWD/.venv/bin/echodive" mcp
codex mcp add echodive -- "$PWD/.venv/bin/echodive" mcp
```

They get five tools: `look`, `act`, `dive`, `stop` and `status`. The same switch, the same checks and the same stop key
apply to them.

</details>

<details>
<summary><b>All commands</b></summary>
<br>

Each one comes after `.venv/bin/echodive`.

| Command | What it does |
|---|---|
| `app` | menu bar app |
| `check` | test every part on this Mac |
| `demo` | pretend dive |
| `listen` | try your voice in real time: shows the words and the steps, touches nothing |
| `bench` | score your model on 24 small screens and 24 whole tasks |
| `models` | every brain, and the model files found on this Mac |
| `use NAME [MODEL]` | choose the brain, and its model |
| `key NAME` | save a key in the Keychain |
| `do "goal"` | send a goal, or a note to the running dive |
| `look`, `stop`, `status`, `history` | see, stop, ask, review |
| `mcp` | server for Claude Code, Codex and others |

</details>

## Limits

- It has one window at a time in view: the front one. Fast games are too fast for it.
- The 4B model on your Mac finds the right thing for 7 sentences in 10. For real work, take a bigger one.
- Of small symbols side by side, it may take the one beside the right one. A button with a name is safer. A local model
  that only reads text cannot use what has no name.
- When a video or its own voice is as loud as you, it does not hear you. A video can also say something that sounds like an order, so
  switch your voice off while you only watch.
- Each order to Claude Code uses a little of your plan: one question, or a few for a longer task. A pause in your sentence
  can cost one more, and so can a video that says something like an order while your voice is on.
- "Done" shows that something appeared on the screen, not that it is what you meant.
- The numbers on this page are from pretend windows with names as in real apps, and from pages that were recorded. The
  guardian was not yet tested on real mail.
- Lessons cover clicks, typing and shortcuts, not dragging and right clicks.

## For developers

[docs/architecture.md](docs/architecture.md) explains the code, [CONTRIBUTING.md](CONTRIBUTING.md) how to change it. The
animation at the top is one page, [docs/demo/index.html](docs/demo/index.html).

## Thanks

Inspired by OpenAI Skydive, by [NVIDIA NOCA](https://github.com/NVIDIA/NOCA) (Apache 2.0) for binding actions to what was
seen and asking for evidence, and by [Stardive](https://github.com/DanielOu1208/stardive) (Apache 2.0) for starting early.
The code is written from scratch. Not affiliated with any of them. The name at the top and the phone page use the
[Saira](https://github.com/Omnibus-Type/Saira) typeface (SIL Open Font License). MIT license.
