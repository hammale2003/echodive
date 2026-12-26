# Changelog

## 0.16.0

- New: a first version for Windows. You write your orders in a small bar at the bottom of the screen, and it does them in
  the window in front. No voice yet. [What works, and what was tested](docs/windows.md).
- Fixed: after it closed a window for you, the small model could go on, and press or write something in the window behind
  it. That one is left alone now.
- Fixed: a text that was added after a correction landed behind the corrected words, in the middle of the text. Now it
  goes on where you were writing, also above a signature (on a Mac). When you put the cursor somewhere else meanwhile,
  it goes there.
- Changed: a new README with a logo and an animation, and a [guide](docs/guide.md) with all the details.

## 0.15.1

- Fixed: "pause the video" could answer "The video is paused." while it went on playing. A web page often draws its
  buttons again. When that happened just before the press, nothing was pressed, and the note about it sounded as if it had
  worked. Claude believed it each time. Now the new button is found and pressed at once: 6 of 6 with the real Claude,
  before 2 of 6. When there is no such button any more, Claude hears that nothing was pressed, and "done" is not accepted
  the first time.
- Fixed: "pause" for a video that stands still already could start it again. Now it says that it is paused already: 16 of
  16, before 11 of 16.
- Fixed: a press that failed could not be tried a second time. It was refused as if it had been done.
- Changed: the journal also keeps the moves that did not work, and why, without what you wrote. The window with the log
  tells a single order once, and a search as "Open YouTube" and not only "Open".

## 0.15.0

- New: it explains. Say "explain this bill to me", "why is there an error?" or "what am I looking at?". It talks like a
  friend beside you, one short sentence after the other, and its cursor goes to each thing while it talks about it. It
  presses nothing, so practice mode does it too. Before, you got one long sentence and no cursor.
- New: "this" is what is under your mouse, or the words that you marked. "What does this button do?" was answered with
  "which button do you mean?".
- New: "show me how to do it, I want to do it myself". It shows one step, waits until you did it, and shows the next one.
  This needs Claude or another big model. The model on your Mac shows the first step.
- New: it works without internet as well. The model on your Mac begins to explain after about 0.6 s. It knows that you want
  something explained in 37 of 40 such sentences, before 20, and still takes no talk for an order.
- New: a guardian. While your voice is on, the model on your Mac reads the window in front and warns you when somebody
  tries to trick you: a parcel that costs 1.99 €, a "new number" of your child, a page that only looks like your bank. It
  saw 51 of 55 invented tricks, and raised no alarm in 169 normal windows, 51 of them real web pages. What it reads never
  goes to a cloud. Untick "Warn me of tricks and fake messages" in the settings to send it away.
- Fixed: when several questions went to Claude Code at the same moment, one of them could fail.

## 0.14.3

- Changed: no more frame around a button, and no colored box on the title of a menu. The cursor and the name of the
  button say enough. A press is a small light that spreads from the tip of the cursor and goes. While Echodive waits for
  your yes, the cursor has a soft orange glow.

## 0.14.2

- Fixed: "close WhatsApp" could quit another app. WhatsApp closes its window at once, but its program goes on for 20
  seconds. Echodive took it for open, tried again, and quit the app behind it. Now an app has quit when its windows are
  gone: 1 to 2 s, before 33. And cmd+q or a Quit command never quits another app than the one you named.
- Fixed: with only the model on your Mac, "close WhatsApp" pressed something in the window in front when WhatsApp was
  behind it. Now the model is asked whether the app that you name has to end. It says so for 62 of 65 sentences in 14
  languages, and for none of 112 others, such as "close the chat in WhatsApp".
- Changed: when an app asks something before it quits, such as to save a letter, you hear it after 1 second, before 5.

## 0.14.1

- Changed: it only asks before what nobody can undo: to send, publish, pay, delete, leave a group, or agree to something
  in your name. Of 76 harmless presses with names such as "OK", "Confirm" or "Install", 73 asked before, and 5 do now.
- Changed: to quit an app needs no question. "Quit WhatsApp" is done at once, as its own menu does it, so the app still
  asks you about what is not saved. Before, "Force Quit" could be pressed for it. "Restart" and "Shut Down" still ask.
- New: it knows what a button does in any language. The model on your Mac reads its name, in 0.04 s. So "Senden",
  "Comprar ahora" and "حذف" ask first. Of 145 presses that must ask, 143 do now, before 70.
- Changed: the question comes on a small card at the top of the screen, no longer in a grey window. Your app stays in
  front.
- Changed: "yes", "okay" or "vas-y" is enough to allow. Before, you had to say more, such as "yes, send it".
- New: after a press it also looks at the button itself. So it sees that a voice message plays. Before, it said "I see
  no change" and pressed something else.
- Fixed: after "Teach by showing", chosen by mistake, your orders went nowhere. Now an order ends a lesson that is still
  empty. When it has steps already, you hear how to finish it.
- Fixed: "quit", "exit" and "pause" were often written down as "quite", "exist" and "pose". Spoken with a French accent,
  31 of 52 are right now, before 20. With an English voice, 50 of 52, before 45.

## 0.14.0

- Changed: no more "Echodive" before each order while a video or music plays. Click the round button and talk. Of 44
  whole tasks said over a video, the 4B model does 43 now, before 3. Your words appear on the screen as in a quiet room.
  A video can say something that sounds like an order, so switch your voice off while you only watch.
- Changed: the name is still needed in a call, because you talk to other people there. A call is an app that plays sound
  and listens at the same time. One that only listens, to write down what you say for example, no longer counts.
- Fixed: "play", "unmute" and "passe la pub" were not taken for orders.
- New: it also sees without internet. With a second model that looks at pictures beside it (Qwen3-VL 4B, two files, 3 GB),
  the model on your Mac presses what macOS has no name for: "the video with the black puppy", "the paper plane", "the
  green square". On 12 real web pages it does 86 of 97 such things right, before 50. From your last word to the
  press: 0.9 s. Nothing leaves your Mac, and nothing is downloaded by itself: docs/brains.md says how to add it.
- This second model takes 4 GB of memory while it runs. It only starts when enough stays for your other programs, and it
  stops by itself when memory gets short. The names still work then, and you hear why something was not found.
- Changed: the 4B text model takes 5 GB of memory while it runs, before 8, with the same answers and the same speed.
- New: it answers what only the picture shows, "what colour is the scarf?". Of 30 questions about 8 real pages, 29 were
  answered right, and for 8 whose answer is not there, nothing was made up.
- New: "open the grey shoes" while you look at them opens them. Before, it searched for them. "Search for grey shoes" is
  still a search.
- New: what a click on something without a name does is asked before it. When it sends, publishes, buys or deletes
  something, you are asked first: 43 of 44 were noticed, and 51 of 52 harmless ones were left alone.
- Fixed: when what you name was not there, the small model sometimes pressed a text somewhere, or the button that closes
  the window. It now says that it does not see it.
- Fixed: a question whose answer is not in the window sometimes pressed something or wrote into a text. It now changes
  nothing, and you hear that the answer is not there. Of 95 questions about 10 real pages, 6 pressed something wrong
  before, and none does now.
- New: a question that names something opens it and reads the answer there: "what does the history say?"
- Fixed: "the three dots" or "la dernière ligne" was taken for a question by the small model. Of 44 new sentences like
  that, 4 are now, before 14. No real question was lost.
- `echodive models` says which file looks at your windows, and `echodive check` lets it find a red dot. `eyes = ""` in the
  settings file switches it off.
- The 4B text model alone still does 43 of 44 whole tasks, and all 28 work with Claude.

## 0.13.0

- New: it sees. A brain that can look at pictures (Claude, Codex, most services) gets a picture of the window in front
  with each order, and the names of everything in it, both with the same places. So it can press, drag to, or show what
  macOS has no name for. macOS asks you first: Screen & System Audio Recording. The picture costs no time: Claude's first
  move takes 0.86 to 1.08 s with it, 0.89 to 1.05 s without.
- New: sliders. "Go to minute nine", "two minutes further", "sound to forty". It moves the slider, and then reads where
  it really is. On a real YouTube page: 1.4 s with the model on your Mac, 2.2 s with Claude.
- New: write and correct by voice. "Write to ann@example.com that I am late", then "change Monday to Tuesday", "add that
  Tom comes too", "make it shorter". Only those words change, the rest of the text and its empty lines stay. With the 4B
  model alone, 40 of 40 corrections in short texts were right, in 0.8 to 1.6 s.
- New: it answers, out loud. "What does this mail say?", "who made this video?" It reads all of the page, also what is
  scrolled away, and says the answer in its language with a voice of macOS. Talk louder than it does and it is quiet, or
  press Esc once. **It is on for answers and for its own questions.** Settings > Say out loud changes that.
- New: "where is…" moves the cursor there and presses nothing.
- Changed: no more lists of words in the code. The usual sentences and a few sites stand in one file, `phrases.toml`,
  only to save time: without any of these sentences, the 4B model alone does 43 of 44 whole tasks. What you say often
  and the sites that you use are added by themselves. Which apps are browsers is asked from macOS.
- New: the model on your Mac goes a few presses far. It opens the page of the settings where the switch is, the
  conversation before it writes to somebody, a new note when none is open, and looks in the search field of the window
  for what it does not see. On the way there it never presses anything that needs your permission.
- Fixed: "open the first video" was nearly always wrong on real YouTube pages with the 4B model (0 to 5 of 33), because
  the page describes its videos in five different ways. Echodive now finds the videos by where their links lead: 59 of
  69 on 12 recorded pages. On 6 other real sites, 38 of 43 orders are right.
- Fixed: on a page where a video is open, "the second video on the right" pressed the small "More actions" beside it
  instead of the video. On 24 recorded pages with the 4B model, 174 of 184 orders are right now, before 146. And after
  one video was opened, it never goes on to open another one.
- Fixed: Claude marks a key that sends something, "press return !". That was read as a key that does not exist, so a
  chat message was written and never sent. It now asks you, and then sends it.
- New: a cloud brain can open a page of the settings directly, "open the sound settings".
- Fixed: "pause" while the video was already paused started it again. It now says that it looks done already.
- Fixed: a noise was written down as words ("you", "Ah, ah, ah"): 119 of 120 noises before, 14 of 120 now, and no right
  sentence is lost. What Whisper only guesses is thrown away, so you do not wait for a slow second reading either.
- Fixed: on macOS 27, no words could be read in windows that have no names.
- Fixed: an address that nobody gave is refused. Small models like to make one up.
- Fixed: a click on a line of a list now presses the link in it, not the empty space beside it.
- `echodive check` also tests the picture of the window and the reading of words in it.

## 0.12.0

- Changed: with Claude Code or another brain in the cloud, that brain decides from the first word on. Until now, a small
  model on your Mac chose the button, and Claude only got what it was unsure about. But it is never unsure, also when it
  is wrong. On the same 128 sentences, in windows that neither had seen: Claude Sonnet finds 93 of 96 things and presses
  1 wrong one, the 4B model finds 65 and presses 17 wrong ones. 24 of 24 whole tasks work on the pretend Mac.
- New: Claude sees the order and the place of everything, and the commands of the menus. It gets your own words, and
  what you asked just before, so "it is not expanded" and "no, the other one" make sense.
- New: it starts to answer while you make a pause. From your last word to the press: usually 1.1 s, 0.7 to 2.4 s (10
  spoken orders, synthetic voices, pretend windows, all 10 right). The 4B model takes 0.5 s and is wrong more often.
  The exact name of a button ("Video call") needs no model.
- Fixed: "search for Ann" pressed Search, wrote nothing and said "Done". It now writes the words and presses Return,
  which no longer asks you first in the search field of a mail or chat app. A new search takes the place of the last
  one.
- Fixed: "expand the window". The green button had the name of its help text. A window that changes its size now counts
  as a change, and when nothing changed, Claude tries another way.
- Fixed: opening WhatsApp took 5 s, because its name begins with a mark that nobody sees. Mail too, when it had no
  window.
- Fixed: the first order to Claude was slow, because it was kept ready with the wrong instructions. Two are ready now.
- Fixed: orders such as "coupe mon micro" were ignored when the small model heard no order in them (8 of 144). What
  begins like an order now goes to Claude, which decides. The rest of what you say near the Mac still stays on the
  Mac.
- Changed: with a brain in the cloud, the names of menu commands go there too. Long lists of files and pages, and the
  titles of your other windows, stay here as far as code can tell them from commands. See SECURITY.md for all that is
  sent.
- Fixed: a video that said "search for…" opened a search, without the name and without asking a model.
- Fixed: "stop" is heard while a brain in the cloud is silent. When Claude Code or a service gives no sign of life for
  15 s, your own model takes over. Codex and your own commands show nothing before they are done, so they get 2 minutes.
- Fixed: the same order given twice is done twice, also when you say it again during the first.
- Fixed: a second address in "To" is added to the first, and a longer text goes on behind what is there. What is in
  another field of one line is replaced, as before: "set the amount to 50".
- Fixed: what people say near the Mac no longer ends the order that is under way. When the second half of your sentence
  does not sound like an order, you are told that it was not done.
- Fixed: while the model on your Mac is loading, nothing goes to the cloud without "Echodive" before it.
- Fixed: "Shut down", "log out", "close all" and "block person" ask first. An
  approval notices a change anywhere in a long text, and typed text no longer gets into the journal when a move fails.
- Changed: a cloud brain looks each time, instead of repeating the steps of an old dive. What you taught is still
  repeated.
- Changed: an empty `model` in the settings means the one that Echodive chooses. For Claude Code that is Sonnet.

## 0.11.0

- Fixed: it pressed the wrong thing, again and again. It now sees the window the way you do: lists with their first and
  last line, columns, buttons, and where they are. The model on your Mac says what you mean, code does the counting, and
  a second small question checks the choice. When nothing fits, it says so and presses nothing.
- Measured with the Qwen 4B model, on pretend windows with names as in real apps. In windows that were used while
  building it, 71 of 75 things are found, 32 before, and wrong presses went from 35 to 2 in 91 sentences. In windows
  that it never saw, 65 of 96 are found, 27 before, and wrong presses went from 49 to 17 in 128 sentences (counted
  just before the last small changes). So it is much better, and not always right.
- Fixed: a button is pressed once, and then the window is looked at. When nothing changed, you hear that, instead of a
  second press.
- New: a new cursor. It flies along a curve to the button, frames it, shows its name, and the press comes when its tip
  is there. It shows your voice while you talk, and its color says if it worked. A command is shown under its menu.
- New: it starts before you are done. The window is read as soon as it changes, and what you want is searched while you
  talk, also while a video plays. From your last word to the right press: usually 0.5 s, 1.1 s at first with the new
  way of choosing (9 spoken orders, 3 times, synthetic voices, pretend windows). When the cursor could not leave early,
  its flight of 0.1 to 0.35 s comes on top.
- Changed: the microphone and the slow jobs have a thread each, so an order that you give during the work is not lost.
- Fixed: "reply" and "write" alone are the names of buttons, no longer the start of a text.
- Fixed: when your model was not ready yet, a sentence that it could not judge stayed misjudged.
- Kept: risky buttons still ask first, and what is not an order is not written down.

## 0.10.0

- Changed: what you say is understood by the model on your Mac, no longer by lists of words. It answers three small
  questions, each in about 0.05 to 0.15 s: is this for the Mac, what does it mean for the question on the screen, and
  which steps are in it.
- New: any answer to the question window counts: "send the email", "click on it", "oui, tu peux y aller", "not that
  address". 163 of 173 answers are understood, 71 before. None was allowed by mistake, 3 before.
- New: orders without a known verb, such as "I would like to see my downloads", are done like any other. In 134
  sentences, 66 of 69 orders and 64 of 65 sentences for somebody else are told apart.
- New: with Claude Code or another brain in the cloud, the local model listens too. So "expand the window" and other
  menu commands now work with them. What is not an order, and the menus, still stay on your Mac.
- New: bigger models are told never to send, delete, buy or post what you did not ask for. Claude tried to press Send
  after "write an email".
- Kept in code: *stop*, the risky buttons, password apps and terminals. A "no" stays a no, whatever the model says.

## 0.9.1

- New: a round button on your screen. Click it once and talk, one order after the other, without any key. Click it
  again to switch your voice off. It is orange while it listens, and you can drag it to another place.
- Changed: your voice stays on until you switch it off. Before, it went off after 15 minutes without an order. It
  still goes off when you lock the Mac.
- Fixed: "write buy some milk" was heard as "right buy some milk" and did nothing. In 20 short sentences, 19 now start
  with the right words, 14 before (two synthetic voices).
- Fixed: when one sentence went wrong, or was not an order, the next one that you had already said was lost with it. Now
  every sentence is a request of its own. Before, "skip the ads" over a talking video could be lost this way.
- Fixed: when the microphone is unplugged, Echodive says so instead of looking as if it listens.

## 0.9.0

- New: any button of the window and any command of the menus can be asked for in your own words: "expand the window",
  "close the window", "do full screen", "put the window on the left". macOS gives the names, in the language of the
  app, and the local model picks the one that does it. 106 of 112 sentences right, in 0.35 s (Qwen 4B, English and
  French, names of real apps). "Zoom" and "expand" are still mixed up at times.
- New: a cursor moves to each button before it is pressed. It is drawn by Echodive: your own pointer stays yours.
- New: double-click, right-click and drag, by name: "double-click on Invoice.pdf". Dragging always asks first.
- New: with the open microphone, a sentence without a known verb goes to the local model, which decides if it is an
  order. Talk that is not an order is not written down. A cloud brain never gets such sentences, nor the menus.
- Changed: the fixed lists of video buttons and of ways to say "skip the ads" are gone. The same general way does it,
  and waits up to 15 seconds for a button that is not there yet.
- Fixed: "open Hugging Face", or another site that is in no list, no longer needs an exact address.


## 0.8.1

- New: "skip the ads", "pause the video", "play", "mute", "next video" and "full screen" press the buttons of the video
  player, in English and French, without a model. The Skip button is waited for, up to 15 seconds.
- New: these orders need no "Echodive" first, even while the advert talks.
- New: while a video plays, only a voice that is clearly louder than it counts. Before, a sentence did not end until
  the video paused. With another voice at a quarter of the loudness of yours, 3 orders of 3 are done, and at half of it
  2 of 3. At the same loudness none is (recorded voices, pretend Mac).
- New: holding Ctrl+Option mutes the Mac until you let go, so a video no longer covers your voice. Not in a call.
- Fixed: an order without "Echodive" in a loud room was ignored in silence. Now it says what is missing.
- Fixed: a search was announced as "Opened: for cats".

## 0.8.0

- New: talk in real time. Tap Ctrl+Option twice and the microphone stays on: your words appear while you say them, and
  each step is done while you say the next one. "Open Chrome and then YouTube, search for cats": Chrome opens 0.8 s
  before the end of the sentence, YouTube 0.6 s before, and the search 0.5 s after it (recorded voice, pretend Mac).
- New: orders wait for their turn, so you can already say the next one.
- New: `echodive listen` shows the words and the steps in real time.
- New: Claude Code is started before it is asked, and its answer is read word by word: a first move takes 1 to 2
  seconds instead of 6. It no longer reads your own Claude Code settings, and uses the model "sonnet".
- Fixed: "open Chrome and then YouTube, search for YouTube" lost its way for 26 seconds. A name alone after "open"
  now means open it too, and a site that is open is not opened again.
- Fixed: after opening an app, Echodive waited a fixed second. Now it goes on when the app is there.
- Fixed: after you let go of the talk keys, your order waited for one second.

## 0.7.0

- New: talk to it in several steps, such as "open Notes, create a note, then write buy some milk". Each step
  is done and checked before the next one. Eight such requests: 2 worked before, 8 now (Qwen 4B, pretend Mac).
- New: well-known sites open by their name, in the browser in front: "open Chrome and then open YouTube". A search
  on YouTube, Google, Google Maps or Wikipedia goes straight to the results.
- New: "pick the first video that talks about bees" searches for bees, waits for the page and opens the first video.
  Code finds it by its address, so ads and channels are skipped. "The second video" and "the first result" work too.
- New: a later order such as "search for cats" stays on the site in front.
- New: answer its questions with your voice, "yes" or "no".
- New: when it is not sure that a step worked, it asks before going on.
- New: apps are found by their name in your language, or said a little wrong: "Calendrier", "note", "teams".
- New: what you name on the screen is clicked, and what you dictate is written, without waiting for a model.
- New: `echodive listen` shows what it hears and touches nothing.
- Fixed: the noise of a fan was understood as "Thank you" and became a request.
- Fixed: nothing told you that voice exists, that it is not installed, that Echodive is off, or that the
  microphone is blocked. Now the menu and the messages do.
- Fixed: switching the microphone off could freeze everything, so your words were lost. It now runs in a small
  program of its own, which can always be ended.
- Fixed: the first sentence no longer waits for the speech model.
- Fixed: a button that did its work, such as "Add to cart", is not pressed again.
- Fixed: asking for the same thing a second time could repeat its last button.
- Fixed: closing one Echodive program no longer breaks another one that used the same model.

## 0.6.0

- Fixed: without an open model server, nothing worked. Echodive now finds a model file on your Mac and
  starts it by itself, ready before your first request.
- Fixed: a small model could send the same message again and again. After each button it now looks
  before going on, refuses the same move on the same screen, and is asked if the goal is reached.
- New: DeepSeek, GLM, Qwen (Alibaba) and OpenRouter are ready to use. Choose one in the menu and paste
  your key. The old DeepSeek example named a model that no longer exists.
- New: `echodive use NAME [MODEL]`, and a menu to choose the local model. Your choice is remembered.
- New: when a cloud brain fails, your local model takes over, and the result says so.
- Clear messages when Claude Code or Codex is signed out or has reached its limit.
- Results stay visible at the top of the screen, even when macOS hides notifications.
- "Open the Calendar app" and "ouvre l'application Calendar" open it at once.
- The map shows which row is selected.
- `bench` has 24 screens instead of 10, and 8 whole tasks.

## 0.5.1

- Names the permission as your macOS does. Apple renamed it in macOS 27.0 and again in 27.3.

## 0.5.0

- New design: the phone is a dive computer. It shows every step, gets darker as the dive goes on, and
  turns orange when it needs you.
- Risky moves are allowed by holding the button, not by a tap.
- Lessons and past dives are browsed with Back and Next. Tap a word to change it.
- Letting go of a button can no longer press the one that took its place.
- New logo, menu bar icons and colors to match. The Saira typeface is included, so it works offline.

## 0.4.0

- New: teach by showing. Do a task once, describe it in a sentence, and ask for it with other words.
- New: "done" needs proof from the screen, checked in code.
- Approvals stop counting when the text changes while you decide.
- Clicks the app does not confirm are checked, never repeated blindly. Covered buttons are not clicked.
- The map shows whether checkboxes are on or off.
- New look: logo, menu bar icons, a shorter menu, and a calmer phone page.

## 0.3.0

- New name: Echodive. It was called MouradDive before.
- New: your phone as a remote, with approvals, by scanning a code. No app to install.
- New: muscle memory. Requests that worked before run their known steps without the model.
- New: it opens the app while you are still talking, and "stop" or "arrête" stops it.
- New: a status pill at the top of the screen, and spoken results if you want them.
- Questions show what was written, and Esc Esc now closes them.
- "Open the last mail" is no longer mistaken for an app name.

## 0.2.0

- Shortcuts follow your keyboard layout. On AZERTY, 0.1 could send cmd+q instead of cmd+a.
- A button is no longer pressed twice when an app answers late.
- "Done" only counts after a fresh look at the screen.
- New: `check`, `demo`, `bench`, `history`, `models` and `key` commands.
- New: notes during a dive, a ring around the target, OCR, tips per app, a journal.
- New: per-screen grammar for llama.cpp, Unsloth detection, your own command as a brain.
- New shortcuts made of modifier keys only, so they never type into your app.
- Code split into core, brains, mac, links and ui.

## 0.1.0

- First version.
