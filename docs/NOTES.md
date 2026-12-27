# Notes

This document says how the GUI is meant to work. `core/` has milestone 1; the window is still empty.
[FORMATS.md](FORMATS.md) has the facts about the server that these choices rest on.

## Settings

The user can set the server folder, save folder, game folder (optional), Proton (Linux only)
and extra launch parameters.

- Detect defaults through Steam: `libraryfolders.vdf`, then `appmanifest_<appid>.acf` for the
  folder name. Windows: Steam path from the registry. Linux: native, Flatpak and Snap Steam
  locations. The library can be outside `$HOME`; never hardcode it.
- Default save folder. Windows: `%LOCALAPPDATA%/Wreckfest 2` (or `WF2`). Linux: the same inside
  the Proton prefix. Check both names, prefer the one that exists.
- Extra parameters: parse to a list with `shlex` (on Windows backslashes are literal), pass as a list,
  never `shell=True`. Reject `--server`, `--local-server` and `--save-dir`; the GUI sets those.
  Show the resulting command.
- `--save-dir` only when it differs from the default. Under Proton convert it to `Z:\...`.
  Warn about spaces.
- Stored in `settings.json`. Windows: `%APPDATA%\wf2-servergui`. Linux: `~/.config/wf2-servergui`
  or under `XDG_CONFIG_HOME`.

## Loading and saving

- Refuse to save while the server runs.
- Preserve `bbmeta`, every unknown key and key order.
- Keep Steam IDs as Python int; pass them through Qt as strings.
- Validate flag tokens: the server silently ignores unknown ones.
- Refuse to save if the file has changed on disk since it was loaded.
- Save: validate, back up as `<name>.<timestamp>.bak`, write a temp file in the same directory,
  `os.replace`. Backups are never deleted.
- Mask passwords in the UI and never log them.

## Detecting a running server

On Linux, match on argv[0] in `/proc/<pid>/cmdline`. The server and the game client are both named
`Wreckfest2.exe` and differ by folder. Steam and Proton wrapper processes also contain the path.
On Windows, compare the full path of each process. If only the file name is known, assume the server runs.

## Track names and previews

- Names come from the server's own files, so the game is not needed.
- Fallback order: name, then track id. An unreadable file must never raise into the UI or block saving.
- Always save the track id, never the display name.
- Previews: use a placeholder. The probe found no usable image (FORMATS.md, *Track previews*).

## Console control

- One interface, two backends. Windows: console API or a pseudo-console. Linux: pty first
  (FORMATS.md, *Console control on Linux*).
- If sending fails, say so. Do not silently kill the server; offer a forced stop as a separate action.

## Milestones

1. Core: settings and detection on both systems; load/save `server_config.scnf` losslessly; detect running server.
2. UI following `tools/ui_mockup.py`: server form, Settings tab, track names, running/stopped and
   local/online status, save blocked while running.
3. Spike: send `shutdown` from Python on Linux and on Windows. Then start, stop and log view.
4. Roles and bans editor.
5. Event loop editor.
6. Cup editor.
7. Previews, if the game's `.bmap` files turn out to hold usable images.

## Open questions

- Time units in the UI: milliseconds and minutes as in the files, or seconds and days.
- While the server runs: greyed-out tabs as in the mockup, or read-only fields that allow copying.
- Whether the server console under Proton is a terminal or its own window. Decides the Linux backend.
- Format of a ban entry in `server_privilege.sprv`. Preserve existing entries untouched until known.
