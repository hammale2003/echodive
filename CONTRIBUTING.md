# Contributing

```bash
bash install.sh dev
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/echodive check      # on a Mac, for changes in mac/ or ui/
```

The tests run on any computer: `sim.py` is a pretend Mac app and `tests/fake_macos.py` a pretend
macOS. They cannot prove that the real macOS behaves the same, so run `check` too.

- Add a test for every change in `gate.py`.
- Read the rules in [docs/architecture.md](docs/architecture.md) first.
