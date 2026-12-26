# Security

Echodive can click and type on your Mac. Treat it like a person sitting at your desk.

**What protects you**

- It is off until you switch it on, and starts in practice mode.
- `core/gate.py` checks every move in code, for every brain and MCP client.
- What nobody can undo asks first: to send, publish, pay, delete, leave a group, or agree to something in your name. A
  list of English and French words always counts. A name in another language is read by the model on this Mac, and that
  can only add a question. A name that says nothing, such as "OK", is judged by what you said.
- To quit an app, close windows or log out of a page does not ask, because you can open them again. The app is asked to
  end, as its own menu does it, so it still asks you about what is not saved. To force it, and to log out of the Mac,
  restart it or shut it down, does ask.
- Esc Esc stops it. No answer to a question means no, after 60 seconds. The card with the question does not take a click
  in its first 0.4 seconds, because that one was meant for something else.
- Claude Code and Codex, used as brains, run without tools or in a read-only sandbox.
- The socket in `~/.echodive` can only be opened by your user account.

- An approval covers one move in one state. Echodive looks again after your answer, and refuses when
  the app or the text in its fields changed. It also refuses when another window covers the button.
- A lesson is recorded only between the two menu clicks. It keeps names of buttons and, with your
  agreement, words you typed. It reads fields, never single keys, and skips password fields and apps.

- The microphone is on while you hold Ctrl+Option, or after you clicked the round button. That is never on by itself.
  The button is then blue, and "Listening" stands at the top of the screen. It stays on until you click again, say
  "stop listening", switch Echodive off or lock the Mac.
  The sound is turned into text on this Mac and is never saved.
- With the open microphone, the model on this Mac decides if a sentence is an order, also when a cloud brain does the
  work. Only orders go to that brain, and short sentences that begin like one ("click", "mets"). The model can be wrong:
  it took 4 of 89 sentences for other people as an order, and those would go there. The brain in the cloud then has to
  say once more whether it is for the Mac. What was not an order is not written down.
- With Claude Code, or a service, your words may leave **before your sentence is complete**: when you make a pause,
  what you said so far goes there with the window, if it sounds like an order. That happens at most three times in a
  sentence. So "Call Doctor Weber", a pause, "she told Lea that…" sends the first three words.
- While the model on this Mac is still loading, or when it fails, only what comes after "Echodive" goes to the cloud,
  and apps and sites are still opened. Without any model on this Mac, a short list of verbs
  in `phrases.toml` decides instead. Then each sentence that begins like an order goes to the cloud, also "Take
  your coat, we go to see…". Echodive tells you so when it starts.
- **A video can say something that sounds like an order.** While another app plays sound, only a voice that is clearly
  louder counts, and the model on this Mac decides if it is an order. Of 132 sentences of videos that are hard to tell
  from orders, it refused 87. One that it takes for yours is done like yours, and goes to your brain in the cloud. So
  switch your voice off while you only watch.
- In a call, orders must start with "Echodive". Only "stop" works without it. A call is an app that plays sound and
  listens at the same time, as macOS tells it, or FaceTime.
- The model on this Mac decides what an answer to a question means. A bare "yes" does not allow anything, and neither
  does an answer that is not clear. Code makes sure that "no" and "stop" always work.
- While your voice is on, the window in front is read again whenever it changes, and the model on this Mac reads it
  too. When your own model does the work and another one here looks at pictures, that one gets a picture of the window
  each time. All of this stays in memory and is not saved. It is sent only together with an order, to the brain that you
  chose.
  Password apps are never read, not even the title of their window.
- **The guardian** reads that window as well, and warns you of tricks. Only the model on this Mac does this. Without one
  there is no guardian. It cannot press anything, and what a window says to it can at most lead to a wrong warning or to
  none.
- **What a brain in the cloud gets** with each order: the text of the window in front, a picture of it, the name of what
  is under your mouse, the words that you marked, the names of its menu commands, your last three requests of the past five minutes with their results (not those that you gave to your
  own model), your tips and what you wrote in `~/.echodive/me.md`, and in a task with several moves, what was typed so
  far and your notes. Of the text in the field that you use it gets up to 4,000 characters, because it cannot correct
  what it does not see. When it asks to read the window, to sum up a mail for example, it gets all the text of that
  window, up to 12,000 characters, also what is scrolled away.
- **The picture** shows one app: its window in front, with the menu or list that it opened. The rest of your screen is
  not on it. Password fields are painted black, and a password app is never photographed. macOS asks you first (Screen
  & System Audio Recording), and `see = false`, or the menu, switches it off. It is never written to a file, except for
  the moment that a command of macOS needs one when nothing else works, and it is forgotten after the answer. With your
  own model the picture stays on this Mac: it goes to a program that Echodive starts, and that only listens here. A brain
  that cannot look at pictures never gets one: then the words are read from it on this Mac.
- **What it says out loud** is made by a voice of macOS on this Mac. Others in the room hear it, so it only says answers
  and its own questions, unless you choose more, or never (**Settings > Say out loud**). It says nothing while another
  app uses the microphone. What the microphone hears of its own voice is not taken for an order.
- After a press that changes no name in the window, it compares two small pictures of the button, to see if something
  happened. They never leave this Mac, and `see = false` switches that off.
- An address that you did not say and that the window does not show is refused the first time. A small model never gets
  it through. A big one can insist, because it may have read it in the picture. The question before sending shows it.
- A brain in the cloud marks a press that sends, pays, publishes or deletes something. That can only add a question,
  never take one away: the gate asks for the risky names whatever the brain says.
- `~/.echodive/habits.jsonl` keeps your ways of saying the usual sentences ("balance-moi Safari") and the names and
  addresses of sites that you opened by name, at most 300. It holds nothing that you wrote. Delete it to forget them.
- Names in a menu that are no commands stay on this Mac, as far as code can tell: a list inside a menu with more than 20
  entries, a part of a menu with more than 12 entries without shortcuts, and the part that lists your windows. A short
  list, such as five bookmarks or eight recent files, cannot be told from commands and does go there.
- In a mail or chat app, Return asks first, because it may send. Only the first Return after writing into a search field
  does not, and only while macOS says that the keys still go to that field.
- While you talk, the cursor of Echodive may already fly to a button. Nothing is pressed before that step is complete:
  in "click on New Message and then write to Ann", New Message may be pressed while you say the rest. Risky buttons ask
  first, as always. Dragging asks when it may delete or send something, as onto the Trash.
- While you hold Ctrl+Option and something plays, your Mac is muted. If Echodive is killed at that very moment, it
  stays muted: press the volume key.

- A model that Echodive starts itself listens on this Mac only and wants a key that changes each time.
  Keys of services are kept in your Keychain.

**On Windows** the same gate checks every move. What is different:

- Windows does not tell what a shortcut does, so one that Echodive does not know asks first.
- It asks before it writes where a program can be started: the window Run, the Start menu, the address of a folder. It
  also asks before it closes a terminal, because Windows does not say what still runs in it.
- Other programs reach it through a port that only this PC can use, and only with the secret in `~/.echodive/link.json`,
  a file in your own folder. Keys of services are kept in the Credential Manager.
- Its bar is never on the pictures that a brain gets.
- There is no voice, no guardian and no phone remote yet, so nothing of what is said about them here applies.

**What does not**

- The gate judges the name of a button, not what it does. Without a model on this Mac, it only knows English and French.
- With the open microphone, anybody in the room can give an order, and so can a video: Echodive cannot tell voices
  apart. A phone call beside your Mac is not noticed. Risky moves still ask you first.
- Talk that is not meant for the Mac can still press a harmless button: the model is right most of the time, not
  always. Switch the open microphone off when you talk with somebody.
- Speech can be misheard. Read the question before you say yes: it shows the exact text and address.
- A web page can try to trick the model with text, also with text in a picture. The gate limits the damage; it cannot
  prevent every wrong but harmless-looking click.
- A press on a place of the picture is judged by what macOS says is there, by the words that can be read there, and by
  the name that the model gives it. A button that is only a drawing, with no words near it, has only that last name.
  With a model on your Mac, one more question asks what the click does, and you are asked first when it sends, publishes,
  buys or deletes something. It noticed 43 of 44 such requests, so it can miss one.
- Any program running under your account can send goals while Echodive is on.
- The permission to control the Mac is given to your terminal, so other programs in it have it too.

**The phone remote**

- Approving takes a hold of about a second, and a tap only counts when the button still does what it
  did when you touched it. A keyboard or screen reader approves with a normal press.

- It listens only while it is on, only on your current network address, with a new 192-bit secret
  each time. Requests are signed with HMAC-SHA256, expire after 30 seconds and work once.
- It is plain HTTP. Somebody on the same network can read the traffic, including your goals and the
  text shown in a question. Somebody who can change the traffic could alter the page itself.
  Use it at home, not in a cafe.
- Whoever sees the QR code while the remote is on can use it.

**Reporting:** please use GitHub's private vulnerability reporting, not a public issue.
