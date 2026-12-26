# Contributing

```bash
bash install.sh dev
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/echodive check      # on a Mac, for changes in mac/ or ui/
```

On Windows: `powershell -ExecutionPolicy Bypass -File install.ps1 dev`, and `.venv\Scripts\` in place of `.venv/bin/`. Run
`check` there for changes in `win/`.

The tests run on any computer: `sim.py` is a pretend Mac app, `tests/fake_macos.py` a pretend macOS, and
`tests/test_windows.py` builds its windows from what real ones said. They cannot prove that the real system behaves the
same, so run `check` too.

- Add a test for every change in `gate.py`.
- Read the rules in [docs/architecture.md](docs/architecture.md) first.
