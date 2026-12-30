# Developing Wreckfest 2 ServerGUI

| Document | What it is for |
|---|---|
| This one | Setup, how the code fits together, builds and releases |
| [NOTES.md](NOTES.md) | How the app is meant to work, why, and what is planned |
| [FORMATS.md](FORMATS.md) | The server: files, limits, game data, launch options and console |
| [TESTING.md](TESTING.md) | What tests what, when to run it, and what an update can break |

New here? Read the README, then *How it fits together* below, then the part of NOTES.md about what you want to change.

## Setup

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    git config core.hooksPath .githooks

On Windows use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.

## Commands

    .venv/bin/wf2-servergui                     # run the app
    .venv/bin/ruff check .                      # lint
    .venv/bin/mypy                              # types, of core/ only
    .venv/bin/pytest                            # tests
    .venv/bin/python tools/check_server.py      # compare the server with the code, after a server update

`mypy` checks the platform code of the system it runs on. For the other one: `mypy --platform win32`.

## How it fits together

### The window and its tabs

`MainWindow` (`ui/main_window.py`) holds everything together. The tabs change the opened files in memory and tell the
window. The window saves them.

| File in `ui/` | What it has |
|---|---|
| `top_bar.py`, `notices.py`, `foot.py` | What is around the tabs |
| `server_runner.py` | Starts and stops the server and knows its state |
| `save_folder.py` | Export, import, backups and reset |
| `live_commands.py` | The commands to a running server |
| `updates.py` | Versions, installing and updating |
| `events_tab.py` | The list on the left of the *Events* tab, and the opened files |
| `loops_page.py`, `cups_page.py`, `tracks_page.py` | Its pages. `race_page.py` is what they share |
| `race_fields.py` | The names and fields of a race |
| `theme.py`, `section.py` | Colours and sizes, and the common parts |

`live_commands.py` and `updates.py` tell the window through signals.

### Files

`JsonFile` in `core/files.py` loads, checks and saves. `ServerConfig`, `CupFile`, `EventLoop` and `PrivilegeFile` build on
it. They change the loaded data in place, so unknown keys stay.

### What happens every second

1. `MainWindow.poll` looks for the server, reads its log and checks the files for changes.
2. `refresh` sets all buttons and texts from the current state.

Keep this light: it also runs on slow computers while a game runs. Windows opens only the processes named
`Wreckfest2.exe`.
Nothing may be drawn while nothing changes. `tests/test_redraw.py` checks that. Most setters of Qt do nothing for the same
value, but `setTabText` and `setTabEnabled` always draw.

So change the state and call `refresh`, instead of changing a button. `allow` in `ui/allow.py` makes a button usable or
grey, with the reason.

### The running server

- `core/control.py` runs `console.exe`, which types into the server's console and reads the answer.
- `core/live.py` changes the race, `core/live_config.py` the settings and `core/players.py` the players.
- Slow work goes through `Background.run` (`ui/background.py`), so that the window does not freeze.

## Folders

| Folder | What is in it |
|---|---|
| `src/wf2_servergui/core/` | File formats, finding folders, process control. No Qt imports |
| `src/wf2_servergui/core/platform/` | Differences between Windows and Linux |
| `src/wf2_servergui/ui/` | PySide6 only. No file or process logic |
| `tests/` | pytest. `tests/fixtures/` has server files with dummy values |
| `launcher/`, `licenses/`, `tools/bundle.py` | The Windows build |
| `assets/` | The logo. `assets/readme/` has the screenshots, with made-up names and IDs |
| `docs/reference/` | Not in the repository, see below |
| `CLAUDE.md`, `.claude/` | Instructions, settings and skills for Claude Code |

### Logo and icon

- `ui/logo.png` is `servergui-logo-min.png` with its empty edges cut off.
- `ui/icon.ico` is `servergui-logo-icon.png` on a slate blue tile (#2b5577), in seven sizes from 16 to 256.
- The window and the launcher use the icon. A new one means a new launcher, which must be signed again.

### Screenshots

`try-live/screenshots.py` takes them, in two kinds: over the full width, or two of the same size beside each other.

### Reference files

- Bugbear's guide comes from the game's folder.
- `VALVE_STEAMID.pdf` is https://developer.valvesoftware.com/wiki/SteamID, which explains the numbers in
  `core/privileges.py`.

## Tests and scripts

`tests/` runs without a server.

- The files named after a tab or page click the real window. `test_window.py` has the rest of it.
- `test_start.py` starts the app with its own command.
- `test_conditions.py` has files of the newest release, a full disk, two windows and only a keyboard.
- `conftest.py` has the fixtures. `console` pretends to be a server. `helpers.py` has the common functions.

`.claude/skills/` has scripts that need no Claude. Each `SKILL.md` says how to run them.

| Skill | What it does | When |
|---|---|---|
| `hard-test` | Random plans, random clicks, and text that is cut off | After larger changes |
| `try-live` | The real window with a throwaway server. Needs Linux with Steam and Proton | After changes to starting, stopping, saving or the console |
| `audit` | A review of the whole project. `run.sh` does what needs no server in about a minute: old versions, secrets, odd folder names, random use, and code that is broken on purpose | Before a larger release |
| `release` | The steps of a release, and a check of what was published | For a release |

### CI

- It runs ruff, mypy and pytest on Ubuntu and Windows with Python 3.14 and the newest PySide6.
- A second Ubuntu job has the oldest versions that `pyproject.toml` allows. When you raise those, change both.
- It never starts a Wreckfest 2 server.

PySide6 older than 6.12.1 crashed in the tests when the lists of the *Events* tab were filled again after a save. The cause
is not known.

### Mistakes to avoid

Each of these has happened here.

- **A pretended server that answers more neatly than the real one.** The real console puts a space before the first command.
  All tests passed while every question took the slow way. Copy answers from a real server into the tests.
- **Tests that open the window themselves, and nothing that starts the app.** The app did not start once while all tests
  passed. `test_start.py` is for that.
- **A speed-up that was not measured** on a real server.
- **Asking Qt where a row is**, in a test for rows that jump. The question puts the row in its place. Compare pictures.
- **Sizes in pixels.** Text can be larger, and can change while the app is open. Use `theme.px` and `theme.fit`.
- **Tests without fonts.** Without a screen Qt finds none on Windows and measures each letter as a wide box. `usual_text` in
  `tests/conftest.py` loads Segoe UI there.
- **A dialog in a test that nobody answers.** The test hangs. `pytest -o faulthandler_timeout=30` shows where.
- **Sending without saving.** The server reads the files, not the window.
- **A message that hides a newer one.** The bottom bar has one place for all of them (`MainWindow.tell`).

## After an update of the server

1. Run `check_server.py`. It starts seven throwaway servers, one after the other, on UDP port 30390. It takes less than a
   minute and has been run on Linux only.
2. Run `cars.py` of the skill `try-live`. It checks which car rules hold in cups and outside them.
3. Adapt the app.
4. Set `TESTED_BUILD` and run `check_server.py --save`. That replaces the snapshot and the copy of the guide. A test fails if
   the snapshot is of another build than `TESTED_BUILD`.

The report has two parts:

- **Does the app still fit?** Values, limits, roles and commands that the server no longer takes as the app expects. It ends
  with code 1 if there are any.
- **What is new, gone or changed?** Tracks, cars, weathers, bot cars, damage types, roles, console commands, settings and their
  defaults, and Bugbear's guide.

How it compares:

- With `tools/server_snapshot.json`, which is of the last tested build.
- New texts in the server's program are listed too: a new flag or start order shows only there.
- The guide is compared if the game is installed and `docs/reference/` has the old one.
- The part about files also works if the new server does not start.

## The console helper

`src/wf2_servergui/core/console/console.exe` is built from `console.c` beside it and committed. After a change to the source,
rebuild it in that folder with MinGW:

    i686-w64-mingw32-gcc -municode -mwindows -Os -s -Wall -Wextra -Wl,--no-insert-timestamp -o console.exe console.c

Without `-mwindows`, Wine opens a console window for the helper itself, which stays while the server runs.

The Windows CI job tests it on a real console, with a copy of `cmd.exe` in place of the server.

## The Windows build

### What is in it

It is built like sr2-patcher and v-on-patcher, without PyInstaller, whose bootloader virus scanners flag.

- `_internal/` is Python as python.org ships it, with the app and the parts of PySide6 it uses. `tools/bundle.py` puts it
  together. If the app starts to use another Qt module, add it there.
- `wf2-servergui.exe` is a small launcher, `launcher/launcher.c`. It runs `_internal\pythonw.exe -m wf2_servergui` and shows
  Python's error in a message box if that fails.
- `licenses/` goes along, because the build includes Qt (LGPL).

Python's version is pinned in `ci.yml` and PySide6 in `tools/bundle-requirements.txt`, with hashes. Raise them before a
release: Python has fixes for OpenSSL too.

### Building it

By hand, on Windows with Python 3.14 and a Visual Studio C++ toolset:

    py -m pip wheel --no-deps -w dist .
    py tools\bundle.py dist\wf2_servergui-0.5.1-py3-none-any.whl dist\wf2-servergui
    launcher\build.bat %CD%\dist\wf2-servergui\wf2-servergui.exe

CI does the same on every push to main and keeps the result as an unsigned artifact. It starts the exe with `--selfcheck`,
which opens the window and quits.

## Releasing

    git tag -a v0.5.1 -m "v0.5.1"
    git push origin v0.5.1

- The tag sets the version of what is released, also in the file names. Give it three numbers, and `pyproject.toml` the same
  ones.
- CI tests, builds, signs the launcher if none is committed, and makes a release with `wf2-servergui-<tag>-win.zip` and a wheel
  for Linux.
- The skill `release` does this and checks the result.

### Signing

- It needs a `signing` environment in the repository's settings that allows only `v*` tags, with the secrets `CERTUM_EMAIL` and
  `CERTUM_OTP`. sr2-patcher's `docs/DEVELOPING.md`, *Setting up signing*, has the steps.
- They are needed only for a new launcher: the `sign` job skips signing if the launcher is signed already.
- Someone who takes over needs write access to the repository. The certificate is in the author's name, so a changed launcher
  needs one of their own. Until then keep the committed launcher as it is.

### The committed launcher

Releases ship `launcher/wf2-servergui.exe`, a signed launcher that is committed. SmartScreen judges a file by its hash, so an
unchanged exe keeps its reputation. CI still compiles the source on every build.

To change the launcher:

1. Change `launcher/`, raise the version in `launcher.rc` and delete `launcher/wf2-servergui.exe`, in one commit.
2. Push a tag. Without a committed launcher, CI signs the one that it built.
3. Take `wf2-servergui.exe` out of that release's zip and commit it as `launcher/wf2-servergui.exe`.

CI fails if the committed launcher is not validly signed, or is older than its source or `ui/icon.ico`.
