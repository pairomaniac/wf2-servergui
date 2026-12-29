# Wreckfest 2 server: format and behaviour reference

Facts only, no code taken from other projects. Sources:

- **G**: official server guide by Bugbear, `SERVER_CONFIG_GUIDE.pdf` in the game's folder. The author's copy is in
  `docs/reference/`, which git ignores
- **T**: tested on a live server by the wf2s project (Windows, Steam build 25956988, October 2026)
- **R**: read from game files or exe strings by wf2s
- **W**: from WSM2, not independently confirmed
- **U**: seen on this project's own Linux/Proton setup, December 2026

The game changes between builds. When a source conflicts with the installed game, the game wins.

## Where the sources disagree

| Topic | Sources | What the app does |
|---|---|---|
| Separator for multiple **event rule** flags | G: spaces. T: only `\|` works; spaces, commas or upper case drop ALL flags silently | Write ` \| ` |
| Separator for multiple **server** flags | G and W: spaces. U, build 385103: ` \| ` keeps two flags through `print_config` and shutdown; with spaces the server dropped them all | Write ` \| ` |
| Damage ids | G: `damage_race`, `damage_derby`. R and U (the `damage` command, build 385103): `normal`, `realistic`, `wrecker`; empty becomes `normal`. Other values load without an error. `data/property/settings/damage_settings_list.vdsl` holds the ids and names (U) | Offers what the file lists |
| `race end timer disabled` | G. W writes `race timer disabled`. U, build 385103: the server keeps G's | Write G's |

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
| `telemetry/config.json` | JSON (W). Not used by the app, see *Telemetry* |
| `modlist.mods` | Not JSON (G). Never edit |

From the guide (G):

- Files are UTF-8 JSON, except `modlist.mods`.
- The server reads files at startup and overwrites them on shutdown. The second part is not so in build 385103 (U):
  on a local server, edits made to all four files while it ran were still there after `shutdown`. It writes
  `server_config.scnf` at start and after `name`, `countdown` and `idle_kick`, `server_privilege.sprv` after `ban` and
  `role`, and an event loop after `eventloop save`. `laps`, `damage`, `level`, `eventloop next` and cups write nothing.
- Malformed JSON makes the server refuse to start. Unknown flag tokens are silently ignored.

Nested sections are lists holding one object (`"net server config": [ {...} ]`).

`bbmeta` is a type and version tag on each object. In a list only the first entry has one, and it ends in
the number of entries (U), though one live file had `ssrl v0 n2` with a single role. wf2s starts servers
from files without tags, and this project loaded event loops and cups without them (T).

`server_privilege.sprv` is the exception (T, build 385103): the server hangs right after it opens its log if
the first role or the first ban has no tag. Both `ssrl v0 n<count>` and `sban v0 n<count>` load.

## Server config (`.scnf`)

From the guide (G):

- Flags: `leader enabled`, `idle kicker disabled`, `race end timer disabled`, `event loop disabled`,
  `hide default user liveries`, `disable auto-admin`, `cup auto rotate`. `flags` holds multi-word
  tokens; write ` | ` between them, see the table above.
- `leader enabled` turns on the race director (G). The server's help calls it an "auto-assigned" role (U). The
  first player to join gets it and can change tracks, modes and rules (U, 2026-12-28).
- `idle kicker disabled`: without it, players who are inactive for 60 s from the race start are kicked (G).
- `race end timer disabled`: without it, a timeout runs once the first human player finishes (G).
- `hide default user liveries` hides the custom liveries of players without a role. Admins can still show them (G).
- `cup auto rotate`: after the last cup the first starts again. An empty server abandons its cup, and starts the
  next one when a player joins (G).
- `disable auto-admin`: without it, the server makes the Steam account that launched it an admin on its first run. It
  does so once per server, and leaves a role that is already saved for that account as it is.
- Limits (U, build 385103: the server cuts what is outside them, and writes the file when it starts): name 47 bytes in
  UTF-8, description 511, password 31 (G says 48, 512 and 32 characters), countdown 30000-500000 ms, voting
  10000-30000 ms, ban durations 1-525600 min, report limits 0-999, 0 = off. The port's default is 30100/UDP (G).
- The server did not write this file at start in the runs where it had to make `default_loop.becl` (U).
- Ban sections seen in a live file (U): `auto ban report limits`, `server ban durations`,
  `admin ban durations`, `default ban durations`. `net server config` also has `public address`: the
  host:port players use through a tunnel (G). A local server also took one without a port, without an error (U).
- `log file name` is a filename only, written to the save directory. Empty disables logging.
- `event loop name` has no extension. G says that it has no path either, but `sub/mine` and `sub\mine` load
  `sub/mine.becl` in the save directory, and so does `eventloop load sub/mine` (T, 29 December 2026). With `.becl` it does not
  load. A cup's `event loop` does include `.becl`.

## Event (`.becl`)

Limits (G, except laps): 1024 events per loop, laps 1-250 (U, build 385103: G says 500, the server cuts it),
time limit 1-1440 min, participants 1-24, bots 0-24, reset delay 0-20 s. The server keeps a higher number of
bots in the file (U).

A race as the server saves it with `eventloop save` (U, build 385103):

    {
      "level": [{
        "level id": "track17_1",
        "weather path": "data/property/weather/track17_sunset.weat",
        "weather intent path": "",
        "ai set path": "runtime/career/ai-class-all.aist",
        "game mode id": "bangerrace"
      }],
      "rules": [{
        "laps": 6,
        "time limit": 3,
        "number of teams": 1,
        "max number of participants": 24,
        "flags": "",
        "collecting order": "Collecting Sequential",
        "car reset delay (seconds)": 2,
        "team split (%)": 0,
        "vehicle damage id": ""
      }],
      "car restriction": [],
      "bot count": 8
    }

- The weather in the file is ignored (U, build 385103). The same loop got different weathers on different
  starts, always from the track's own list, and kept them until the server stopped. Adding
  `weather intent path` or leaving out the tags did not change that. No weather intent files were found.
- The `ecnf` tag is only on the first event, and its last number was the number of events (U). Loops with
  a wrong number, the right number and no tag all loaded. `eventloop save` writes a loop without any tags.
- `eventloop save` also writes `weather intent path`, `collecting order`, `team split (%)` and
  `car restriction` for every event (U).
- An empty, missing, made-up or other track's `weather path` loads without an error, and the server picks one (U).
- Each layout's `.evse` file names a `weather/*.weli` list, which holds the weathers it allows (U).
- Race types (U, build 385103, every type on all 47 layouts). The server silently gives a race the layout's
  first type if the layout does not allow the one in the file. An id that no layout has gives "Invalid game
  mode id" in the log; `folkrace` is one.

  | Layouts | Types, the server's own choice first |
  |---|---|
  | Racing (33) | `bangerrace` (Banger Racing), `gauntlet` (Chase) |
  | Derby (5) | `deathmatch` (Deathmatch), `demolitionderby` (Demolition Derby), `lastmanstanding` (Last Man Standing) |
  | Suicide (6) | `suiciderace` (Suicide Racing) |
  | Waypoint (3) | `waypointrace` (Waypoint Race) |

  The names are those in the game's lobby, seen by a player (U, 2026-12-28).

  In the unpacked `.evse` file the uint32 at offset 8
  is 1 for racing and 2 for derby. Suicide and waypoint layouts name their type as
  `data/property/gamemode/<type>.gmde`.
- An empty loop loads, and the event loop is then disabled. If `default_loop.becl` or `server_cup_config.ccnl`
  is missing, the server writes its own at start: 44 races and 6 cups (U). It also makes a missing
  `server_config.scnf`, with its defaults and no log file name. It does not make an event loop with another name:
  the log says that it "doesn't exist!", and the server starts without it. **It then writes its own `default_loop.becl`,
  also over one that is there** (T, 29 December 2026, three starts).
- The server leaves an edited, shortened or empty cup file as it is. A damaged one is left too, and no cup can
  then be started (U).
- `ai_sets/*.aist` have a display name under `VEHICLE_AI_SET_NAME` (U).
- Weather is per track. The number in `track01_2.weat` is the weather variant, not the layout (R).
- AI sets (T): `career/ai-class-all.aist` and the class variants `-a` to `-d` (b and c inferred), or a full
  `data/property/career/ai_sets/...aist` path. The short form `career/ai_sets/...` is rejected.
  U, build 385103: the classes are now `runtime/career/ai-class-all.aist` and `-a` to `-d`. The old names give
  "Invalid AI set path" in the log. For those and for an empty path the server uses
  `runtime/career/ai-class-all.aist`. `data/property/career/ai_sets/singles/<car>.aist` work too, and all bots drive that car.
- 24 cars including bots is a hard cap (T). With 12 bots and room for 4 cars, 4 bots joined (U).
- The bots drove cars of the chosen set (U: muscle, class A). `quickchallenge/qc_demolition_derby.aist` and
  `quickchallenge/qc_folk_racing.aist`, which the shipped cups use, are accepted though the folder does not exist.
- A loop of 1025 races is not read at all ("Too many values. Max=1024"), and the server used its default loop (U).
- Collecting orders (U, 2026-12-29): `Collecting None`, `Collecting Sequential`, `Collecting Random`, `Collecting Free`. `rules`
  printed each as it was in the file, for a waypoint race and for a banger race, and `eventloop save` kept them. Without
  the key it is sequential. Any other value, also an empty one, lower case or a number, makes the server refuse the
  whole file ("Invalid value ... attr=collecting order"). At the start it then used its default loop, and after
  `eventloop load` it stayed on the old one. The command `collectingOrder` takes 0 to 3 in the order above. 4 gave
  sequential. The user played the orders that the app offers, and they look as their names say (U, 2026-12-29).
- Rule flags that the server kept (U, build 385103): `disable car resets`, `disable tuning`, `disable upgrades`,
  `disable wrong way limiter`, `disable class a` to `d`, `disable special vehicles`, `disable off-board camera`.
  It dropped `disable off board camera` and `disable mechanical particle effects`.
  No other lowercase phrase in the exe is kept as a race flag, and none beside the seven known ones as a server flag (U).
- Bots followed the class flags (U, 2026-12-28, 23 bots, all cars as the bot set): only B gave 18 models, only C gave 21
  and only D the School Bus and the Motorhome. The sets `-b` to `-d` gave as many. With all four classes ruled out they
  drove any car.
- No car fits when only class A is allowed (U, 2026-12-28). The bots then drove the cars of their own set, or any car if
  the race also had a `car restriction`. The set `-a` gave RoadSlayer, Bravion, Crusader, Gizmo and Rammer. Whether
  those are class A is not known.
- `disable special vehicles` made no difference to the bots. `disable off-board camera` forces the on-board view (G),
  and did so for a player (U).
- `car restriction` works on a race too, with the same entries as on a cup (U). It overrules the bot cars: with only
  `car01` allowed, all bots drove that car although the bot set was another. With `car09` allowed the bots drove only
  that, also with the School Bus or class D as their set. With the School Bus banned and also their set, they drove other
  cars. With only the School Bus allowed and class D ruled out, they drove any car (U, 2026-12-28).
- With a player on the server (U, one player, 2026-12-28): in a race that allowed only `car25`, the player's Buggy
  was replaced by a Blade, and in the next race without the rule the Buggy was back. `level` kept the rule on
  another track. The game did not let the player pick another car.
- `gauntlet` is the only team race type on the tracks: runners against chasers (U). `team split (%)` is the runners'
  share of the cars, and 0 is the mode's own split. Seen by a player among 12 cars (U, 2026-12-28): 0 gave 6 runners and 6
  chasers, 25 gave 3 and 9. The exe says "Custom events and multiplayer only" about it (R).
  The server cuts what is outside 0-100, and the `team_split` command refuses it. The command takes `auto` too, and
  changes the teams at once: 6 and 6 became 3 and 9 in the lobby (U, one player). Not tried during a race.
- `number of teams` made no difference in `gauntlet`: with 1, 2 and 3 there were 6 runners and 6 chasers (U, 2026-12-28).
- A player saw no teams in a banger race and a deathmatch set to 2 teams (U). `players` does not show teams, not even in
  `gauntlet` (U). `rules` and `team_split` print the settings.
- How car rules add up, seen with bots (U): a cup's car rule overrules the race's bot cars, and the race's own
  `car restriction` is dropped ("Event 0 car restrictions ignored"). Class flags on the race also overrule the bot
  cars. A cup's rule and class flags both apply. If no car is left, bots drive any car.
- Races in a cup, tested with bots only (U, build 27480574, 2026-12-29). Each was a race of the same event loop:
  - A race that allowed only `car09`: outside a cup all bots drove it. In a cup without a car rule they drove any car, also
    with an empty `car restriction` on the cup. So a race's own list is ignored in every cup.
  - A race that ruled out classes A, B and C: the bots drove only class D, in a cup too.
  - In a cup that allowed only `car12` all bots drove it, in a race with a list and in one without.
- The same with one player, who tried other cars in the lobby (U, build 27480574, 2026-12-29). The log names the car that
  the server loads for each player and bot:
  - `ai set path` does nothing to players: with bots on class D the player kept RoadSlayer and could take Crusader.
  - Outside a cup, only `car25` allowed: the player was put in it, and got no other. Classes A to C ruled out: the player
    was put in `motorhome` and could change to `school_bus`.
  - In a cup without a list, the race's own list was ignored: with only `car25` allowed the player took `car06`, and with
    `car01` banned they took `car01`. Classes A to C ruled out held.
  - In a cup that allowed only `car12` the player was put in it, also in races with a list of their own. If that race also
    ruled out classes A to C, no car was left, and the player could take `car08`. In the next race they were back in `car12`.
  - A ban holds for a player too. They had `car01`. When a race outside a cup banned it they were put in `car03`, and when a
    cup banned it in `car09`. They could change to other cars, and never got `car01` while it was banned.
    The game showed it as locked.
  - A player who was put in another car got their last own choice back when a race allowed it.
  - `cup reload` logs "Event N car restrictions ignored" for each race with a list. So the server says it itself.
- An empty `vehicle damage id` became `normal` in banger races, deathmatches and demolition derbies. An empty
  `game mode id` became the track's first race type (U).
- Turning resets off is the flag, not a delay of 0 (R).

## Cup (`.ccnl`)

- `cup start N` and `cup abandon` work on a cup made by this project (T). `car restriction` entries with no
  flag allow only those cars; with `reverse rule` they ban them. Bots follow both rules (U).
- With a player on the server, `cup start` during a cup was refused: the log says "Cannot start a new cup when an
  old cup is active" (U). Without players it switched to the new cup at once (U). A refused start is answered with
  "Failed to start a new cup." (U, seen with an invalid index).
- `cup abandon` at the end of a cup loads the event loop again (T).
- At most 9 cups (G). With 10, or with an unknown start order, the server reads none of them (U).
- If one cup names an event loop that does not exist, no cup can be started (U). The same goes for an empty
  event loop ("has no valid events!") and one with too many different races ("has too many events!"). 66
  different layouts and race types were accepted and 69 were not, 150 races that differ in laps were, and so
  were 1000 equal ones. It may be a limit on the packed size; that is a guess.
- The same file is not always treated the same near that limit (U, 2026-12-28). A loop of 329 races from a website was
  cut to different lengths and read with `cup reload` six times each. 20 to 44 races were always taken. 46, 47 and 48 were
  sometimes refused. 50 to 100 and 329 were always refused. `cup reload` then answers "Failed to load cup config.".
- The server leaves out races on a `level id` that it does not know, and runs the others (U, 2026-12-28).
  In a cup's event loop it logs "Cup 660, event loop '…' has invalid level …!". The number there is that of the race,
  not of the cup (U, 2026-12-29).
- The site splutbot.com says that a cup takes at most 29 races. Cups with 29, 30, 31 and 44 races, of two layouts,
  started, and the server gave all of them as valid for `eventloop select` (U, 2026-12-28). Not tried: playing such a
  cup through, or with players.
- `race settings`: `point distribution`, `flags`, `start order`, `points for best lap time`,
  `points for highest score`, `last race multiplier`. One object in a list.
- The last number of `point distribution` also counts for all positions after it: `3;2;1` is `3;2;1;1;1`. At most
  128 characters (G).
- Start orders: `random`, `points`, `points reversed`, `last race`, `last race reversed`.
- `cup list` in the server config can point to another cup file (G). Tried at the start of local servers (T, 29 December 2026):
  - `save/other.ccnl`, `save/sub/other.ccnl` and a full path with a drive letter load.
  - `other`, `other.ccnl`, `sub/other` and `save/other` do not. The log says "Cup config list '…' doesn't exist!", and the
    server has no cups then.
  - The app always edits `server_cup_config.ccnl`.
  - With another file in use the server still logs that it saved `server_cup_config.ccnl`.
- G says not to use `data/property/...` event loops for community cups. The cups that the server makes itself use them (U).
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
`core/tracks.py` has a pure Python decoder: no `lz4` package, it needs compiling on new Python versions.

All 47 track layouts have a readable name in the server's files, and the game's files give the same
names (U, probe run 2026-12-27).

Other names in the same files (U): `ENVIRONMENT_LOCATION` (country), `ENVIRONMENT_DESCRIPTION`,
`EVENT_DESCRIPTION`, and `WEATHER_NAME` in `weather/*.weat`. `event/order.evol` lists the venues in
order: tag, version, count, then ids as uint32 length plus text.

Shipped event loops (U): each event has the tag `lvlm`, two uint32 values and five texts (track, weather,
weather intent, bot cars, mode). Then comes the tag `urve`, two uint32 values (6 and 1) and nine more: laps, time
limit, teams, max cars, flags (0, or 2 = `disable wrong way limiter`), collecting order (1 = sequential), reset
delay, team split and the length of the damage id. Last are the tag `ercc`, two zeros and the number of bots. This
was compared with what the server runs in five of the seven loops. The mode and damage id are empty in all.

### Values without a file

All readable files of the server were searched for the lists that the app still holds itself (U, 2026-12-28, build
27480574). 130 files over 3 MB, mostly models, terrain and libraries, were left out. Numbers without a label would not
have been noticed.

- No file lists the flags, start orders, collecting orders, roles, ban types or limits.
- No readable file has the names that players see for the race types. Bugbear's telemetry header says Gauntlet where the
  game says Chase. The names in *Event* come from the lobby (U).
- No file lists the ids of the race types. The files of single tracks and `default_event_rotation.becl` name some.
- `telemetry/TelemetryDataFormatPino.h` lists the game's race types by number (R). Besides the seven on the tracks it has
  folk race, time trial, team derby and team deathmatch. Their ids are not known. 26 guesses, such as `folkrace`,
  `timetrial`, `teamderby` and `teamdeathmatch`, were rejected as "Invalid game mode id" (U).
  Its comments give each revision a month: team derby and team deathmatch came in revision 7, December 2026 (R).

### Track maps

All from build 385103 (U):

- Each layout's `.evse` file names a route file, `.tcat`. Suicide layouts name two, one for each direction.
- A route is the tag `csia`, two uint32 values (4 and the number of points) and 64 bytes for each point. A point
  begins with six floats: x, height and z of the left edge, then of the right edge. The rest is not decoded.
- The first route is the main one, and it is closed. After the points of every other route come two uint32
  values: the points of the main route where it leaves and rejoins. That fits all 40 of them.
- Four derby arenas and the inner oval of Speedway have no route there. Their `.tcat` names a `navigation.tnav`
  file that has it.
- From above, x goes right and z goes up. The author has confirmed that the maps are not mirrored.

The game has no usable pictures of the tracks among its loose files (U). Its 4243 `.bmap` files are LZ4 blocks with a
DDS picture inside. By their names they are textures. The 23 that could have shown a track were logos,
backgrounds and terrain masks.

Never write into `data/`. Extra files there cause checksum mismatches and clients cannot join (R).

## Launch options

`--server` (online, listed), `--local-server` (not listed, checks no join addresses) and
`--save-dir=<absolute path>`, which must already exist (G). Also in the exe, untested (R): `--disable-online-server`,
`--disable-eventloop`, `--server-address`, `--use-title-entity`, `--auto-connect`, `--join-tickets`,
`--no-rate-limit`, `--no-logos`, `--show-logos`, `--initial-client-data=`.

G calls `--local-server` LAN only. The author has played on one over the internet (U): the server only stays
out of the server list.

- Steam starts the server through `start_community_server.bat`, which hardcodes its arguments, so
  arguments appended in Steam launch options are lost (U). This launch option bypasses the .bat:
  `bash -c 'exec "${@/start_*_server.bat/Wreckfest2.exe}" --local-server' _ %command%`
- Under Proton a `--save-dir` with spaces in it worked (U, build 385103).
- W: on Windows a quoted `--save-dir` containing spaces fails with "Fatal Error". Use a save
  directory without spaces, or leave the option out and use the default directory.
- `steam_appid.txt` containing `1203190` next to the exe is what other tools use when starting outside Steam.

## Server console

No RCON or network control. Commands are typed into the server's console.

| Command | Effect |
|---|---|
| `shutdown` | Graceful stop, about 2 s (T) |
| `exit`, `quit` | Immediate stop (R) |
| `eventloop list` | Prints the events, counted from 0 (U) |
| `eventloop reload` | Reload the loop, restarts at event 1 and reloads the level (T). Do not use during a cup (T) |
| `eventloop select N` | Jump to event N, 0-based (T) |
| `cup reload` | Reload cups; refused while a cup runs |
| `cup` / `cup start N` | Cup status / start cup N, 1-based (T) |
| `event`, `rules`, `print_config`, `players`, `status`, `version` | Print state |
| `name TEXT`, `description TEXT` | Print or set. `disabled` is taken as a text, so they cannot be emptied (U) |
| `password TEXT` | Answers `Password set to 'TEXT'`; without a text, `Password is set.` (U). Not tried with a player joining |
| `race_end` | Without a race: "can't be executed: Race not started!" (U). During a race it ends the race (U, 2026-12-29, tried by the user) |

Settings changed from the console, on local servers without players (U, build 385103, 2026-12-28):

- `name`, `description`, `password`, `public_address`, `countdown`, `race_director`, `idle_kick`, `race_end_timer` and
  `cup_auto_rotate` write the new value to `server_config.scnf` at once. It is still there after `shutdown`, and the next
  start uses it. No level is loaded again.
- The four flags take `1` and `0`. `race_director 1` and `cup_auto_rotate 1` add their flag. `idle_kick 0` and
  `race_end_timer 0` add their `disabled` flag. They answer nothing.
- `countdown` takes 30 to 500 whole seconds. `45.5` counts as 45. Outside that it answers "Countdown must be in range
  [30 - 500]".
- `password disabled` and `public_address disabled` empty the value.
- Quotes, backslashes, double spaces, ä and emoji arrive unchanged.
- **A typed line is cut after 511 characters** in UTF-16, with the command, without a message. That leaves 499 for a
  description.
- `name` took 506 characters. The limits of the file are not checked here.
- When the server writes the file, it drops flags and keys that it does not know.

Name, password, port and ban settings in the file are read only at startup. Command names are case-sensitive:
`Password` is an unknown command (U).

### Commands in the server's own help

The server writes what it rejects as `Server Error: …`, between `--- Server log started ---` and
`Server Started` for its files. It counts races from 0 there. Each start adds to the same log (U). An unknown
role is the exception: the server ends with code 3 and logs nothing.

`roles` lists each role as ` - name`, also `invalid` and `default`, and then the users with their Steam IDs.
`damage` lists `id: name` (U).

Read from the help texts in the installed `Wreckfest2.exe` on 2026-12-27 (U). Being listed here does not mean that
a command was tried. What was seen of a command is said where its effect is described.

| Group | Commands |
|---|---|
| Server | `version`, `status`, `restart`, `print_config`, `message` (send chat), `show_join_errors` |
| Identity, print or set | `name`, `description`, `password` (`disabled` clears it), `public_address` (host:port of a tunnel, `disabled` clears it) |
| Flags, print or set | `race_director`, `idle_kick`, `race_end_timer`, `cup_auto_rotate` |
| Lobby | `countdown` (seconds), `restart_countdown`, `race_end` (abandon the race without results) |
| Current event | `event`, `rules`, `level` or `track`, `levels` or `tracks`, `weather`, `weathers`, `laps`, `grid_size`, `team_split`, `collectingOrder`, `damage` |
| Bots | `add_bot` or `bot`, `bot_count` or `bots` |
| Players | `players` or `plrs`, `users` or `clients`, `kick` (player id), `ban`, `censor`, `silence` (user id, duration), `pardon` or `unban`, `banlist`, `roles`, `role` |
| Mods | `mods`, `mod_enable`, `mod_disable` |
| Other | `telemetry_player` (whose data goes into the main telemetry packet) |
| `eventloop` | `enable`, `disable`, `load`, `reload`, `create`, `save`, `list`, `inspect`, `next`, `select`, `replace`, `insert`, `remove` |
| `cup` | `start`, `abandon`, `reload` |

Without mods, `mods` answers "No mods in" and the folder `mods` beside `Wreckfest2.exe`. `mod_enable` and `mod_disable`
take a mod's number in that list. A new mod starts disabled, and mods load only at startup, so `restart` after a
change (G). Not tried with a mod.

`eventloop` also counts its index from 0 in its error texts.

Tested on a local server without players (U, build 385103, 2026-12-27):

- `eventloop next`, `eventloop select N` and `level <track id>` load the track at once. The log shows
  `Loading level` and `Level loaded`.
- `level` keeps the rules and the bot cars, but gives a derby layout a derby race type (seen with a banger race).
- `level` also sets a weather for the track. The log shows no rules change, unlike for `eventloop`.
- `eventloop next` after `level` went on from the loop's own position.
- An unknown track id or an index outside the loop changes nothing, and the log says nothing.
- `eventloop select N` changes nothing after `eventloop disable`.
- During a cup, `eventloop select` and `next` use the cup's own races, and an index outside them is answered with
  "Invalid index 2! Valid index values are [0-1]". `eventloop reload` loads the event loop's race and `level` loads
  its track, both with the cup still active. `cup` answers "Cup is active." or "Cup is inactive." (U).
- `weather <id>` changes the weather at once, also when it is sent right after `level`. It lasts until the next
  track is loaded. The id is the name of a `.weat` file from the layout's list, without the extension.
- `laps`, `bots`, `grid_size` and `damage` with a value change the current race. `event`, `rules` and `bots` print it.
- `message TEXT` reached the server's chat, also with quotes and ä. The log then has
  `29-12-2026 13:36:22.866: Chat: ?? (id: 0): TEXT`. Lines of the server have the same time, followed by the text.
  The console shows the chat too, with the time only, also between a command and its answer. A message can have 128
  characters ("Message too long! (200/128)").
- If the game port is in use, the log has `Server Error: Failed to start server!` (Proton, 29 December 2026).
- These commands did not change the event loop file.

Editing the event loop from the console, on a server without players (U, 2026-12-28):

- `eventloop replace` puts the current race, with the changes made to it, in its place in the loop. `insert N` adds the
  current race at N, and `remove N` removes one. None of them loads a level.
- Nothing is written until `eventloop save`, or `eventloop save NAME` for a copy.
- `eventloop create NAME` switches to an empty loop, and makes no file.
- There is no command for a race's time limit, flags, bot cars or allowed cars, and none to move a race.

### Set only in the game's lobby

Seen by one player on a local server, and in its log (U, 2026-12-28):

- *Opponents* is the bot cars (`ai set path`), not `car restriction`. A choice changed the cars of the bots at once. The
  player kept theirs and could take another one. `eventloop select` brought back the bot cars of the race that it loaded.
- Bot difficulty (*Expert* was tried) stayed in the lobby's menu after `eventloop select`. That the bots drove
  accordingly was not checked.
- The log names neither of the two. A new choice of bot cars shows only as new `Car N (...) loaded` lines.
- No way was found to set the difficulty from outside. The guide, `help`, `rules` and `print_config` do not have it.
  `eventloop save` drops `ai difficulty` from an event loop, also inside `rules` and `level`. Hosting guides that name
  an `ai_difficulty` line seem to mean the first Wreckfest.

Files changed while the server runs, on local servers without players (U, 2026-12-28):

- `eventloop load NAME` switches to that event loop and loads its first race. The server writes the name to
  `server_config.scnf` at once, and it is still there after a stop. An unknown name changes nothing, without a message.
- `eventloop reload` with an empty event loop, or without the file, loads no level. The server keeps running. Without the
  file it logs "Event loop 'save/NAME.becl' doesn't exist!" and does not make a new one.
- `cup reload` answers "Cup config reloaded." and does not interrupt the race. During a cup it answers "Failed to load cup
  config."
- An edited event loop that is not in use changes nothing: no level is loaded and nothing is logged. The server reads
  the file at the next `eventloop load`, also if it had loaded that event loop before.
- The event loops of the cups are read at the start and by `cup reload`. Without it a cup starts with the old races.
- After `cup reload` a cup also starts with the edited races of its event loop.
- An event loop that is not in use can be renamed or deleted. `eventloop next` went on, and nothing was logged. A cup whose
  file was gone still started and went on to its second race. `cup reload` then took the new name (U, 2026-12-30).
- Edited event loops and cups were byte for byte the same after `shutdown`, also without a reload. An edited event loop
  was the same after the server was killed. The next start used them.

`cup reload` takes an edited cup file, but not during a cup. `eventloop reload` takes an edited loop, and loads its first
race at once. The server left edited cup and loop files alone, also at shutdown, but wrote over an edited
`server_config.scnf`. The guide says to stop the server before any edit. The app does that for all files but event loops and cups.

During a race with players, `eventloop reload` read the event loop but loaded no level: the log had "Rules changed" and
"Event loop 'default_loop' loaded.", and the race went on. After "Race Abandoned" the same command loaded the first race
(U, 2026-12-29, one case). Not known: which race comes next if the race is driven to its end.

During a race with a player, `eventloop select` changes nothing and is answered with "Level change not currently
allowed!" (U, 2026-12-28).

## Console control on Linux

Tested on 2026-12-27 with build 385103 and Proton-CachyOS 11.0-100, `--local-server` (U):

- The server starts outside Steam with `proton run` or `proton runinprefix`, `SteamAppId=1203190`,
  `STEAM_COMPAT_DATA_PATH` and `STEAM_COMPAT_CLIENT_INSTALL_PATH`. Steam was running. It was ready in about 3.5 s.
- The server opens a console of its own. A pseudo-terminal around Proton therefore gets no output, and
  what is typed into it does not reach the server.
- A small Windows program run in the same prefix with `proton runinprefix` can type into that console:
  `AttachConsole`, open `CONIN$`, `WriteConsoleInputW`. A command took about 0.2 s.
- `shutdown` sent this way ended the server in 1.1 s with exit code 0.
- What is typed before the server has started is dropped without an error. `shutdown` was lost 7 times of 7 when typed up to
  2 s after the process appeared, and worked after 3 s and when sent again (U, 2026-12-28, local servers). When the
  server takes it, it answers "Requesting shutdown..." and logs "Shutdown requested".
- While the server runs, its log can be read and copied, but not renamed or emptied by a Windows program (U, under
  Proton). Emptied from Linux, the server went on writing to it. Renamed from Linux, it went on in the renamed file.
- When a player comes or goes the log has `Player joined: 9, NAME (id: STEAM_ID)` and `Player left: 9, …`. The number is
  the player id. Each join had its leave in 52 starts of the author's servers, also after a kick and a lost connection
  (U, December 2026). Bots have other lines.
- Loading a track with 24 bots added about 2 KB to the log (U).
- An online server logged "Server is reachable from public network." within 2.5 s of its start, and then "Server address set
  to:" (U, three starts). With a port that was not forwarded, the first line was missing and the second was there (U,
  one start). Local servers log neither. "Server is unreachable." in the exe stands among connection errors (R).
- A few seconds later online servers logged "Router port forwarding using UPnP unavailable. Use manual port forwarding
  if needed." The exe also has "Router port forwarded using UPnP." (R, not seen).
- Events go to the log file when `log file name` is set. Replies to commands do not: they are only on
  the console's screen, which the same kind of program can read (`ReadConsoleOutputCharacterW`). New text
  does not clear what was under it, so the helper empties the screen first.
- The server makes its console with `AllocConsole`. Started with `STARTF_USESHOWWINDOW` and `SW_HIDE`, its
  window stays hidden, and commands and reading work the same.
- `print_config` was seen to print the config as JSON. Treat its output as holding the password.

Starting, console commands, a track change and stopping were tested with Proton Experimental 11.0-20261221, Proton
Hotfix 20261207-2, Proton-CachyOS 11.0-20261204 and Proton-Wineland 11.0-20261222 (U).

A server drops console commands that are typed before its log says `Server Started`, without an answer (T, 29 December
2026). With `--local-server` that line comes at once. With `--server` it came 5 seconds after the start of the log, after
the server had asked the router about UPnP (the author's log, 29 December 2026).

The author has run the app with the real server on Windows, also with one that Steam started (29 December 2026). One that
Steam started with Proton works too (the author, 29 December 2026).

With `--server` under Proton the log has "PlayFab: Failed to register for app state change notifications
(hr=0x80070078)" at start (U). The code is Windows' "not implemented". The server went on to log "Server is reachable
from public network." and "Server Started". What does not work without it is not known. The notice shows the error
and says that Proton lacks the function.

## Roles and bans

`server_privilege.sprv` holds `roles` and `bans`. The formats below were written by the server itself after
console commands with made-up IDs (T).

- Role: `platform id` (Steam ID as a number), `role`. The roles are `admin`, `moderator` and `vip` (U, the
  `roles` command, build 385103). With any other role in the file, such as `leader`, the server does not start.
- Ban: `banned id`, `last moderator id` (0 for the server), `unban time point` (milliseconds since 1970),
  `times banned`, `ban type` (`suspended`, `silenced` or `censored`).
- 18446744073709551615 (2^64 - 1) as the time means permanent.
- Console: `ban <id>,<minutes>`, with a comma. A space instead of the comma gives a permanent ban.
  `silence`, `censor` and `role <id>,<role>` take the same form.
- `role <id>,default` takes a role away and removes the entry. The file is written at once. A banned user can be
  given a role, and stays banned (U).
- `ban`, `silence` and `censor` all take away the user's role (U, 2026-12-28, made-up IDs).
- A milder ban than the one the user has is refused: "Ban ignored. User already has a worse ban type. Pardon first."
  `ban` replaces a silence, and `pardon <id>` keeps the entry with its number of bans (U).
- `ban` took any number as an ID, also `3`, so a player id in its place bans nobody (U).
- `users` lists player id, name, Steam ID, role and status, without bots. `players` lists the bots too, with their cars,
  but no Steam IDs. The format of a row was read from the exe (R), and the app listed a real player with it (U).
- `kick` takes the player id. With an unknown id it gave no answer (U).
- With one real player (U, 2026-12-28): `kick` worked, and they could join again. `ban` also kicked them. `censor` and
  `silence` left them on the server. A ban of 1 minute ended on time although the server was restarted meanwhile.
- `pardon` answers "<id> unbanned" and writes the file at once, with the current time as the end of the ban. An id
  without a ban gets no answer (U).

## Telemetry

Tried on 2026-12-29 with local servers under Proton (U). The app does not use it.

- The dedicated server sends UDP packets if both `udp[].enabled` and `server[].enabled` in `telemetry/config.json` are 1.
  With only the first it sent next to nothing. The file was there before the server started. A change while it
  runs was not tried.
- The format is in the server's `telemetry/TelemetryDataFormatPino.h` (R). The main packet came about 62 times a second,
  damage 2 times and the names once.
- In the lobby it had the right track id, track name, laps and time limit, also after `laps 7` and `eventloop next`. The race
  type and damage were 255, which is "other". A race was not tried.
- The header has no weather, number of bots, share of runners or Steam IDs (R).
- For comparison, a console command took 0.6 to 0.8 s. *Current race* took 1.85 s then, and about 0.6 s since it asks
  everything in one go.
