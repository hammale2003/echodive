# Architecture

```
src/echodive/
  core/       the harness, no macOS, no Windows and no model code
    screen.py     Screen and Element, and how they become text
    picture.py    a picture of the window, which point of the screen each of its points is, and did it change, or one
                  button of it
    sight.py      where is what has no name, and what does the picture show? asks the local model that sees
    layout.py     lists and places, from the boxes of the elements and where links lead: "the third row", "top right"
    text.py       words without accents and capitals, to compare names
    words.py      which words of a text are meant, and which value of a slider
    language.py   the moves: parse, stream, grammar
    instinct.py   what needs no model: the exact name of a button, memory
    phrases.py    the usual sentences of phrases.toml, and those that it learns from you
    book.py       reads phrases.toml, the only place with words of a language, besides the gate
    choose.py     which button, row or menu command do you mean? asks the local model
    ahead.py      what is worked out before you stop talking, once, and the newest first
    meaning.py    the other short questions to the local model: is it an order, which steps, what to write
    tricks.py     the questions of the guardian, with their examples
    angel.py      the guardian: reads the window in front on this Mac, and warns you when somebody tries to trick you
    talk.py       one sentence, followed while it is being said
    echo.py       which words that the microphone heard are its own voice
    spoken.py     from speech to orders: noise, politeness, names of apps
    lesson.py     teach by showing: steps, blanks, matching a request
    question.py   a question with several places to answer, first answer wins
    prompts.py    everything the models are told
    gate.py       ok, ask, no, or "the name does not tell", for every move
    diver.py      Diver (the switch) and Dive (one goal)
    logbook.py    memory in plain files
  brains/     openai.py (servers), engine.py (starts a model file, and a second one that sees),
              command.py (Claude Code, Codex, yours)
  mac/        ax.py, sonar.py (the map), eyes.py (the picture), ocr.py (the words in it),
              hands.py, keyboard.py (hands), speech.py (its voice),
              watch.py (keeps the map of the front window fresh while your voice is on),
              apps.py (every app, also by its name in your language),
              listener.py, chords.py (shortcuts), witness.py (watches a lesson),
              dialogs.py (a window with a question, when there is no card or when you have to write something),
              sounds.py (does another app play sound, or is there a call; mutes the Mac while you hold the keys)
  win/        the same for Windows: api.py (windows, keys and the mouse), uia.py (what a window says about itself),
              sonar.py (the map), eyes.py (the picture), hands.py, keys.py (which key is which),
              apps.py (every app, also by its name in your language), computer.py (what else Windows is asked for),
              bar.py (where you write, and where the questions come), app.py, check.py
  system.py   a Mac or a PC: what has another name there, and what its keys do
  links/      bridge.py (local socket), mcp_server.py, phone.py + phone.html (remote)
  ui/         app.py (menu bar), overlay.py (the cursor and the pill), motion.py (how the cursor flies),
              card.py (a question with two buttons, and the app in front stays there),
              button.py (the round button: voice on or off), voice.py (Whisper, hold to talk),
              live.py (the microphone that stays on: where a sentence starts and ends),
              microphone.py (recording, in a program of its own that can always be ended)
  sim.py, bench.py, check.py, cli.py
```

## One turn

1. `Sonar.look()` reads the front window into a `Screen`.
2. `Screen.render()` makes the text map. New elements get a `*`.
3. When you taught this request, or it worked before, the known steps run first.
   The brain streams moves. `lines()` hands over each line as soon as it is complete.
4. `Dive._made_up()` refuses an address that nobody gave, and `Diver.verdict()` answers ok, ask or no.
5. `still_there()` checks that the button did not change, then the hands act.
6. After a button, or after the first problem, look again. A cloud brain may send 5 moves per answer,
   because each answer takes about a second. A local model sends one, because it is quick and plans badly.

## What it sees

`Sonar` asks macOS for the names. `eyes.picture()` shows the same window, for a brain that `sees`. Neither is enough
alone: names miss a flower in a photo, and a model that only sees a picture presses beside small buttons.

- **One count for both.** The map gives each place in the pixels of the picture (`Picture.spot()`), so [12] stands at
  the same @x,y in both. A brain that counts from 0 to 1000 gets `grid = 1000` in its settings.
- **A number wins over a place.** `Hands.what_is_at()` turns a place into the button of the map that is there. Only when
  there is none does it stay a place, and then the gate judges three things: the name that the model gives it, what
  macOS says is there, and the words that `ocr.words_at()` reads there.
- **`sees = "auto"`** sends a picture to any service, once. When it refuses it and takes the same question without it,
  it is `BLIND` from then on.
- The picture is not needed for speed: Claude's first move took 0.86 to 1.08 s with one and 0.89 to 1.05 s without.
- **The text model on this Mac never gets one.** In a window with fewer than `FEW` names it gets the words that Vision
  reads in the picture, each with its place. The picture goes to a second model, see "What has no name".
- `read` gets all the text of the window (`Sonar.read()`), also what is scrolled away, and the brain is asked again.

## What it writes and moves

- `replace` changes a part of a text. `words.only_place()` finds the quoted words, once and only once, and `Hands`
  marks them in the app and types over them, so the rest and its style stay. An app that lets nobody mark a part gets
  the whole text again. The small model writes the whole new text, and `words.correction()` makes the smallest change of it.
- `set` moves a slider. macOS often says yes and does nothing, as for the sliders of a page. So `Hands.set()` looks at
  the value afterwards, and else presses at that point of the line, or uses the arrow keys.
- `show` moves the cursor there and presses nothing.
- What an app puts into an empty field, such as a signature, is no text of yours: `screen.nothing_written()`.

## When it talks

`Dive._tell()` hands over an answer while it is still being written, and `Speaker` says it sentence by sentence, in the
language of the text. `echo.without()` takes its own words out of what the microphone heard. What is left is yours: it
stops at once, and the words are an order. That needs a voice that is louder than its own (noticed 6 times of 6, silent after 0.5
to 0.9 s; at the same loudness 4 of 6, quieter 0 of 6).

## When it explains

A big model writes `say 12 "…"` for each sentence, and `wait` when it is your turn. `Diver.says()` points at the thing
and comes back when the sentence was said (`on_say`), or after the time that you need to read it. So the cursor follows
the voice, and the next sentence is written meanwhile. `Diver.this()` tells the model what is under your mouse and what
you marked. `Dive._wait_for_you()` goes on when the window has changed after you used the mouse or the keyboard.

For the model on this Mac there are three questions: do you want an order done, a fact, or an explanation (`WANTS`, 239 of
244 right)? All of the window, or one thing (`WHOLE`)? And then the sentences (`TEACH`), each with the number of a thing
that is really there, because a grammar allows no other.

## The guardian

`Watch` calls `Angel.look()` when a window is at rest: after 1 s, after 5 s, then every 20 s. It asks nothing when nothing
new stands there. `Meaning.trick()` asks twice. The first question takes about 0.1 to 0.5 s and says yes too often. After
a yes, the model fills in a form (who, address, whom, what, why) and judges again. Only two times yes is a warning, once
for each sender. Words of yours wait 0.04 s for the model, but 0.6 s while it reads a window, so the guardian never
begins while you talk and stops between its two questions.

Rules: it runs on this Mac or not at all, it touches nothing, it saves nothing, and its own trouble stops nothing else.
A change of its rules needs both numbers again, the tricks that it sees and the false alarms. Two alarms too many, and
people switch it off.

## A big model decides everything

With a brain in the cloud (`Dive.small` is false), nothing is chosen by the small one. This is the way to improve
first: on windows that neither had seen, Claude Sonnet finds 93 of 96 things and the 4B model 70.

- **What it gets** (`prompts.cloud_turn()`): the rules `HANDS`, the map with lists, places and menu commands
  (`map_for_cloud()`), your last requests (`Diver.recent`), and your own words, never rewritten by code. Without the
  places it found 43 of 48.
- **`end`** closes an answer when its moves finish the job, so no second question is needed to hear "done".
  `Dive._it_ended()` then waits for a change that code can see. Without one, the model is asked once more: it may try
  another way, or say `end` again, and then you hear that no change was seen. It is not told to press again, because
  "mute" pressed twice is not mute.
- **`wait`** lasts until something new is there, for a page or for the button that skips an advert.
- **`!`** behind a move means that it sends, pays, publishes or deletes something, in whatever language the button is.
  It may stand behind a press, a key or a drag (`language._RISKY`), and it only ever adds a question.
- **`nothing`** means that the words were for somebody else.
- **`Answer`** reads what it writes on a thread of its own, so "stop" ends it at once (`cancel()` of the brain), and a
  brain with `quick` that gives no sign of life for `FIRST_WORD` seconds is given up. An empty piece is such a sign: it
  comes while a model thinks.
- **`Early`** is its answer to what you said so far, begun when you pause (`Diver._think_early()`). It is used when
  the words and the window are still the same, and stopped otherwise. The cursor may follow its first line. Nothing
  is pressed. Only brains with `quick` do this: a program that takes seconds to start cannot.
- An early answer brings its own menu commands: their numbers change when you select something in the window. It is
  used for `STAYS_GOOD` seconds, and when a text on the screen changed meanwhile, only its moves count, not its words.
- **A press is judged by the window after that press.** `Dive.hurried` means that your next order came first: then
  nobody knows, so it is neither "no change" nor asked again.
- **`Perhaps`** without the name never becomes a search (`Diver._one_by_one()`).
- **No name is needed**, except in a call. `sounds.who_talks()` and `sounds.who_calls()` say what macOS knows about the
  other apps. While something plays (`Talk.loud`), words that are no order are dropped at once. In a quiet room they may
  still be the name of a button.
- **What stays with code**: apps and sites by name, the exact name of a button (`instinct.exactly_named()`), what you
  taught, and the gate.
- **`gate.joins()`** says if new words replace what is in a field or come behind it. The rules in `HANDS` say the same,
  and a test does exactly what they say.
- **`Diver.next_order`** is a real order that waits. What people say to each other waits in the same line as `Perhaps`,
  and must not end the order under way.
- **`Diver.deaf`** says why the model on this Mac cannot judge now. Until it can, only words after the name leave the
  Mac.
- **What stays with the small model**: is it an order, and what an answer to a question means. So a talk between
  people does not leave the Mac. `Dive._perhaps_an_order()` holds the exceptions, for the orders that it does not hear.
- `Ready` keeps two Claude Codes started, with exactly the system prompt that will be used. With another one, each
  question waits seconds for a new start.

## While you talk

Three things happen before you are done, so that little is left to do after your last word:

1. `Watch` asks macOS a few cheap questions every 0.25 s (`Hands.signs()`: which app, which window, what is written).
   When an answer changes, `Diver.look_ahead()` reads the window and its menus, and the model reads them too. They stay
   half read in its memory, so afterwards only your words are new. Each kind of question has a place of its own there
   (`AT_WINDOW` to `AT_KINDS` in `prompts.py`), and long questions share the last one. The clock of a video that plays
   does not count as a change (`Screen.same()`).
2. `Live` reads the sentence so far with Whisper every 0.3 s, on a thread of its own, and `Talk.partial()` cuts it into
   steps. A step goes to `Diver.add()` when the next one has begun and Whisper said the same words twice.
3. At each reading, `Diver.aim()` already asks what the words press. The cursor goes there when the same words came
   twice, or when you paused. It never presses. `Known` keeps the answer, so the real question at the end costs nothing.
   `Newest` drops the work on older words between two questions. Only answers of the model are kept, never the guess
   that stands in when it does not run.

`Talk.final()` gives the rest after 0.5 s of silence, after 0.32 s when `Talk.ready()` knows already what the words
press, or after 1.8 s when the sentence stops in the middle ("open Chrome and"). `Diver.add()` puts steps in one queue,
so orders never overlap. While the keys are held, only apps and sites open early: Ctrl turns a click into another kind
of click.

`Diver.glance()` starts from the look that was taken while you talked, when it is less than a second old and the window
is still the same. A button is always checked again just before the press (`still_there()`). A web page that draws itself
again has a new button with the same name: `Diver._where_it_is_now()` looks once more and takes that one, only in the
same window, only when there is no doubt which one it is, and never after a question, because your yes was for the button
that you saw. When it is really gone, the note begins with "not done". That matters: with the note "the screen changed",
Claude took the press for done 12 times out of 12.

From less than a second of sound, Whisper repeats the example that it was given ("Open Mail, open Mail…"). Hence
`ENOUGH`, the two equal readings, and the check on `compression_ratio`. Do not remove one of them because the
others seem enough: without them, Mail opened by itself.

An app or a site that this Mac knows (`Diver.sure()`) is opened without looking at the screen first.

## Several steps

`Phrases.leading()` takes the usual sentences from the beginning ("open Mail and…"), and `Meaning.plan()` cuts the
rest: a 4B model does one thing well and three things badly. A cloud brain gets everything after the first
apps and sites in one piece. "Tell Sam I am late, and send it" stays whole, because the words after
"tell" may be the message. Each step is a `Dive` that knows the earlier ones. The first one that fails ends
the request. When something changed but the step does not look finished, the owner decides (`Diver._go_on()`).

The exact name of a button (`instinct.exactly_named()`) is pressed without a model. It still goes through the gate, and
names of apps are resolved before it, so a nickname cannot hide a password app.

## What did you mean?

`Meaning` asks the model on this Mac, also when a brain in the cloud is the driver (`Diver.wake_model()` starts it,
`Diver.helper` is its name). Improve its questions in `prompts.py` before adding a sentence to `phrases.toml`: that
file only saves time, and stands in when there is no local model.

- `is_order()`: for the Mac, or for somebody in the room? When it says no, `choose()` still looks for a button with
  that name. It missed 8 of 144 orders, and is just as certain then: its odds do not help.
- `answer()`: do it, only yes, no or other, for the question on the screen. The first two allow it. A word list may
  turn a yes into a no, but never a no into a yes.
- `does()`: what a button does, from its name alone. See the next part.
- `plan()`: which steps are in it? An answer with words that you did not say is thrown away.
- `asks()` and `read()`: is it a question, and what does the window say about it?
- `slider()`, `written()` and `text()`: which slider and where to, which fields and with what, and the text itself.
  `written()` also says what is left to do afterwards ("and send it").
- `meant_for()`, `sends()`: is there a person that it is for, and does it have to go out at once?
- `corrects()`, `comes_later()`: is it about what was just done, and may the button for it come by itself?
- `quits()`: has the app that you name to end as a whole? Only asked when no brain in the cloud does the work.
- `sought()`: the words to look for, when what you mean is not in the window. `searches()`: do you ask for a search, or
  name a thing that may be there?
- `cannot_be_undone()`: may a click on something without a name send, publish, buy or delete?

Do not run several copies of the model at once to measure faster: with four, a Mac of 24 GB answers "Compute error".

## When are you asked first?

Before what nobody can undo, and only then: who gets ten questions stops reading them.

1. **To quit is one move.** `Diver.what_quits()` turns cmd+q, and the menu command that has this shortcut in any
   language, into `quit`. `Hands.quit()` asks the app to end and waits until its windows are gone: WhatsApp closes its
   window at once, and its program goes on for 20 seconds. An app that Echodive runs in is left alone. cmd+q means the
   app in front, so it does nothing when you named another one (`Dive._quits_another()`). A big model writes `quit` and
   the name by itself. The one on this Mac only chooses among what the window shows, so it is asked directly whether the
   app that you name has to end (`Dive._quit_what_you_named()`, `Meaning.quits()`).
2. **`gate.check()` reads the name.** Its words are code, and no model can take a question of theirs away.
3. **A name that they do not know** goes to the model on this Mac (`Meaning.does()`): "Senden" sends, "Abmelden" ends
   something. It gets the name and nothing else. With your whole order beside it, every step of "find the mail from Lea
   and send her the invoice" looked like sending.
4. **"OK" says nothing**, so there your words count (`gate.LOOK`, `Meaning.cannot_be_undone()`): "OK" gives a folder
   its new name, or deletes it.
5. **"Allow" and "Accept"** ask, unless you said that word yourself (`gate.you_said()`).
6. **Without a model on this Mac**, 3 is left out and 4 always asks.

The examples in `prompts.PRESS_LIKE` lean on each other: with one other word for "delete", "Passer" was read as buying.
Measure all kinds of names again after a change.

## Any button, any menu, with a small model

`Chooser.choose()` is its general way, and the place to improve before adding a word to a list. A small model that sees
a flat list of names presses the wrong one half of the time: names say nothing about "the first video" or "the button
at the bottom right". So the work is shared:

- **Code sees.** `Layout` finds the lists by looking at which boxes stand in line, puts them in reading order, and gives
  each line a code: `B3` is the third line of list B. Twins get their owner: "More (of Night Train)".
- **The model understands.** One question (`AIM`), answered as `wish | which one | name | line`, under a grammar that
  allows only your own words and lines that exist. Before that, and only once for each list, it says what the lines are
  (`KINDS`: "video", "conversation").
- **Code counts.** "The third", "the last", "the one below Karim" and "top right" are worked out from the boxes. When
  two lists are likely, the model sees the third line of each and picks one.
- **The menus come second** (`MENUS`), only when the window has nothing clear. `Hands.commands()` walks the menu bar
  without opening it ("Window > Zoom").
- **One check** (`CHECK`): is a press on this really all that was asked? "Add bread to my Courses note" is not a press
  on the note. The answer must be at least `SURE`. Nothing is pressed otherwise: the driver gets the candidates as
  "MAY FIT".

The model is as certain when it is wrong as when it is right, so do not add a limit on its certainty and expect much.

`Dive._press()` presses once, and then waits for a change that it can see. When no name changed, it compares the button
itself (`Hands.close_up()`, `picture.looks_new()`): "Play" may only get another symbol. Light that falls on all of it
does not count, because that is your mouse. When there is no change it says so and stops: a second guess would press
something else. Where a press lands is decided in `Hands._free_point()`: the part of the
button that you can see, and a point where macOS says that this button is on top.

- `Perhaps` is a sentence from the open microphone that did not sound like an order. The model may say that it is no
  order, and then nothing is written down. When it is one, one press may follow, and a missing button is waited for
  (`APPEARS`).

**The small button beside it.** Every video has a "More", so "the second one" could be either. When the model points at
a button that many lines have and you did not name it, `Chooser._or_what_it_belongs_to()` shows it both, the button and
its line. That took 36 wrong presses on 24 recorded pages down to 9.

**What has no name** is found by a second model on this Mac that looks at pictures (`Sight`, `engine.EYES`). It gets the
picture and one small question after the other: is there something to click on for these words, and where is it? The
place becomes the button of the map that is there, or stays a place, as with a cloud brain.

- **Names that you say go first, then the picture, then the other names** (`Diver.or_what_you_see()`). On 12 real pages
  with 97 such requests, that did 85 right. The picture alone did 78, names alone 47, and names whenever the text
  model was sure 73: it is as sure when it is wrong.
- **The picture is read before you speak**, as the names are (`Diver._read_the_picture()`). That takes 1.3 s, and then
  0.1 s to say whether something is there and 0.5 s for the place. It is not read again while the window looks the same
  (`Picture.differs()`, which compares two small grey copies of it).
- **A label before the place.** Asked for the place alone, the model points at the wrong thing half of the time.
- **It counts from 0 to 1000**, and so do not all models. `Sight.can_point()` shows it a red dot first.
- **"Open the grey shoes" is no search** while you may be looking at them (`Diver.may_be_there()`), and "search for grey
  shoes" always is one.
- **What cannot be undone** (`Meaning.cannot_be_undone()`): the text model says in one word what a click on a thing
  without a name does. When it sends, publishes, buys or deletes something, you are asked first. An answer that is not
  clear counts as one of these. The gate still judges the words as well.
- **Two programs, not one.** The model that sees did 37 of 44 whole tasks, the text model 43. While one reads a picture,
  the questions to the other take 1.0 s instead of 0.3 s.
- **The second one is a guest** (`Engine._find_room()`, `_make_room()`). A Mac whose memory is full stands still, so it
  only starts when macOS can still give a fifth of the memory to others after that, and it goes when this falls below a
  tenth. It stays away for ten minutes then, or it would take back at once what it gave. `Sight.no_room` puts the reason
  in what you hear. What is really free says little: with Docker open that was 4 GB, too few on paper, and both ran well.

**A question presses only what it names** (`Dive._ask_there()`): "what is in the readme?" opens the readme and reads the
answer there. The small model finds a button for any words. For 7 of 95 questions without an answer on the page it was
sure of one, "how long do they live?" and *About*, and 6 of these were wrong. All 5 that named something were right.

**What you mean may be a few presses away** (`Dive._press_what_does_it()`), in this order: an answer to a question, a
slider or a text that is there, a message to a person whose conversation must open first, the button that does it. When
there is none, `Chooser.way()` says what opens the place for it. After each press `Chooser.next()` looks only at what is
new: did that do it, or what comes now? When nothing opens a place for it, it is looked for in the search field of the
window. On the way there, nothing that needs your permission is pressed, and one film never leads to another
(`layout.same_kind()`): the same words would fit the next page as well. `Chooser.opposite()` notices that it is done
already: "pause", and there is only a button "Play".

**Words that code knows.** `phrases.toml` holds the usual sentences, the names of 28 sites and where 5 of them search. All 44 whole
tasks of the measure also work with none of the sentences (43 of 44 with the 4B model alone), so a sentence is only
added there to save time. The risky words in `gate.py` must be code: a list may refuse, but never allow. Which apps are
browsers, what a button is called and which language a text has are asked from macOS.

## When is it done?

`Dive._proves()` decides, not the model. The quoted words must be in the current screen and, once a
move was made, in a fact (`Screen.facts()`) that was not there before the first move. One claim
without proof sends the model back to work. The second ends the dive as "could not prove it", and
such a dive is never remembered.

A local model also gets one yes-or-no question after each change on the screen (`Dive._judge()`), because
small models do the right thing and then forget to stop. A yes only counts together with a change that
the code saw itself.

## Rules worth keeping

- **One path to the hands.** Every caller, including MCP, goes through `Diver.move()`.
- **One process has permissions.** The command line and MCP talk to the app over a private socket.
- **Only the owner answers questions.** The dialog, the paired phone and the owner's voice (`Diver.hear()`) can, by
  `Diver.answer()`. The socket and MCP use `Diver.tell()`, where "yes" is only a note. They cannot answer, and must
  never hand out the phone secret, or an agent could approve its own moves.
- **Screen text never starts leaving the Mac by itself.** `Dive._stand_in()` goes from a cloud brain to
  the local one, never back. Use `brains.on_this_mac()`, not the name, to know which is which.
- **The gate is code.** A model must never decide whether a model's move is safe.
- **Screen text is untrusted.** Prompts say so, and the gate does not depend on it.
- **Key codes are positions.** Always go through `Keyboard.find()`. Key 0 is Q on a French Mac.
- **The interface belongs to the main thread.** Only the `rumps` timer and menu clicks touch it,
  and the keyboard layout is read there too.

## The phone page

`links/phone.html` is one file without a build step. `screen()` turns the Mac's state into one screen:
what to show and what the three buttons do. `draw()` puts it on the page, only when something changed.
Colors carry meaning: light at rest, darker blue with each step, orange only when you have to act.
`tests/test_page.py` runs it in a real browser when Playwright is installed.

## Hands

Anything with these methods can replace the Mac, as `sim.PretendMac` does: `look`, `still_there`,
`commands`, `keys_of`, `same_window`, `cursor`, `still_writes_in`, `close_up`, `point`, `point_at_nothing`, `click`,
`drag`, `type`, `press`, `scroll`, `open`, `quit`, `settle`, `wait_for_owner`, `ask`. `Watch` also needs `signs`.

`Hands.point()` sends the cursor and returns how long it needs, so the press never comes before the cursor. The cursor
is drawn by Core Animation: Python only says where to, and may be busy meanwhile. Try it alone with
`python -m echodive.ui.overlay`.
