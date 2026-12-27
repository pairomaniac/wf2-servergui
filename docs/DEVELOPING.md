# Developing wf2-servergui

[NOTES.md](NOTES.md) says how the GUI is meant to work. [FORMATS.md](FORMATS.md) describes the
server: files, limits, game data, launch options and console.

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    git config core.hooksPath .githooks

On Windows use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.

## Commands

    .venv/bin/wf2-servergui                     # run the GUI
    .venv/bin/ruff check .                      # lint
    .venv/bin/pytest                            # tests
    .venv/bin/python tools/ui_mockup.py         # the agreed layout, dummy data
    .venv/bin/python tools/probe_gamedata.py    # track names from the installed game data

CI runs lint and tests on Ubuntu and Windows. They never start a Wreckfest 2 server.

## The console helper

`src/wf2_servergui/core/console/console.exe` is built from `console.c` beside it and committed. After a
change to the source, rebuild it in that folder with MinGW:

    i686-w64-mingw32-gcc -municode -Os -s -Wall -Wextra -Wl,--no-insert-timestamp -o console.exe console.c

The Windows CI job tests it on a real console, with a copy of `cmd.exe` in place of the server.

## Layout

- `src/wf2_servergui/core/`: file formats, path discovery, process control. No Qt imports.
- `src/wf2_servergui/core/platform/`: Windows and Linux differences.
- `src/wf2_servergui/ui/`: PySide6 only. No file or process logic.
- `tests/`: pytest. `tests/fixtures/` holds server files with dummy values.
