<img src="docs/images/icon.svg" width="88" alt="">

# Echodive

**Talk to your Mac. It sees the window, does what you say, and answers you.**

Echodive is a desktop agent you switch on and off. It looks at the window in front, as text and as a picture, asks the
model that you choose for the next move, checks it, and does it. Then it looks again to see what happened.
It also works without internet, with a model on your Mac. Nothing leaves your Mac unless you choose a cloud brain.

![Four phone screens: ask, the steps under way, the question before sending, and the proof](docs/images/phone.png)

> Early version. It starts in practice mode, where it shows its moves and touches nothing.

## Quick start

Needs macOS 14 or later and Python 3.11 or later (or [uv](https://docs.astral.sh/uv/)).

```bash
bash install.sh voice            # or without voice: bash install.sh
.venv/bin/echodive demo        # a pretend dive, no model or permission needed
.venv/bin/echodive check       # tests every part on your Mac
.venv/bin/echodive app         # starts the menu bar app
```

Then click the **round button** at the bottom of your screen and talk. Or type, with **Tell Echodive…** in the menu bar.
When you trust it, untick **Practice mode**.

`check` asks for permission to control the Mac, in **System Settings > Privacy & Security**. It is called
**Accessibility** up to macOS 26, **Device Control and Data Access** in 27.0 to 27.2, and **System & App
Protection Override** from 27.3. Allow your terminal, quit it with Cmd+Q, open it again, and
run `check` once more. After that you can also double-click `Start Echodive.command`.

**To let it see**, also allow your terminal under **Screen & System Audio Recording**, in the same place. The brain then
gets a picture of the window in front with each order, so it can use what macOS has no name for: a photo, a symbol, a
drawing. Claude, Codex and most services can look at pictures. Your own model does it without internet when a second one
is beside it, such as Qwen3-VL 4B (3 GB, and 4 GB of free memory): [how to add it](docs/brains.md#let-it-see).
Without any of this, Echodive works with the names alone.

**Model:** nothing to start. If LM Studio, Ollama, Unsloth or another server is open, Echodive uses it.
If not, it looks for a model file (`.gguf`) on your Mac, prefers a Qwen, and starts it by itself with
`llama-server` (from Unsloth, or `brew install llama.cpp`). `echodive models` shows what it found.

**Another model:** choose it in **Settings > Driver**, or in the Terminal:

```bash
echodive use local                 # your own model, nothing leaves the Mac
echodive use claude                # or codex: the login you already have. Claude Code is kept ready
echodive use deepseek              # or glm, qwen-cloud, openrouter: asks for a key once
echodive use openrouter z-ai/glm-5.2
```

**Which one?** Claude understands far more, a local model is quicker and private. The same 128 sentences, in windows
that neither had seen before:

| | Claude Sonnet | Qwen 4B on your Mac |
|---|---|---|
| Found the right thing | 93 of 96 | 70 of 96 |
| Pressed a wrong thing | 3 of 128 | 16 of 128 |
| From your last word to the press | about 1.2 s | about 0.5 s |
| Text and picture of the window | go to Anthropic | stay on your Mac |

What has no name, on 12 real web pages: *open the video with the black puppy*, *click on the paper plane*, *take the
green square*. With Qwen3-VL 4B beside it, the model on your Mac does 86 of 97 such things right, in 0.9 s. With
names alone it did 50.

If a cloud brain fails during a dive, your local model finishes the job. It never happens the other
way round, so your screen text does not start leaving the Mac by itself.

## Talk to it

**In real time:** click the round button once and just talk, one order after the other: *open YouTube*, *search for
cats*, *open the first video*. No key in between. The button is blue while it listens. Your words appear at the top of
the screen while you say them, and each step is done as soon as you begin the next one: Chrome opens while you still
say "and then YouTube". The cursor of Echodive already flies to the button that you mean while you are still talking,
and presses it when you are done. Click the button again, or say *stop listening*, to switch your voice off. Locking the
Mac does it too. Drag the button if it is in the way.

- Say it in your own words. No name is needed, also while a video or music plays. The model on your Mac decides if it is
  an order or talk with somebody else, also when Claude or another cloud brain does the work.
- While something plays, it listens to the voice that is clearly louder, so yours must be. When the video is as loud as
  you, it does not hear you: hold **Ctrl+Option** instead. Your Mac is muted until you let go, except in a call.
- A video can say something that sounds like an order. Switch your voice off while you only watch.
- Only in a call, start with its name: *Echodive, open Notes.* Else it would do what you tell the others.
- It only asks before it sends, publishes, pays or deletes something, on a small card at the top of the screen. Answer
  in your own words: *yes*, *okay*, *not yet*. In a call, say its name first: *Echodive, yes.*

**Or with a key:** hold **Ctrl+Option**, say what you want, and let go. In French, in English, or another language:

- *Open Notes, create a note, and write buy some milk.*
- *Ouvre les réglages système et active le mode sombre.*
- *Write to Sam that I am late, and send it.* It asks before sending: hold the keys again and say *yes* or *no*.
- *Stop.*

**Any button, any menu.** Say what you want in your own words: *expand the window*, *quit WhatsApp*, *do full
screen*, *put the window on the left*, *mets la vidéo en pause*. No list of orders is written in Echodive for this:
macOS says what the app in front can do, and your model picks what fits. *Double-click on*, *right-click on* and
*drag this onto that* work with the names you see.

**The way you see it.** *Open the first video*, *the last mail from Lina*, *the one below Karim*, *the button at the top
right*. Echodive finds the lists of a window from the places of their lines and from where their links lead, and the
model gets them in that order. *The one with the black dog*, *the paper plane*, *the grey shoes*: what has no name is
found in the picture.

**Videos and sound.** *Go to minute nine*, *two minutes further*, *back to the beginning*, *sound to forty*. It moves
the slider and then reads where it really is.

**Write and correct by voice.** *Write to ann@example.com that I am late.* Then: *change Monday to Tuesday*, *add that
Tom comes too*, *make it shorter*. Only those words change, the rest of your text stays as it is. *Send it* shows you
the whole mail and asks first. An address that you did not give is never made up.

**It answers you.** *What does this mail say?*, *who made this video?*, *how much is it?* It reads the whole page, also
what is scrolled away. *What colour is the car?* It looks at the picture. It says the answer out loud in your language,
on your Mac. To interrupt it, talk louder than it
does, or press Esc once. It stays silent while you are in a call. **Settings > Say out loud** has *Answers and
questions*, *Everything* and *Never*.

**It shows you.** *Where do I change the sound?* The cursor goes there, and nothing is pressed.

**It explains.** *Explain this bill to me.* *Why is there an error?* It talks like a friend beside you, one short
sentence after the other, and its cursor goes to each thing while it talks about it. *What is this?* is about what is
under your mouse, or the words that you marked. *Show me how to make a chart, I want to do it myself*: it shows one
step, waits until you did it, and shows the next one (the model on your Mac shows the first step only). Say *stop*, or
anything else, and it is quiet.

**It watches over you.** While your voice is on, the model on your Mac reads the window in front, and warns you when
somebody tries to trick you: a parcel that costs 1.99 €, a "new number" of your child, a page that only looks like your
bank. It saw 51 of 55 invented tricks and raised no alarm in 169 normal windows. So it helps, but it does not see
everything: no warning does not mean that all is well. It needs a model on your Mac, because this never goes to a cloud.
**Settings > Warn me of tricks and fake messages** switches it off.

**One after the other.** With a cloud brain, *no, the other one*, *do it again* and *it is not expanded* are about what
you just asked.

**A cursor of its own.** It flies to the button, shows its name, and presses only when it is there. Your own pointer
stays where your hand left it. A small light spreads from its tip when it presses. It shows your voice while you
talk, glows orange when it asks you something, and turns green when it worked and red when it did not. See it
without touching anything: `.venv/bin/python -m echodive.ui.overlay`. It follows *Reduce Motion*. `halo = false` in
the settings file switches it off.

A request with several steps is done one step at a time. When a step does not work, it stops there and says
which one. When it is not sure, it asks you before going on. Apps can be named as you like: "note",
"Calendrier" and "teams" are found.
Your voice becomes text on your Mac, with Whisper. The first start downloads that model once (1.6 GB). macOS asks to
let your terminal use the microphone. To try only your voice, without touching anything: `echodive listen` shows your
words and the steps while you talk. Mail addresses are hard to understand for it, so check them or type them.

Sites open by their name, in the browser you are looking at: *Open Chrome, then open YouTube and search for couscous
recipes.* Then: *Play the first video.* Or in one go: *Open YouTube and pick the first video about bees.*

**Nothing is written in stone.** The usual sentences ("open Mail") and a few sites stand in one small file,
`phrases.toml`, only because they are then done in a thousandth of a second. Everything also works when that file is
empty: the model understands your words, in any language. What you say often, and the sites that you use, are added by
themselves.

## Teach by showing

1. Choose **Teach by showing**, do the task yourself, and choose **Finish the lesson**.
2. Say in one sentence what you did, for example *write to Sam that I am late*.
3. Now ask *write to Lea that the train is stuck*.

Echodive finds by itself that "Sam" and "I am late" are the parts that change, because you typed them
and also said them. Learning needs no model and no picture of your screen. A lesson keeps button
names and asks before it keeps any other words you typed. Password fields and password apps are
skipped. When a step no longer fits the screen, your model takes over.

## Controls

| Do this | It does this |
|---|---|
| Click the round button | your voice on, until you click it again (voice install) |
| Tap Ctrl+Option twice | the same, from the keyboard |
| Tap Ctrl+Option+Cmd | switch on or off |
| Hold Ctrl+Option | talk, until you let go (voice install) |
| Esc | its voice is quiet at once |
| Esc Esc | stop now, or forget the lesson you are showing |
| Use the mouse or keyboard | Echodive waits until you finish |
| Hold Ctrl+Option and say "yes" or "no" | answers its question |
| Tell it something during a dive | your note changes the dive |
| Say or type "stop" or "arrête" | stops too |

## How it works

```mermaid
flowchart LR
    M[Front window] --> S[Sonar<br/>numbered map, and a picture]
    S --> D[Driver<br/>your local model]
    L[Logbook<br/>your facts, tips, past dives] --> D
    D -->|one move per line| G{Gate<br/>plain code}
    G -->|safe| H[Hands]
    G -->|risky| Y[Asks you]
    Y --> H
    H --> M
    D -.->|stuck| B[Deep brain<br/>optional]
    B -.->|advice| D
```

- **Names and a picture.** macOS tells the name, the place and the kind of everything in a window, so a press hits the
  middle of the right button. The picture shows the rest. Both use the same places, so a model can say *12* for a
  button and *@412,300* for a flower in a photo. A press on a place is checked by what macOS says is there and by the
  words that can be read there.
- **Small models are enough.** A 4B text model understands your words and picks a name. Another 4B model looks at the
  picture, for what has no name or not the one that you said. In a window with almost no names, the words are read from
  the picture on your Mac and get numbers too.
- **Moves run as they stream.** The first click happens while the model writes the second.
- **No invented buttons.** With llama.cpp, a grammar made for each screen only allows
  buttons that are really there.
- **Done means proven.** The model must quote words from the screen, and plain code checks that they
  are there and appeared since the start. Otherwise the result says "I could not prove it".
- **A yes is for one thing.** If the text changes while you decide, your approval no longer counts.
- **Never twice by accident.** When an app does not confirm a click, Echodive looks before it does
  anything else. It also tells you when you already allowed the same button.
- **Muscle memory.** Ask for something that you taught, or that worked before with a local model, and the known steps
  run without waiting for the model, which then only checks the result. If a button is missing or appears twice, the
  model takes over.
- **It starts before you finish.** "Open Mail and write to Sam" opens Mail while you still talk. The usual sentences
  need no model at all, so they do not wait for one.
- **One step at a time.** "Open this, create that, then write this" becomes small goals. The model on your Mac says which.
- **A few presses away.** "Turn on dark mode" in the settings: the small model says what opens the place for it, presses
  that, and looks at what is new. When it is not there, it looks for it in the search field of the window.
- **It reads before you speak.** While your voice is on, the window in front is read again whenever it changes. So only
  your words are left to understand, and the model begins to answer when you make a pause.
- **Every button, row and command.** A big model gets them all, with their place. For a small one, plain code does the
  counting, and one more question checks the choice. The menu bar is read without opening it.
- **One press, then a look.** When nothing changes, it says so. It does not try the next button.
- **It knows when to stop.** After each change, code or one yes-or-no question to a local model tells if the
  goal is reached. A button that did its work is not pressed again, so a small model cannot fill your cart.
- **Any brain.** A local model, Claude Code, Codex, DeepSeek, GLM, Qwen, OpenRouter, or your own
  command. See [docs/brains.md](docs/brains.md).

## Your phone as a remote

Choose **Use my phone as a remote** in the menu and scan the code in the Terminal window. No app
to install. It looks like a dive computer: the screen gets darker with every step and turns orange
when it needs you.

- Your lessons and past dives are one tap away. Tap a dark word to change it.
- Approve a risky move by holding the round button until the ring is full. A stray tap does nothing.
- Stop, or add a note, while it works. Your phone keyboard's microphone gives you voice for free.

Both devices must be on the same network, and macOS may ask to allow incoming connections. Every
start makes a new code and kills the old one. The phone can switch Echodive off, but not on.

## Use it from Claude Code or Codex

Start the app, then run in this folder:

```bash
claude mcp add --scope user echodive -- "$PWD/.venv/bin/echodive" mcp
codex mcp add echodive -- "$PWD/.venv/bin/echodive" mcp
```

They get five tools: `look`, `act`, `dive`, `stop` and `status`. The same switch, gate and stop
key apply to them.

## Safety and privacy

- It asks before it sends, publishes, pays, deletes or agrees to something: Send, Delete, Pay, Allow, and the same
  buttons in other languages. Also before web addresses you did not mention, and everything in a terminal. No answer
  for a minute means no.
- It does not ask to quit an app or to close windows. The app still asks you about what is not saved.
- It never types into password fields and never reads password apps.
- The gate judges button names. **It can miss a risky button with a harmless name.** Set
  `ask = "always"` to confirm every move.
- With a local brain, everything stays on your Mac. With a cloud brain, or when Claude Code or Codex calls `look`, the
  text of the front window goes to that company. A cloud brain also gets a picture of that window (when you allowed it,
  with password fields painted black), the names of the menu commands, your last three requests, your words so far
  when you pause, and with a request what is under your mouse and the words that you marked.
- The guardian reads your windows with the model on your Mac only, also when a cloud brain does the work. It keeps
  nothing. **It can miss a trick**, so stay careful yourself.
- Your voice, and the voice of Echodive, never leave the Mac.
- Your requests and results are kept in `~/.echodive`. The text it typed and the pictures are not. There is no
  telemetry.
- The phone remote is off until you start it. Its requests are signed but not encrypted, so use it
  only on a network you trust.

More in [SECURITY.md](SECURITY.md).

## Limits

- A place in the picture is less exact than a button with a name: of small symbols side by side, it may take the one
  beside it. With a model on your Mac that only reads text, it can only press what macOS can describe or what can be
  read. Fast games are too fast for it.
- Lessons cover clicks, typing and shortcuts, not dragging and right clicks.
- The numbers above are from pretend windows with names as in real apps, and from pages that were recorded.
- The 4B model finds the right thing for 7 sentences in 10. For real work, take a bigger one.
- It hears you over its own voice only when you are clearly louder than it is.
- Each order to Claude Code uses a little of your plan: one question, or a few for a longer task. A pause in your
  sentence can cost one more, and so can a video that says something like an order while your voice is on.
- Proof shows that something appeared on screen, not that it is what you meant.
- The guardian was tested on invented tricks and on recorded windows, not yet on real mail.
- Small models do best with short tasks. Run `echodive bench` to score yours.
- It has one window at a time in view: the front one.

## Commands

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

## For developers

[docs/architecture.md](docs/architecture.md) explains the code, [CONTRIBUTING.md](CONTRIBUTING.md)
how to change it.

## Thanks
Inspired by OpenAI Skydive, by [NVIDIA NOCA](https://github.com/NVIDIA/NOCA) (Apache 2.0) for binding actions to what
was seen and asking for evidence, by [Stardive](https://github.com/DanielOu1208/stardive) (Apache 2.0) for starting
early, by [Clicky](https://github.com/farzaa/clicky) (MIT) for a cursor that explains, and by
[Freefall](https://github.com/walidboulanouar/freefall) (MIT), whose notes on keyboard layouts prevented a nasty bug
here. The code is written from scratch. Not affiliated with any of them. The phone page uses the
[Saira](https://github.com/Omnibus-Type/Saira) typeface (SIL Open Font License). MIT license.