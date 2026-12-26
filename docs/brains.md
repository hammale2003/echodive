# Brains

Choose a brain in **Settings > Driver**, or with `echodive use NAME [MODEL]`. Both write your choice in
`~/.echodive/config.toml`. If you edit that file yourself, restart the app.

| Name | What it needs | Where your screen goes | Looks at pictures |
|---|---|---|---|
| `local` | a model file, or a model server | nowhere | with a second model file, see below |
| `claude`, `codex` | their app, signed in | Anthropic, OpenAI | yes |
| `deepseek`, `glm`, `qwen-cloud`, `openrouter` | a key | that company | when the model can |

`qwen-cloud` is the Qwen that runs at Alibaba. A Qwen on your own Mac is `local`.

**On Windows** all of this is the same, with three differences: you choose with `echodive use`, because there is no
Settings menu yet. A key goes to the Credential Manager. And `winget install llama.cpp` brings the program that runs a
model file. A local model that looks at pictures was not tried there yet.

## Local model

Nothing to set. Echodive first looks for an open server on ports 8080, 1234, 11434, 8000 and 8888. If
there is none, it starts a model itself:

- It looks for `.gguf` files in `~/.echodive/models`, `~/models`, the folders of Hugging Face, LM Studio,
  Unsloth and llama.cpp, and any `models` folder one level inside a hidden folder of your home.
- It prefers a Qwen, then the biggest one that leaves room for your other apps.
- The model listens on this Mac only, with a new key each time, and stops when Echodive quits.
- To choose one: **Settings > Local model**, or `echodive use local gemma`.

To use one fixed server instead:

```toml
[brains.local]
kind  = "openai"
url   = "http://127.0.0.1:8080/v1"
model = "auto"
```

If the server wants a key, run `echodive key local`. It is saved in your Keychain.
llama.cpp works best, because it also accepts the per-screen grammar.

### Let it see

A model that only reads text knows the names that macOS gives. To press a photo, a symbol or a drawing, and to tell you
what is on them, it needs a second model that looks at pictures. Echodive never downloads one by itself. Qwen3-VL 4B is
the one that was measured here: two files, 3 GB together, from Hugging Face.

```bash
mkdir -p ~/.echodive/models/Qwen3-VL-4B-Instruct
```

```bash
cd ~/.echodive/models/Qwen3-VL-4B-Instruct && for f in Qwen3VL-4B-Instruct-Q4_K_M.gguf mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf; do curl -fL -O https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF/resolve/main/$f; done
```

Restart the app. `echodive models` shows it as *looks at your windows*, and `echodive check` lets it find a red dot.

- **It works beside your text model**, in a program of its own, and only when there is something to look at. The text
  model stays the one that understands your words: it did 43 of 44 whole tasks, Qwen3-VL alone 37. When Qwen3-VL is the
  only model on your Mac, it does both.
- **Memory:** while they run, the text model takes about 5 GB and the one that sees 4 GB more. The second one is a
  guest: it only starts when macOS can still give 20 % of the memory to your other programs after that, and it stops
  when this falls below 10 %. Echodive then works with the names, says so when it does not find something, and tries
  again later. Something big like Docker may be in its way. A file that is bigger than a quarter of your memory is never
  used.
- **No room for both?** `file = "Qwen3VL"` under `[brains.local]` lets the one that sees do all the work, in 6 GB.
- **Another one:** any `.gguf` with its `mmproj` file beside it. It must count places from 0 to 1000, as the Qwen models
  do. Echodive shows it a red dot first. A model that does not find it only answers questions.
- **None:** `eyes = ""` under `[brains.local]`. Or a part of a file name, to choose one of several.

## Pictures

When you allow it (Screen & System Audio Recording), a brain in the cloud gets a picture of the window in front with
each order. Nothing has to be set: a service that refuses it gets the text only from then on. Two settings are for
models that are different:

```toml
[brains.glm]
sees = false      # never send it a picture. true: it can surely look at one
grid = 1000       # this model counts places from 0 to 1000, not in pixels
```

`see = false` at the top of the file, or **Settings** in the menu, switches pictures off for all of them.

## Claude Code and Codex

They use the login you already have. If it has expired, run `claude auth login` or `codex login`.

- **Claude Code** is the driver that understands you best. Two are always started and waiting, so an answer begins
  after about 0.7 s, also for a window with 200 lines and 250 menu commands. `model = "sonnet"` and `effort = "low"` are
  the best balance: Opus was as good and as quick on the same sentences and uses more of your plan, Haiku found less.
- **Codex** starts again for each question, which takes a few seconds.
- As a **deep brain** they are asked once, when the driver is stuck.

## DeepSeek, GLM, Qwen, OpenRouter

They are ready: choose one in the menu and paste your key, or run `echodive key deepseek` and
`echodive use deepseek`. Model names change often. When a service says it does not know the model,
give the new name: `echodive use glm glm-5.4`.

## Another service

Anything that speaks the OpenAI chat format works. `extra` is optional and is added to each request.

```toml
[brains.mistral]
kind  = "openai"
url   = "https://the-address-from-their-docs/v1"
model = "the-model-name"
extra = { some_setting = false }
```

Then `echodive key mistral` and `echodive use mistral`.

## Your own agent

For Hermes, a DeepSeek harness or a script of yours. The command gets the prompt on stdin and prints
moves. It runs with your rights, so only use one you trust.

```toml
[brains.mine]
kind    = "command"
command = ["/full/path/to/my-agent", "--some-flag"]
```

## Compare them

```bash
echodive bench
echodive bench --brain claude
```
