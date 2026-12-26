# Guide

Everything that Echodive can do on a Mac, in detail. The short version is in the [README](../README.md), and the first
version for Windows has [a page of its own](windows.md).

- [Talk to it](#talk-to-it)
- [Let it see](#let-it-see)
- [The model on your Mac](#the-model-on-your-mac)
- [Teach by showing](#teach-by-showing)
- [Your phone as a remote](#your-phone-as-a-remote)
- [What happens inside](#what-happens-inside)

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

## Let it see

**To let it see**, also allow your terminal under **Screen & System Audio Recording**, in the same place. The brain then
gets a picture of the window in front with each order, so it can use what macOS has no name for: a photo, a symbol, a
drawing. Claude, Codex and most services can look at pictures. Your own model does it without internet when a second one
is beside it, such as Qwen3-VL 4B (3 GB, and 4 GB of free memory): [how to add it](brains.md#let-it-see).
Without any of this, Echodive works with the names alone.

What has no name, on 12 real web pages: *open the video with the black puppy*, *click on the paper plane*, *take the
green square*. With Qwen3-VL 4B beside it, the model on your Mac does 86 of 97 such things right, in 0.9 s. With
names alone it did 50.

## The model on your Mac

**Model:** nothing to start. If LM Studio, Ollama, Unsloth or another server is open, Echodive uses it.
If not, it looks for a model file (`.gguf`) on your Mac, prefers a Qwen, and starts it by itself with
`llama-server` (from Unsloth, or `brew install llama.cpp`). `echodive models` shows what it found.

If a cloud brain fails during a dive, your local model finishes the job. It never happens the other
way round, so your screen text does not start leaving the Mac by itself.

## Teach by showing

1. Choose **Teach by showing**, do the task yourself, and choose **Finish the lesson**.
2. Say in one sentence what you did, for example *write to Sam that I am late*.
3. Now ask *write to Lea that the train is stuck*.

Echodive finds by itself that "Sam" and "I am late" are the parts that change, because you typed them
and also said them. Learning needs no model and no picture of your screen. A lesson keeps button
names and asks before it keeps any other words you typed. Password fields and password apps are
skipped. When a step no longer fits the screen, your model takes over.

## Your phone as a remote

Choose **Use my phone as a remote** in the menu and scan the code in the Terminal window. No app
to install. It looks like a dive computer: the screen gets darker with every step and turns orange
when it needs you.

- Your lessons and past dives are one tap away. Tap a dark word to change it.
- Approve a risky move by holding the round button until the ring is full. A stray tap does nothing.
- Stop, or add a note, while it works. Your phone keyboard's microphone gives you voice for free.

Both devices must be on the same network, and macOS may ask to allow incoming connections. Every
start makes a new code and kills the old one. The phone can switch Echodive off, but not on.

![Four phone screens: ask, the steps under way, the question before sending, and the proof](images/phone.png)

## What happens inside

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
  command. See [brains.md](brains.md).
