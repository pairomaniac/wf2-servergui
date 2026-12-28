# Developing Wreckfest 2 ServerGUI

[NOTES.md](NOTES.md) says how the app is meant to work. [FORMATS.md](FORMATS.md) describes the
server: files, limits, game data, launch options and console.

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    git config core.hooksPath .githooks

On Windows use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.

## Commands

    .venv/bin/wf2-servergui                     # run the app
    .venv/bin/ruff check .                      # lint
    .venv/bin/pytest                            # tests
    .venv/bin/python tools/check_server.py      # compare the server with the code, after a server update

CI runs lint and tests on Ubuntu and Windows. They never start a Wreckfest 2 server.

`check_server.py` starts four throwaway servers, one after the other, on UDP port 30390. It takes about 25
seconds, lists what differs and ends with code 1 if anything does. It has been run on Linux only. It cannot
find new flags or start orders. It finds new race types only in Bugbear's telemetry header and the server's own event
loops, and tells when a guessed id of the four unused ones starts to work.

## The console helper

`src/wf2_servergui/core/console/console.exe` is built from `console.c` beside it and committed. After a
change to the source, rebuild it in that folder with MinGW:

    i686-w64-mingw32-gcc -municode -mwindows -Os -s -Wall -Wextra -Wl,--no-insert-timestamp -o console.exe console.c

Without `-mwindows`, Wine opens a console window for the helper itself, which stays while the server runs.

The Windows CI job tests it on a real console, with a copy of `cmd.exe` in place of the server.

## The Windows build

It is built like sr2-patcher and v-on-patcher, without PyInstaller, whose bootloader virus scanners flag:

- `_internal/` is Python as python.org ships it, with the app and the parts of PySide6 it uses.
  `tools/bundle.py` puts it together. If the app starts to use another Qt module, add it there.
- `wf2-servergui.exe` is a small launcher, `launcher/launcher.c`. It runs
  `_internal\pythonw.exe -m wf2_servergui` and shows Python's error in a message box if that fails.
- `licenses/` goes along, because the build includes Qt (LGPL).

By hand, on Windows with Python 3.12 and a Visual Studio C++ toolset:

    py -m pip wheel --no-deps -w dist .
    py tools\bundle.py dist\wf2_servergui-0.1.0-py3-none-any.whl dist\wf2-servergui
    launcher\build.bat %CD%\dist\wf2-servergui\wf2-servergui.exe

CI does the same on every push to main and keeps the result as an unsigned artifact. It starts the exe
with `--selfcheck`, which opens the window and quits.

## Releasing

    git tag -a v0.1.0 -m "v0.1.0"
    git push origin v0.1.0

The tag sets the version. CI tests, builds, signs the launcher if none is committed, and makes a release with
`wf2-servergui-<tag>-win.zip` and a wheel for Linux. `v0.1` was made this way.

Signing needs a `signing` environment in the repository's settings that allows only `v*` tags, with the
secrets `CERTUM_EMAIL` and `CERTUM_OTP`. sr2-patcher's `docs/DEVELOPING.md`, *Setting up signing*, has the
steps. Without them a tag stops at the `sign` job.

### The committed launcher

Releases ship `launcher/wf2-servergui.exe`, a signed launcher that is committed. SmartScreen judges a file by its
hash, so an unchanged exe keeps its reputation. CI still compiles the source on every build.

To change the launcher:

1. Change `launcher/`, raise the version in `launcher.rc` and delete `launcher/wf2-servergui.exe`, in one commit.
2. Push a tag. Without a committed launcher, CI signs the one that it built.
3. Take `wf2-servergui.exe` out of that release's zip and commit it as `launcher/wf2-servergui.exe`.

CI fails if the committed launcher is not validly signed, or is older than its source or `ui/icon.ico`.

## Layout

- `src/wf2_servergui/core/`: file formats, path discovery, process control. No Qt imports.
- `src/wf2_servergui/core/platform/`: Windows and Linux differences.
- `src/wf2_servergui/ui/`: PySide6 only. No file or process logic.
- `launcher/`, `licenses/`, `tools/bundle.py`: the Windows build.
- `assets/`: the logo. `ui/logo.png` is `servergui-logo-min.png` with its empty edges cut off.
  `ui/icon.ico` is `servergui-logo-icon.png` on a slate blue tile (#2b5577), in seven sizes from 16 to 256. The
  window and the launcher use it. A new icon means a new launcher, which must be signed again.
- `assets/readme/`: screenshots, taken with made-up names and IDs.
- `CLAUDE.md`, `.claude/`: instructions, settings and skills for Claude Code.
- `tests/`: pytest. `tests/fixtures/` holds server files with dummy values.
