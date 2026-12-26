# Echodive on Windows

**A first version, for people who like to try things.** You write your orders in a small bar, and Echodive does them in
the window in front. There is no voice yet. Programs tested it on Windows machines in the cloud. Nobody has used it on a
PC of their own so far, so [tell how it went](#tell-how-it-went), also when everything works.

## Start it

You need Windows 11 (or a recent Windows 10), Python 3.11 or later, and Git. If one of the last two is missing, run its
line in the Terminal, and open a new Terminal after that:

```powershell
winget install Python.Python.3.12
winget install Git.Git
```

**1. Download it and install it.** Run one line after the other in the Terminal:

```powershell
git clone https://github.com/hammale2003/echodive.git
cd echodive
powershell -ExecutionPolicy Bypass -File install.ps1
```

Everything goes into this folder. To remove Echodive, delete it, and the folder `.echodive` in your home folder.

**2. Choose its brain.** Take one that you have already:

| You have | Run |
|---|---|
| Claude Code or Codex, signed in | `.venv\Scripts\echodive use claude`, or `codex` |
| a key for DeepSeek, GLM, Qwen or OpenRouter | `.venv\Scripts\echodive use deepseek`, then `.venv\Scripts\echodive key deepseek` |
| LM Studio, Ollama or Unsloth with a model | nothing: start its server, and Echodive finds it |
| a model file (`.gguf`) in the folder `models` of your home folder | `winget install llama.cpp` |

**3. Test it.** This writes a few words into one new note in Notepad, and nowhere else:

```powershell
.venv\Scripts\echodive check
```

**4. Start it**, with a double click on `Start Echodive.bat`, or with:

```powershell
.venv\Scripts\echodive app
```

A dark bar appears at the bottom of your screen. The black window behind it has to stay open. Click into the bar, write
an order such as *open Notepad and write hello*, and press Enter. It begins in practice mode: it says what it would do,
and touches nothing. The button in the bar switches to the real thing.

**Esc Esc** stops it at once, and so does the button **Stop**.

**From Claude Code or Codex.** With the bar open, they can use it too. Run one of these in the folder of Echodive:

```powershell
claude mcp add --scope user echodive '--' "$PWD\.venv\Scripts\echodive.exe" mcp
codex mcp add echodive '--' "$PWD\.venv\Scripts\echodive.exe" mcp
```

## What works, and what does not yet

| | On Windows |
|---|---|
| Open apps, web pages and pages of the Settings | yes |
| Press buttons, menus, tabs, rows and links, double-click, right-click, drag, scroll, move a slider | yes |
| Write, correct some words of a text, shortcuts | yes |
| Ask before it sends, pays, deletes or publishes | yes |
| Answer a question about the window | yes, in the bar |
| Every brain, and pictures of the window for those that can see | yes |
| Use it from Claude Code or Codex, as an MCP server | yes |
| Your voice, and its own voice | not yet |
| Its own cursor, the round button, explaining with the cursor | not yet |
| Teach by showing, the phone remote, the guardian | not yet |

## What is different from a Mac

- **It asks more often about shortcuts.** A Mac tells what each shortcut does. Windows does not, so Echodive asks before
  one that it does not know.
- **It asks before it writes where a program can be started:** the window Run, the Start menu, the address of a folder.
  In a terminal it asks before everything, also before it closes one.
- **It cannot touch an app that runs as administrator.** Windows does not allow it, and Echodive says so.
- **Some apps show nothing.** Echodive reads what an app tells to screen readers. Most apps do that well, a few old ones
  and most games do not.

The rest is the same as in [SECURITY.md](../SECURITY.md): what goes to a cloud brain, what it never reads, and what it
keeps.

## What was tested

Programs did all of this in December 2026, on two Windows machines in the cloud: Windows 11 and Windows Server 2025. No
person has used it on a PC yet.

| | Right |
|---|---|
| Read, press, write, correct, drag and scroll in Notepad, Edge, Chrome, Firefox, the Explorer, the Settings and the Calculator, also on a large screen that shows everything at 150 % | 1108 of 1108 checks |
| Write the same 55 letters, with accents, Chinese and a smiley, again and again into six fields of four apps, half of the time while the machine was busy | 560 of 560 texts |
| Orders in the bar, such as *open Notepad and write hello*, with a small model on the machine itself (Qwen3 4B) | 14 of 14 orders, but slowly: see below |
| Claude Code and Codex know Echodive after the lines above | yes |

**Not tried yet:** Windows 10, a Windows in another language than English, two screens, Office, Teams, WhatsApp, and a
local model that looks at pictures. Nobody is signed in to Claude Code or Codex on those machines, so no whole order was
done with them on Windows. On a Mac, Claude did 10 of 10 orders on windows that were copied from there.

**How fast?** Reading a window took a tenth of a second half of the time, and less than 1.4 seconds nine times out of ten.
The rest is the time of the brain. A model on your own PC needs a graphics card. Without one, on a machine with 4
processors, the first order took between two and a half and four and a half minutes, and the next ones between a second
and two and a half minutes.

## Tell how it went

[Write it here](https://github.com/hammale2003/echodive/issues), in a few words. These help most:

1. What `.venv\Scripts\echodive check` prints.
2. The order that you wrote, the app that was in front, and what happened.
3. When Echodive did not find a button, the names that it sees there. With the bar open, run this in a second Terminal,
   and click into that window before the five seconds are over:

```powershell
sleep 5; .venv\Scripts\echodive look
```

This prints all names and texts of that window, so take out what is private before you post it.
