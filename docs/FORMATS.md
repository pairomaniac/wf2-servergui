# Wreckfest 2 server: format and behaviour reference

Facts only, no code taken from other projects. Sources:

- **G**: official server guide (Bugbear PDF)
- **T**: tested on a live server by the wf2s project (Windows, Steam build 25956988, October 2026)
- **R**: read from game files or exe strings by wf2s
- **W**: from WSM2, not independently confirmed
- **U**: seen on this project's own Linux/Proton setup, December 2026

The game changes between builds. When a source conflicts with the installed game, the game wins.

## Conflicts to settle on a live server

| Topic | Sources | Rule until settled |
|---|---|---|
| Separator for multiple **event rule** flags | G: spaces. T: only `\|` works; spaces, commas or upper case drop ALL flags silently | Write ` \| ` |
| Separator for multiple **server** flags | G and W: spaces. Never tested by wf2s | Unknown. Test with two flags and `print_config` |
| Separator for cup and car restriction flags | No multi-flag test found | Unknown |
| Damage ids | G: `damage_race`, `damage_derby`. R: `normal`, `realistic`, `wrecker`; T: empty becomes `normal` | List them with the `damage` console command |
| Game mode `folkrace` | G lists it. R never saw it, but the full list is in encrypted files | Allow with a warning. T/R confirmed: `bangerrace`, `waypointrace`, `suiciderace`, `deathmatch` |
| `race end timer disabled` | G. W writes `race timer disabled` | Use G |

Reading flags: accept either separator by matching known tokens. Keep unknown text unchanged.
A single flag needs no separator, so it is safe in every case.

## Installation

- App IDs: game 1203190, dedicated server 3519390 (U). Both executables are named `Wreckfest2.exe`.
- The Steam library can be outside `$HOME` (U).
- Under Proton the server has its own prefix (U). Active save directory:
  `<library>/steamapps/compatdata/3519390/pfx/drive_c/users/steamuser/AppData/Local/Wreckfest 2/`.
  The guide says `WF2`; that is not what this build used.
- Under Proton the server's argv[0] is `S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe` and the
  game client's is `S:\common\Wreckfest 2\Wreckfest2.exe` (U).

## Files in the save directory

| File | Content |
|---|---|
| `server_config.scnf` | JSON. Identity, port, timers, event loop pointer, ban policy |
| `server_cup_config.ccnl` | JSON. `{"cups": [...]}` |
| `<name>.becl` | JSON. `{"events": [...]}` |
| `server_privilege.sprv` | JSON. `roles` and `bans` |
| `telemetry/config.json` | JSON (W). Out of scope for now |
| `modlist.mods` | Not JSON (G). Never edit |

From the guide (G):

- Files are UTF-8 JSON, except `modlist.mods`.
- The server reads files at startup and overwrites them on shutdown.
- Malformed JSON makes the server refuse to start. Unknown flag tokens are silently ignored.

Nested sections are lists holding one object (`"net server config": [ {...} ]`).

`bbmeta` is a type and version tag on each object. It is optional: wf2s starts servers from files
without it. Never invent or change one; versions differ by build (roles: wf2s has `ssrl v0 n1`,
ours is `ssrl v0 n2`).

## Server config (`.scnf`)

From the guide (G):

- Flags: `leader enabled`, `idle kicker disabled`, `race end timer disabled`, `event loop disabled`,
  `hide default user liveries`, `disable auto-admin`, `cup auto rotate`. `flags` holds multi-word
  tokens; the separator is disputed, see the table above before writing more than one.
- Limits: name 48 characters, description 512, password 32, countdown 30000-500000 ms,
  voting 10000-30000 ms, ban durations 1-525600 min, report limits 0 = off, port default 30100/UDP.
- `log file name` is a filename only, written to the save directory. Empty disables logging.
- `event loop name` has no extension or path. A cup's `event loop` does include `.becl`.

## Event (`.becl`)

Limits (G): 1024 events per loop, laps 1-500, time limit 1-1440 min, participants 1-24, bots 0-24,
reset delay 0-20 s.

    {
      "level": [{
        "level id": "track10_1",
        "weather path": "data/property/weather/track10_1.weat",
        "weather intent path": "",
        "ai set path": "career/ai-class-all.aist",
        "game mode id": "waypointrace"
      }],
      "rules": [{
        "laps": 1,
        "time limit": 10,
        "number of teams": 1,
        "max number of participants": 24,
        "flags": "",
        "collecting order": "Collecting Sequential",
        "car reset delay (seconds)": 2,
        "vehicle damage id": ""
      }],
      "car restriction": [],
      "bot count": 8
    }

- Weather is per track. The number in `track01_2.weat` is the weather variant, not the layout (R).
- AI sets (T): `career/ai-class-all.aist` and the class variants `-a` to `-d` (b and c inferred), or a full
  `data/property/career/ai_sets/...aist` path. The short form `career/ai_sets/...` is rejected.
- 24 cars including bots is a hard cap (T).
- Collecting orders (R): `Collecting None`, `Collecting Sequential`, `Collecting Random`, `Collecting Free`.
- Rule flags accepted (T): `disable car resets`, `disable tuning`, `disable upgrades`,
  `disable wrong way limiter`. In exe or guide: `disable class a|b|c|d`, `disable off board camera`,
  `disable special vehicles`, `disable mechanical particle effects`.
- Turning resets off is the flag, not a delay of 0 (R).

## Cup (`.ccnl`)

- At most 9 cups (G).
- `race settings`: `point distribution`, `flags`, `start order`, `points for best lap time`,
  `points for highest score`, `last race multiplier`. One object in a list.
- Start orders: `random`, `points`, `points reversed`, `last race`, `last race reversed`.
- `event loop`: shipped cups use `data/property/settings/cup/<name>.becl`. Custom ones are relative to the
  save directory (`my.becl`, `sub/my.becl`). A `save/` prefix is rejected (T).
- Car restriction entry: `{"allowed car type": "motorhome", "flags": "reverse rule"}`.
- Car ids are the folder names in `<server>/data/vehicle/`, except `shared` (R).

## Game data for dropdowns

Under `<server>/data/property/`: `event/trackNN/*.evse` (track layouts, ignore `menutrack`),
`weather/*.weat`, `weather/*.weli` (weather allowed per track), `career/ai_sets/**/*.aist`,
`settings/cup/*.becl` (shipped cup loops).

These shipped files are binary, including `.becl` and `default_event_rotation.becl`, so do not
json.load them (R). Layout: 20-byte header, uint32 little-endian payload length at offset 12, then one LZ4 block from
offset 20. Display names follow keys such as `EVENT_TITLE_...` as a uint32 length plus UTF-8.
`tools/probe_gamedata.py` has a pure Python decoder: no `lz4` package, it needs compiling on new Python versions.

All 47 track layouts have a readable name in the server's files, and the game's files give the same
names (U, probe run 2026-12-27).

### Track previews

From an earlier version of the probe, same date (U):

- 23 files have image-like names. None is a PNG, JPEG, DDS or WebP file. They are shaders, settings and
  `minimap*.scnh` files.
- The `minimap*.scnh` files exist for 7 of the 47 layouts. They have not been decoded.
- The game has 4243 `.bmap` files, probably textures. None has an image-like name. They have not been examined.

Never write into `data/`. Extra files there cause checksum mismatches and clients cannot join (R).

## Launch options

`--server` (online, listed), `--local-server` (LAN only, checks no join addresses) and
`--save-dir=<absolute path>`, which must already exist (G). Also in the exe, untested (R): `--disable-online-server`,
`--disable-eventloop`, `--server-address`, `--use-title-entity`.

- Steam starts the server through `start_community_server.bat`, which hardcodes its arguments, so
  arguments appended in Steam launch options are lost (U). This launch option bypasses the .bat:
  `bash -c 'exec "${@/start_*_server.bat/Wreckfest2.exe}" --local-server' _ %command%`
- W: on Windows a quoted `--save-dir` containing spaces fails with "Fatal Error". Use a save
  directory without spaces, or leave the option out and use the default directory.
- `steam_appid.txt` containing `1203190` next to the exe is what other tools use when starting outside Steam.

## Server console

No RCON or network control. Commands are typed into the server's console.

| Command | Effect |
|---|---|
| `shutdown` | Graceful stop, about 2 s (T) |
| `exit`, `quit` | Immediate stop (R) |
| `eventloop reload` | Reload the loop, restarts at event 1 and reloads the level (T). Do not use during a cup (T) |
| `eventloop select N` | Jump to event N, 0-based (T) |
| `cup reload` | Reload cups; refused while a cup runs |
| `cup` / `cup start N` | Cup status / start cup N, 1-based (T) |
| `event`, `rules`, `print_config`, `players`, `status`, `version` | Print state |
| `name`, `description`, `password` | Probably change live, untested (R) |

Name, password, port and ban settings in the file are read only at startup.

## Console control on Linux: partly solved

Confirmed on our setup (U): commands typed into the server's normal console work under Proton.
Not confirmed: sending them from another program.

wf2s injects keystrokes with the Windows console API (`AttachConsole`, `WriteConsoleInput`). None of the
three reference projects sends console commands on Linux; WSM2's Linux edition uses SIGTERM, then SIGKILL.

Options to try, in order:

1. Start the server under a pseudo-terminal and write `shutdown\r` to it. Wine can connect a console
   program to a Unix terminal, but Proton's wrapper may break this. Untested.
2. A small helper .exe run inside the same Proton prefix that uses the console API.
3. SIGTERM to the server process. Check whether files are still written correctly.
