# Contributing

Thanks for helping. Prism is used by students who rely on it to follow a lesson, so
changes are held to two rules: it must keep working offline, and it must stay usable with
a keyboard, a screen reader and large text.

## Getting started

```bash
uv sync
uv run pytest
```

The default test run uses small fakes for Whisper, the VAD and the language model, so it
needs no downloads and finishes in a few seconds. Tests that run the real Whisper model
are marked `slow`:

```bash
uv run python scripts/download_models.py
uv run pytest -m slow
```

Run the server with `uv run prism` and open `http://localhost:8000`.

## Before opening a pull request

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

- Add a test for every bug fix and every new behaviour. Bug fixes start with a test that
  fails without the fix.
- Keep the front end dependency-free: plain HTML, CSS and ES modules, no build step and
  no requests to other sites.
- Check any change to the student page with the keyboard alone, at the largest text size,
  and in the high-contrast theme.
- If you change how captions are produced, re-run `eval/latency.py` and `eval/wer.py`
  and update the numbers in `eval/README.md`.

## Project layout

See [docs/architecture.md](docs/architecture.md) for how the pieces fit together and
[docs/api.md](docs/api.md) for the messages between server and pages.

## Commit messages

One short line in the imperative that says why, for example
`Drop students whose queue is full instead of blocking the class`.

## Reporting problems

Please include the operating system, the output of `uv run prism --version`, the Whisper
model in use, and what students saw. Never attach classroom recordings or transcripts of
real lessons: they may contain students' voices and names.
