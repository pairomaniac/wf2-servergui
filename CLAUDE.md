# wf2-servergui

PySide6 desktop GUI for configuring and running a Wreckfest 2 dedicated server.
Must work on both Windows and Linux (Steam/Proton).

## Working rules

- Every feature works on Windows and Linux, or falls back cleanly. Keep platform code in `core/platform/`.
- Straightforward answers, facts first, no fluff.
- Never add Claude as co-author or add any AI attribution to commits or PRs.
- Commit only when asked. Never push without being asked.
- Never commit real server configs, passwords or Steam IDs. Fixtures use dummy values.
- Never write to the live save directory from tests. Use tmp_path.
- Written from scratch. Do not copy code from other server managers (wf2s is AGPL-3.0, WSM2 has no licence).
- Avoid dependencies without prebuilt wheels for current Python on Windows and Linux. The author runs Python 3.15.

## Commands

    .venv/bin/pip install -e '.[dev]'
    .venv/bin/wf2-servergui
    .venv/bin/pytest
    .venv/bin/ruff check .
    .venv/bin/python docs/ui_mockup.py
    .venv/bin/python tools/probe_gamedata.py

On Windows the tools are in `.venv\Scripts\`.

## Architecture

- `src/wf2_servergui/core/`: file formats, path discovery, process control. No Qt imports.
- `src/wf2_servergui/ui/`: PySide6 only. No file or process logic.
- `src/wf2_servergui/core/platform/`: Windows and Linux differences behind one interface.
- `docs/format-reference.md`: file formats, launch options, console. `docs/ui_mockup.py`: agreed layout, dummy data.
- `tools/probe_gamedata.py`: read-only game data probe.
- `tests/`: pytest, mostly against `core/`.

## Verified on the author's machine (2026-12-27)

- App IDs: game 1203190, dedicated server 3519390. Both executables are named `Wreckfest2.exe`.
- The server has its own Proton prefix. Active save directory:
  `<library>/steamapps/compatdata/3519390/pfx/drive_c/users/steamuser/AppData/Local/Wreckfest 2/`
  The official guide says `WF2`; that is not what this build used. Check both, prefer the one that exists.
- The Steam library can be outside $HOME (here `/data/Pelit/SteamLibrary`). Find libraries by
  parsing Steam's `libraryfolders.vdf`; never hardcode.
- Steam starts the server through `start_community_server.bat`, which hardcodes its arguments,
  so arguments appended in Steam launch options are lost. This launch option bypasses the .bat:
  `bash -c 'exec "${@/start_*_server.bat/Wreckfest2.exe}" --local-server' _ %command%`
- Server process argv[0] is `S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe`.
  The game client is `S:\common\Wreckfest 2\Wreckfest2.exe`: do not confuse them.
  Steam/Proton wrapper processes also contain the path, so match on argv[0] in /proc/<pid>/cmdline.

## From the official server guide

- Modes: `--server` (online, listed) or `--local-server` (LAN-only, checks no join addresses).
  `--save-dir=<absolute path>` must already exist.
- Files are UTF-8 JSON: `server_config.scnf`, `server_cup_config.ccnl`, `*.becl`.
  Also `server_privilege.sprv` (roles and bans) and `modlist.mods` (not JSON, never edit).
- The server reads files at startup and OVERWRITES them on shutdown. Refuse to save while it runs.
- Malformed JSON makes the server refuse to start. Unknown flag tokens are silently ignored,
  so validate them in the GUI.
- `flags` holds multi-word tokens. The separator is disputed: see docs/format-reference.md before writing more than one.
- Server flags: `leader enabled`, `idle kicker disabled`, `race end timer disabled`,
  `event loop disabled`, `hide default user liveries`, `disable auto-admin`, `cup auto rotate`.
- Limits: name 48 chars, description 512, password 32, countdown 30000-500000 ms,
  voting 10000-30000 ms, ban durations 1-525600 min, report limits 0 = off, port default 30100/UDP.
- `log file name` is a filename only, written to the save directory. Empty disables logging.
- `event loop name` has no extension or path. A cup's `event loop` does include `.becl`.
- Cups: max 9. Events per loop: max 1024. Laps 1-500, time limit 1-1440 min,
  participants 1-24, bots 0-24, reset delay 0-20 s.

## File handling

- Nested sections are lists holding one object (`"net server config": [ {...} ]`).
- Preserve `bbmeta` and every unknown key, plus key order. Formats change between builds.
- Steam IDs exceed 2^53. Keep them as Python int; pass them through Qt as strings.
- Save: validate, back up with a timestamp, write a temp file in the same directory, os.replace.
- Files hold plaintext passwords: mask in the UI, never log.

## Settings (user-configurable)

- Server folder, save folder, game folder (optional), Proton (Linux only), extra launch parameters.
- Detect defaults through Steam: `libraryfolders.vdf`, then `appmanifest_<appid>.acf` for the folder name.
  Windows: Steam path from the registry. Linux: native, Flatpak and Snap Steam locations.
- Default save folder. Windows: `%LOCALAPPDATA%/Wreckfest 2` (or `WF2`). Linux: the same inside the Proton prefix.
- Extra parameters: parse to a list with `shlex` (`posix=False` on Windows), pass as a list, never `shell=True`.
  Reject `--server`, `--local-server` and `--save-dir`; the GUI sets those. Show the resulting command.
- `--save-dir` only when it differs from the default. Under Proton convert it to `Z:\...`. Warn about spaces.
- Store with `QSettings` or in `platformdirs` config, never inside the repo or the server folder.

## Track names and previews

- `tools/probe_gamedata.py` shows how names are read. They are in the server's own files too, so the game is not needed for them.
- Fallback order: name, then track id. An unreadable file must never raise into the UI or block saving.
- Always save the track id, never the display name.
- Previews: format and location unknown until the probe has been run. Fallback is a placeholder.
- Read only. Never extract from the encrypted `.rpck` archives, never commit or ship game images.

## Console control

- The user confirmed that typed commands work in the server's normal console under Proton. Not yet proven:
  sending them from our GUI.
- One interface, two backends. Windows: console API or a pseudo-console. Linux: pty first (see reference).
- If sending fails, say so. Do not silently kill the server; offer a forced stop as a separate action.

## Format reference

Read `docs/format-reference.md` before touching file formats, dropdown values, launch options or the
server console. It marks what is tested, what is only read, and where sources conflict.

## Milestones

1. Core: settings and detection on both systems; load/save `server_config.scnf` losslessly; detect running server.
2. UI following `docs/ui_mockup.py`: server form, Settings tab, track names, running/stopped and local/online status, save blocked while running.
3. Spike: send `shutdown` from Python on Linux and on Windows. Then start, stop and log view.
4. Roles and bans editor.
5. Event loop editor.
6. Cup editor.
7. Previews, if the probe finds usable images.

CI runs lint and tests on Ubuntu and Windows (`.github/workflows/ci.yml`).

## Open questions: ask, do not guess

- Time units in the UI: milliseconds and minutes as in the files, or seconds and days.
- While the server runs: greyed-out tabs as in the mockup, or read-only fields that allow copying.
- Whether the server console under Proton is a terminal or its own window. Decides the Linux backend.
- Format of a ban entry in `server_privilege.sprv`. Preserve existing entries untouched until known.
- Licence for the repo.
