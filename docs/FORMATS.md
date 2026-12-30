# The Wreckfest 2 server: files, console and behaviour

Facts only, no code taken from other projects.

| Looking for | Read |
|---|---|
| Where files are, and when the server reads and writes them | [Installation](#installation), [Files](#files-in-the-save-folder) |
| Settings, limits and flags of the server | [Server config](#server-config-scnf) |
| Fields, race types, cars and limits of a race | [Event loop](#event-loop-becl) |
| Points, races and limits of a cup | [Cup](#cup-ccnl) |
| Roles and bans | [Roles and bans](#roles-and-bans-sprv) |
| Names, weathers and maps in the server's own files | [Game data](#game-data) |
| Command line | [Launch options](#launch-options) |
| Commands, and what they do while the server runs | [Server console](#server-console) |
| Lines of the log | [The log](#the-log) |
| Typing commands from a program | [Console control on Linux](#console-control-on-linux) |

## Sources

Each fact has a letter for where it comes from.

| Letter | Source |
|---|---|
| **G** | The official guide by Bugbear, `SERVER_CONFIG_GUIDE.pdf` in the game's folder. The author's copy is in `docs/reference/`, which git ignores |
| **T** | Tested on a live server: by the wf2s project (Windows, Steam build 25956988, October 2026), or by this one where a date in December or build 385103 is given |
| **R** | Read from game files or texts in the exe |
| **W** | From WSM2, not independently confirmed |
| **U** | Seen on this project's own Linux and Proton setup, December 2026 |

The game changes between builds. When a source conflicts with the installed game, the game wins. "Without players" and "with one
player" say who was on the server.

### Where the sources disagree

| Topic | Sources | What the app does |
|---|---|---|
| Separator for multiple **event rule** flags | G: spaces. T, and U with G's own example of three classes (2026-12-30): only `\|` works; spaces, commas or upper case drop ALL flags silently | Writes ` \| ` |
| Separator for multiple **server** flags | G and W: spaces. U, build 385103: ` \| ` keeps two flags through `print_config` and shutdown; with spaces the server dropped them all | Writes ` \| ` |
| Damage ids | G: `damage_race`, `damage_derby`. R and U (the `damage` command, build 385103): `normal`, `realistic`, `wrecker`; empty becomes `normal`. Other values load without an error, and G's two run as `normal` (U, 2026-12-30). `data/property/settings/damage_settings_list.vdsl` holds the ids and names (U) | Offers what the file lists |
| `race end timer disabled` | G. W writes `race timer disabled`. U, build 385103: the server keeps G's | Writes G's |
| Default report limits | G: 4, 8 and 12. The server writes 2, 4 and 8 (U, 2026-12-30) | Uses the server's |
| Bot cars `career/ai-class-all.aist` | G, also in its example. The server calls it invalid and uses `runtime/career/ai-class-all.aist` (U, 2026-12-30) | Writes the `runtime/` path |
| `folkrace` | G lists it as a race type. The server rejects it (U). G leaves out `gauntlet`, `demolitionderby` and `lastmanstanding` | Offers the seven that work |
| Several cars allowed | G: a car must satisfy every entry. With `car01` and `car09` allowed the bots drove both, in a race and in a cup. Several bans all hold (U, 2026-12-30) | Allows several |
| Cup loops and other loops | G: treated the same. In a cup a race's own cars are ignored, and too many different races are refused (U) | Says so on the cup |
| The mod list | G: `modlist.mods`, not JSON. The server writes `modlist.json`, which is JSON (U, 2026-12-30) | Exports both |

To read flags, accept either separator by matching known tokens, and keep unknown text unchanged. A single flag needs no separator,
so it is safe in every case.

## Installation

- App IDs: game 1203190, dedicated server 3519390 (U). Both programs are named `Wreckfest2.exe`.
- The Steam library can be outside `$HOME` (U).
- Under Proton the server has its own prefix (U). The save folder is
  `<library>/steamapps/compatdata/3519390/pfx/drive_c/users/steamuser/AppData/Local/Wreckfest 2/`. The guide says `WF2`; that is not
  what this build used. On Windows it is `%LOCALAPPDATA%\Wreckfest 2` (U, 30 December 2026: the server filled the folder there).
- Under Proton the server's argv[0] is `S:\common\Wreckfest 2 Dedicated Server\Wreckfest2.exe`, and the game client's is
  `S:\common\Wreckfest 2\Wreckfest2.exe` (U).
- Never write into the server's `data/`. Extra files there cause checksum mismatches, and clients cannot join (R).

## Files in the save folder

| File | Content |
|---|---|
| `server_config.scnf` | JSON. Identity, port, timers, event loop pointer, ban policy |
| `server_cup_config.ccnl` | JSON. `{"cups": [...]}` |
| `<name>.becl` | JSON. `{"events": [...]}` |
| `server_privilege.sprv` | JSON. `roles` and `bans` |
| `telemetry/config.json` | JSON (W). Not used by the app, see [Telemetry](#telemetry) |
| `modlist.json` | JSON. `{"loadOrder": []}` without mods (U, 2026-12-30). The older `modlist.mods` is not JSON (G); the server left one as it was and made `modlist.migrated` |

### Format

- The files are UTF-8 JSON (G).
- Nested sections are lists holding one object: `"net server config": [ {...} ]`.
- Unknown flag tokens are silently ignored (G), and gone when the server writes the file (U).

### Damaged files

G says that the server refuses to start with malformed JSON. Tried at the start of local servers (U, 2026-12-30):

| Damaged file | What the server does |
|---|---|
| `server_config.scnf` | Does not start. It ends with code 0 and makes no log |
| An event loop | Starts. **It writes its own races into `default_loop.becl`**, also when another event loop is the damaged one, which stays as it is. Text in place of a number does the same |
| `server_cup_config.ccnl` | Starts without cups. The file stays |
| `server_privilege.sprv` | Hangs right after it opens its log. The file stays |

For event loops and cups the log names the file and the line. It named the field only for the wrong number.

### The `bbmeta` tag

A type and version tag on each object. In a list only the first entry has one, and it ends in the number of entries (U), though one
live file had `ssrl v0 n2` with a single role.

- Most files work without it: wf2s starts servers from files without tags, and this project loaded event loops and cups without
  them (T).
- **`server_privilege.sprv` needs it** (T, build 385103). The server hangs right after it opens its log if the first role or the
  first ban has no tag. Both `ssrl v0 n<count>` and `sban v0 n<count>` load.

### When the server reads and writes them

It reads the files at startup. G says that it overwrites them on shutdown. That is not so in build 385103 (U): on a local server, edits
made to all four files while it ran were still there after `shutdown`.

| File | Written |
|---|---|
| `server_config.scnf` | At start, and after `name`, `countdown`, `idle_kick` and the other commands under [Settings from the console](#settings-from-the-console) |
| `server_privilege.sprv` | After `ban` and `role` |
| An event loop | After `eventloop save` |

`laps`, `damage`, `level`, `eventloop next` and cups write nothing.

### Missing files

- If `default_loop.becl` or `server_cup_config.ccnl` is missing, the server writes its own at start: 44 races and 6 cups (U).
- It also makes a missing `server_config.scnf`, with its defaults and no log file name (U).
- A save folder with only that file in it is accepted at the very first start, also in a Proton prefix that does not exist yet (T,
  30 December 2026).
- If that file has only some keys, the server uses defaults for the others, and does not always write them into the file (T,
  30 December 2026).
- It does not make an event loop with another name. The log says that it "doesn't exist!", and the server starts without it. **It then
  writes its own `default_loop.becl`, also over one that is there** (T, 29 December 2026, three starts).
- It did not write `server_config.scnf` at start in the runs where it had to make `default_loop.becl` (U).
- An edited, shortened or empty cup file stays as it is. A damaged one is left too, and no cup can then be started (U).

## Server config (`.scnf`)

### Flags

`flags` holds multi-word tokens. Write ` | ` between them.

| Flag | Effect |
|---|---|
| `leader enabled` | Turns on the race director (G). The server's help calls it an "auto-assigned" role (U). The first player to join gets it and can change tracks, modes and rules (U, 2026-12-28) |
| `idle kicker disabled` | Without it, players who are inactive for 60 s from the race start are kicked (G) |
| `race end timer disabled` | Without it, a timeout runs once the first human player finishes (G) |
| `event loop disabled` | No event loop is used: the server started on `track17_1`, which was not in it. `eventloop next` and `select` do nothing until `eventloop enable`, which also removes the flag (U, 2026-12-30). G says only that it does not advance by itself |
| `hide default user liveries` | Hides the custom liveries of players without a role. Admins can still show them (G) |
| `cup auto rotate` | After the last cup the first starts again. An empty server abandons its cup, and starts the next one when a player joins (G) |
| `disable auto-admin` | Without it, the server makes the Steam account that launched it an admin on its first run. It does so once per server, and leaves a role that is already saved for that account as it is |

### Limits

Build 385103 cuts what is outside them, and writes the file when it starts (U).

| Value | Limit |
|---|---|
| Name | 47 bytes in UTF-8. G says 48 characters |
| Description | 511 bytes. G says 512 characters |
| Password | 31 bytes. G says 32 characters |
| Countdown | 30000-500000 ms |
| Voting time | 10000-30000 ms |
| Ban durations | 1-525600 min |
| Report limits | 0-999, 0 = off |
| Port | The default is 30100/UDP (G) |

### Other keys

- Ban sections seen in a live file (U): `auto ban report limits`, `server ban durations`, `admin ban durations`,
  `default ban durations`.
- `public address` in `net server config` is the host:port that players use through a tunnel (G). A local server also took one without
  a port, without an error (U). G says that the console reports a bad one; a local server did not (U, 2026-12-30). Not tried online.
- `log file name` is a file name only, written to the save folder. Empty disables logging.
- `event loop name` has no extension; with `.becl` it does not load. G says that it has no path either, but `sub/mine` and `sub\mine`
  load `sub/mine.becl` in the save folder, and so does `eventloop load sub/mine` (T, 29 December 2026).
- `cup list` can point to another cup file (G). See [Which file is used](#which-file-is-used).

## Event loop (`.becl`)

### Fields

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

- `eventloop save` always writes `weather intent path`, `collecting order`, `team split (%)` and `car restriction`, and no tags (U).
- The `ecnf` tag is only on the first event, and its last number was the number of events. Loops with a wrong number, the right number
  and no tag all loaded (U).
- Turning resets off is the flag, not a delay of 0 (R).

### Limits

G, except where marked.

| Value | Limit |
|---|---|
| Events in a loop | 1024. A loop of 1025 is not read at all ("Too many values. Max=1024"), and the server used its default loop (U) |
| Laps | 1-250. G says 500, the server cuts it (U, build 385103) |
| Time limit | 1-1440 min |
| Participants | 1-24. 24 cars including bots is a hard cap (T) |
| Bots | 0-24. The server keeps a higher number in the file (U). With 12 bots and room for 4 cars, 4 bots joined (U) |
| Reset delay | 0-20 s |

An empty loop loads, and the event loop is then disabled (U).

For values that are missing in the file the server uses 3 laps, 3 minutes, 24 participants, no bots, a reset delay of 2 s, team split 0,
sequential order and damage `normal` (U, 2026-12-30, tried with banger race, deathmatch and Chase).

### Race types

Tried in build 385103 with every type on all 47 layouts (U).

| Layouts | Types, the server's own choice first |
|---|---|
| Racing (33) | `bangerrace` (Banger Racing), `gauntlet` (Chase) |
| Derby (5) | `deathmatch` (Deathmatch), `demolitionderby` (Demolition Derby), `lastmanstanding` (Last Man Standing) |
| Suicide (6) | `suiciderace` (Suicide Racing) |
| Waypoint (3) | `waypointrace` (Waypoint Race) |

- The names are those in the game's lobby, seen by a player (U, 2026-12-28).
- The server silently gives a race the layout's first type if the layout does not allow the one in the file, or if it is empty.
- An id that no layout has gives "Invalid game mode id" in the log; `folkrace` is one.
- In the unpacked `.evse` file the uint32 at offset 8 is 1 for racing and 2 for derby. Suicide and waypoint layouts name their type as
  `data/property/gamemode/<type>.gmde`.

### Weather

- The weather in the file is ignored (U, build 385103). The same loop got different weathers on different starts, always from the
  track's own list, and kept them until the server stopped. Adding `weather intent path` or leaving out the tags did not change that. No
  weather intent files were found.
- An empty, missing, made-up or other track's `weather path` loads without an error, and the server picks one (U).
- Each layout's `.evse` file names a `weather/*.weli` list, which holds the weathers it allows (U).
- Weather is per track. The number in `track01_2.weat` is the weather variant, not the layout (R).

### Rule flags

The server kept these (U, build 385103):

- `disable car resets`, `disable tuning`, `disable upgrades`, `disable wrong way limiter`
- `disable class a` to `d`, `disable special vehicles`
- `disable off-board camera`, which forces the on-board view (G), and did so for a player (U)

It dropped `disable off board camera` and `disable mechanical particle effects`. No other lowercase phrase in the exe is kept as a race
flag, and none beside the seven known ones as a server flag (U).

### Damage

An empty `vehicle damage id` became `normal` in banger races, deathmatches and demolition derbies (U).

### Waypoint order

`collecting order` takes `Collecting None`, `Collecting Sequential`, `Collecting Random` and `Collecting Free` (U, 2026-12-29).

- `rules` printed each as it was in the file, for a waypoint race and for a banger race, and `eventloop save` kept them. Without the key
  it is sequential.
- **Any other value makes the server refuse the whole file**, also an empty one, lower case or a number ("Invalid value ...
  attr=collecting order"). At the start it then used its default loop, and after `eventloop load` it stayed on the old one.
- The command `collectingOrder` takes 0 to 3 in the order above. 4 gave sequential.
- The user played the orders that the app offers, and they look as their names say.

### Teams

`gauntlet` is the only team race type on the tracks: runners against chasers (U).

- `team split (%)` is the runners' share of the cars, and 0 is the mode's own split. Seen by a player among 12 cars (U, 2026-12-28): 0
  gave 6 runners and 6 chasers, 25 gave 3 and 9. The exe says "Custom events and multiplayer only" about it (R).
- The server cuts what is outside 0-100, and the `team_split` command refuses it. The command takes `auto` too, and changes the teams at
  once: 6 and 6 became 3 and 9 in the lobby (U, one player). Not tried during a race.
- `number of teams` made no difference: with 1, 2 and 3 there were 6 runners and 6 chasers (U, 2026-12-28).
- A player saw no teams in a banger race and a deathmatch set to 2 teams (U).
- `players` does not show teams, not even in `gauntlet`. `rules` and `team_split` print the settings (U).

### Cars in a race

Three things choose the cars:

| Field | For whom |
|---|---|
| `ai set path` | Bots only |
| `car restriction` | Bots and players. The same entries as on a cup |
| `disable class a` to `d` in `flags` | Bots and players |

How they add up (U):

- `car restriction` and class flags overrule the bot cars.
- A race's own `car restriction` is ignored in every cup. See [Cars in a cup](#cars-in-a-cup).
- **If no car is left, bots drive any car.**

#### Bot cars

- The bots drove cars of the chosen set (U: muscle, class A).
- The classes are `runtime/career/ai-class-all.aist` and `-a` to `-d` (U, build 385103). The old names
  `career/ai-class-all.aist` and `-a` to `-d` (T; b and c inferred) now give "Invalid AI set path" in the log. For those and for an empty
  path the server uses `runtime/career/ai-class-all.aist`.
- A full `data/property/career/ai_sets/...aist` path works. The short form `career/ai_sets/...` is rejected (T).
- With `data/property/career/ai_sets/singles/<car>.aist` all bots drive that car (U).
- `quickchallenge/qc_demolition_derby.aist` and `quickchallenge/qc_folk_racing.aist`, which the shipped cups use, are accepted though the
  folder does not exist (U).
- `ai_sets/*.aist` have a display name under `VEHICLE_AI_SET_NAME` (U).

#### Classes

Tried with 23 bots and all cars as the bot set (U, 2026-12-28):

- Only B gave 18 models, only C gave 21 and only D the School Bus and the Motorhome. The sets `-b` to `-d` gave as many.
- With all four classes ruled out they drove any car.
- **No car fits when only class A is allowed.** The bots then drove the cars of their own set, or any car if the race also had a
  `car restriction`. The set `-a` gave RoadSlayer, Bravion, Crusader, Gizmo and Rammer. Whether those are class A is not known.
- `disable special vehicles` made no difference to the bots.

#### Allowed cars

Tried with bots (U, 2026-12-28):

- With only `car01` allowed, all bots drove that car although the bot set was another. With `car09` allowed the bots drove only that,
  also with the School Bus or class D as their set.
- With the School Bus banned and also their set, they drove other cars.
- With only the School Bus allowed and class D ruled out, they drove any car.

#### With a player

Tried by one player (U, 2026-12-28, and build 27480574 on 2026-12-29). The log names the car that the server loads for each player and bot.

- `ai set path` does nothing to players: with bots on class D the player kept RoadSlayer and could take Crusader.
- Only `car25` allowed: the player's Buggy was replaced by a Blade, and they got no other car. In the next race without the rule the Buggy
  was back. `level` kept the rule on another track.
- Classes A to C ruled out: the player was put in `motorhome` and could change to `school_bus`.
- `car01` banned while they had it: they were put in `car03`. They could change to other cars, and never got `car01`. The game showed it as
  locked.
- A player who was put in another car got their last own choice back when a race allowed it.

## Cup (`.ccnl`)

### Which file is used

`cup list` in the server config can point to another cup file (G). Tried at the start of local servers (T, 29 December 2026):

- `save/other.ccnl`, `save/sub/other.ccnl` and a full path with a drive letter load.
- `other`, `other.ccnl`, `sub/other` and `save/other` do not. The log says "Cup config list '…' doesn't exist!", and the server has no
  cups then.
- With another file in use the server still logs that it saved `server_cup_config.ccnl`.

The app always edits `server_cup_config.ccnl`.

### Event loop of a cup

- `event loop` includes `.becl` and is relative to the save folder (`my.becl`, `sub/my.becl`). A `save/` prefix is rejected (T).
- Shipped cups use `data/property/settings/cup/<name>.becl`. G says not to use `data/property/...` event loops for community cups. The
  cups that the server makes itself use them (U).

### Points and start order

- `race settings` is a list with one object: `point distribution`, `flags`, `start order`, `points for best lap time`,
  `points for highest score`, `last race multiplier`.
- The last number of `point distribution` also counts for all positions after it: `3;2;1` is `3;2;1;1;1`. At most 128 characters (G).
- G gives 0-1000 for the two bonuses and 1-4 for the multiplier. `cup reload` took values outside these, 200 characters and letters as points
  without a message (U, 2026-12-30). What the server then counts is not known.
- Start orders: `random`, `points`, `points reversed`, `last race`, `last race reversed`.

### What makes the server refuse cups

One bad cup stops all of them (U):

- more than 9 cups (G). With 10 the server reads none of them
- an unknown start order. It reads none of them either
- an event loop that does not exist
- an empty event loop ("has no valid events!")
- an event loop with too many different races ("has too many events!")

### How many races

It may be a limit on the packed size; that is a guess (U).

| Races | Result |
|---|---|
| 66 different layouts and race types | Accepted. 69 were not |
| 150 races that differ in laps, 1000 equal ones | Accepted |
| 20 to 44, cut from a loop of 329 from a website | Always taken |
| 46, 47 and 48 of the same loop | Sometimes refused |
| 50 to 100 and 329 of the same loop | Always refused |

- The cut loops were read with `cup reload` six times each (2026-12-28). A refusal is answered with "Failed to load cup config.".
- The site splutbot.com says that a cup takes at most 29 races. Cups with 29, 30, 31 and 44 races, of two layouts, started, and the server
  gave all of them as valid for `eventloop select` (U, 2026-12-28). Not tried: playing such a cup through, or with players.

### Unknown tracks

The server leaves out races on a `level id` that it does not know, and runs the others (U, 2026-12-28). In a cup's event loop it logs
"Cup 660, event loop '…' has invalid level …!". The number there is that of the race, not of the cup (U, 2026-12-29).

### Cars in a cup

- An entry is `{"allowed car type": "motorhome", "flags": "reverse rule"}`. Without a flag only those cars are allowed; with
  `reverse rule` they are banned. Bots follow both (U).
- Car ids are the folder names in `<server>/data/vehicle/`, except `shared` (R).
- The same car in the list several times is taken without an error, and the ban holds (U, 2026-12-30, five times, outside a cup).
- **A race's own list is ignored in every cup**, also when the cup has no rule or an empty `car restriction`. The server logs "Event N car
  restrictions ignored" for each race with a list, also at `cup reload` (U). It comes for every cup at each start. The app does not report it as a
  problem.
- Class flags of a race count in a cup too, together with the cup's rule (U).

Tried with bots only (U, build 27480574, 2026-12-29), each with a race of the same event loop:

- A race that allowed only `car09`: outside a cup all bots drove it. In a cup without a car rule they drove any car.
- A race that ruled out classes A, B and C: the bots drove only class D, in a cup too.
- In a cup that allowed only `car12` all bots drove it, in a race with a list and in one without.

The same with one player:

- In a cup without a list, with a race that allowed only `car25`, the player took `car06`. With `car01` banned by the race they took
  `car01`. Classes A to C ruled out held.
- In a cup that allowed only `car12` the player was put in it, also in races with a list of their own.
- If that race also ruled out classes A to C, no car was left, and the player could take `car08`. In the next race they were back in
  `car12`.
- When a cup banned their `car01`, they were put in `car09`.

### Starting and ending

- `cup start N` and `cup abandon` work on a cup made by this project (T).
- With a player on the server, `cup start` during a cup was refused: the log says "Cannot start a new cup when an old cup is active".
  Without players it switched to the new cup at once (U).
- A refused start is answered with "Failed to start a new cup." (U, seen with an invalid index).
- `cup abandon` at the end of a cup loads the event loop again (T).
- In the middle of a cup it does that too. While that track loads, `eventloop select N` is answered with "Level change not currently
  allowed!" (T, and U on Windows). `eventloop reload`, `cup reload` and `cup start N` work at once (T).
- While a track of the cup itself loads, `cup abandon` is answered with "Cup abandoning is pending." and the cup ends when that is done.
  Until then `cup` says that it is active (T).
- During a cup `eventloop select N` counts the cup's own races (T).
- `level` works during a cup, and the cup goes on (T, without players).

## Roles and bans (`.sprv`)

`server_privilege.sprv` holds `roles` and `bans`. The formats below were written by the server itself after console commands with made-up
IDs (T).

### Entries

- **Role:** `platform id` (Steam ID as a number), `role`. The roles are `admin`, `moderator` and `vip` (U, the `roles` command, build 385103).
  `default` means no role. The server starts with it in the file too, and `roles` lists the user with it (U, 2026-12-30).
- **Other roles in the file** (U, 2026-12-30, each tried at least twice):
  - `mod` and `boss`: the server hangs right after it opens its log, also with valid entries before or after.
  - `leader` and `invalid`: as the last entry the server ends with code 3 and logs nothing. With a valid entry after it the server starts, and
    drops the wrong one.
- **Ban:** `banned id`, `last moderator id` (0 for the server), `unban time point` (milliseconds since 1970), `times banned`, `ban type`
  (`suspended`, `silenced` or `censored`).
- 18446744073709551615 (2^64 - 1) as the time means permanent.

### Commands

| Command | What it does |
|---|---|
| `role <id>,<role>` | Gives a role. The file is written at once. A banned user can be given one, and stays banned (U) |
| `role <id>,default` | Takes the role away and removes the entry |
| `ban <id>,<minutes>` | With a comma. A space instead of the comma gives a permanent ban |
| `silence`, `censor` | Take the same form as `ban` |
| `pardon <id>` | Answers "<id> unbanned" and writes the file at once, with the current time as the end of the ban. The entry stays with its number of bans. An id without a ban gets no answer (U) |
| `kick` | Takes the player id. With an unknown id it gave no answer (U) |
| `users` | Lists player id, name, Steam ID, role and status, without bots |
| `players` | Lists the bots too, with their cars, but no Steam IDs |

The format of a row was read from the exe (R), and the app listed a real player with it (U).

### Behaviour

- `ban`, `silence` and `censor` all take away the user's role (U, 2026-12-28, made-up IDs).
- A milder ban than the one the user has is refused: "Ban ignored. User already has a worse ban type. Pardon first." `ban` replaces a
  silence (U).
- `ban` took any number as an ID, also `3`, so a player id in its place bans nobody (U).
- With one real player (U, 2026-12-28): `kick` worked, and they could join again. `ban` also kicked them. `censor` and `silence` left them on
  the server. A ban of 1 minute ended on time although the server was restarted meanwhile.

## Game data

Under `<server>/data/property/`:

| Files | Content |
|---|---|
| `event/trackNN/*.evse` | Track layouts. Ignore `menutrack` |
| `event/order.evol` | The venues in order: tag, version, count, then ids as uint32 length plus text (U) |
| `weather/*.weat`, `weather/*.weli` | Weathers, and those allowed per track |
| `career/ai_sets/**/*.aist` | Bot cars |
| `settings/cup/*.becl` | Event loops of the shipped cups |

### Packed files

These shipped files are binary, including `.becl` and `default_event_rotation.becl`, so do not json.load them (R).

- A 20-byte header, with the payload length as a little-endian uint32 at offset 12. Then one LZ4 block from offset 20.
- `core/tracks.py` has a pure Python decoder: no `lz4` package, it needs compiling on new Python versions.

### Names

- Display names follow keys such as `EVENT_TITLE_...` as a uint32 length plus UTF-8.
- Others (U): `ENVIRONMENT_LOCATION` (country), `ENVIRONMENT_DESCRIPTION`, `EVENT_DESCRIPTION`, and `WEATHER_NAME` in `weather/*.weat`.
- All 47 track layouts have a readable name in the server's files, and the game's files give the same names (U, probe run 2026-12-27).

### Shipped event loops

Each event has these parts (U):

1. The tag `lvlm`, two uint32 values and five texts: track, weather, weather intent, bot cars, mode.
2. The tag `urve`, two uint32 values (6 and 1) and nine more: laps, time limit, teams, max cars, flags (0, or 2 =
   `disable wrong way limiter`), collecting order (1 = sequential), reset delay, team split and the length of the damage id.
3. The tag `ercc`, two zeros and the number of bots.

This was compared with what the server runs in five of the seven loops. The mode and damage id are empty in all.

### Track maps

All from build 385103 (U):

- Each layout's `.evse` file names a route file, `.tcat`. Suicide layouts name two, one for each direction.
- A route is the tag `csia`, two uint32 values (4 and the number of points) and 64 bytes for each point. A point begins with six floats: x,
  height and z of the left edge, then of the right edge. The rest is not decoded.
- The first route is the main one, and it is closed. After the points of every other route come two uint32 values: the points of the main
  route where it leaves and rejoins. That fits all 40 of them.
- Four derby arenas and the inner oval of Speedway have no route there. Their `.tcat` names a `navigation.tnav` file that has it.
- From above, x goes right and z goes up. The author has confirmed that the maps are not mirrored.

The game has no usable pictures of the tracks among its loose files (U). Its 4243 `.bmap` files are LZ4 blocks with a DDS picture inside. By
their names they are textures. The 23 that could have shown a track were logos, backgrounds and terrain masks.

### Values without a file

All readable files of the server were searched for the lists that the app still holds itself (U, 2026-12-28, build 27480574). 130 files over
3 MB, mostly models, terrain and libraries, were left out. Numbers without a label would not have been noticed.

- No file lists the flags, start orders, collecting orders, roles, ban types or limits.
- No file lists the ids of the race types. The files of single tracks and `default_event_rotation.becl` name some.
- No readable file has the names that players see for the race types. Bugbear's telemetry header says Gauntlet where the game says Chase.
- `telemetry/TelemetryDataFormatPino.h` lists the game's race types by number (R). Besides the seven on the tracks it has folk race, time
  trial, team derby and team deathmatch. Their ids are not known. 26 guesses, such as `folkrace`, `timetrial`, `teamderby` and
  `teamdeathmatch`, were rejected as "Invalid game mode id" (U). Its comments give each revision a month: team derby and team deathmatch
  came in revision 7, December 2026 (R).

## Launch options

| Option | Effect |
|---|---|
| `--server` | Online and listed (G) |
| `--local-server` | Not listed, checks no join addresses (G). G calls it LAN only, but the author has played on one over the internet (U) |
| `--save-dir=<absolute path>` | The folder must already exist (G) |

Also in the exe, untested (R): `--disable-online-server`, `--disable-eventloop`, `--server-address`, `--use-title-entity`, `--auto-connect`,
`--join-tickets`, `--no-rate-limit`, `--no-logos`, `--show-logos`, `--initial-client-data=`.

### Spaces in `--save-dir`

- Under Proton it worked (U, build 385103).
- On Windows a quoted one fails with "Fatal Error" (W). Use a folder without spaces, or leave the option out and use the default folder.

### Starting through Steam or without it

- Steam starts the server through `start_community_server.bat`, which hardcodes its arguments, so arguments appended in Steam launch options
  are lost (U). This launch option bypasses the .bat: `bash -c 'exec "${@/start_*_server.bat/Wreckfest2.exe}" --local-server' _ %command%`
- `steam_appid.txt` containing `1203190` next to the exe is what other tools use when starting outside Steam.

## Server console

No RCON or network control. Commands are typed into the server's console. Their names are case-sensitive: `Password` is an unknown command (U).

### Most used

| Command | Effect |
|---|---|
| `shutdown` | Graceful stop, about 2 s (T) |
| `exit`, `quit` | Immediate stop (R) |
| `event`, `rules`, `print_config`, `players`, `status`, `version` | Print state. `print_config` prints the config as JSON. Treat its output as holding the password |
| `eventloop list` | Prints the events, counted from 0 (U) |
| `eventloop select N` | Jump to event N, 0-based (T) |
| `eventloop reload` | Reload the loop, restarts at event 1 and reloads the level (T). Do not use during a cup (T) |
| `cup`, `cup start N` | Cup status, start cup N, 1-based (T) |
| `cup reload` | Reload cups; refused while a cup runs |
| `race_end` | Ends the race (U, 2026-12-29, tried by the user). Without a race: "can't be executed: Race not started!" (U) |

### All commands

Read from the help texts in the installed `Wreckfest2.exe` on 2026-12-27 (U). Being listed here does not mean that a command was tried. What
was seen of a command is said where its effect is described.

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

- `roles` lists each role as ` - name`, also `invalid` and `default`, and then the users with their Steam IDs. `damage` lists `id: name` (U).
- `eventloop` also counts its index from 0 in its error texts.
- Without mods, `mods` answers "No mods in" and the folder `mods` beside `Wreckfest2.exe`. `mod_enable` and `mod_disable` take a mod's number in
  that list. A new mod starts disabled, and mods load only at startup, so `restart` after a change (G). Not tried with a mod.
- `restart` starts the server again with the same save folder (U, 2026-12-30).

### Settings from the console

Name, password, port and ban settings in the file are read only at startup. These commands change them while the server runs. Tried on local
servers without players (U, build 385103, 2026-12-28).

`name`, `description`, `password`, `public_address`, `countdown`, `race_director`, `idle_kick`, `race_end_timer` and `cup_auto_rotate` write the
new value to `server_config.scnf` at once. It is still there after `shutdown`, and the next start uses it. No level is loaded again. When the
server writes the file, it drops flags and keys that it does not know.

| Command | Details |
|---|---|
| `name TEXT`, `description TEXT` | Print or set. `disabled` is taken as a text, so they cannot be emptied. `name` took 506 characters: the limits of the file are not checked here |
| `password TEXT` | Answers `Password set to 'TEXT'`; without a text, `Password is set.`. Not tried with a player joining |
| `password disabled`, `public_address disabled` | Empty the value |
| `countdown` | Takes 30 to 500 whole seconds. `45.5` counts as 45. Outside that it answers "Countdown must be in range [30 - 500]" |
| The four flags | Take `1` and `0`, and answer nothing. `race_director 1` and `cup_auto_rotate 1` add their flag. `idle_kick 0` and `race_end_timer 0` add their `disabled` flag |

- **A typed line is cut after 511 characters** in UTF-16, with the command, without a message. That leaves 499 for a description.
- Quotes, backslashes, double spaces, ä and emoji arrive unchanged.

### The current race

Tested on a local server without players (U, build 385103, 2026-12-27). These commands did not change the event loop file.

- `eventloop next`, `eventloop select N` and `level <track id>` load the track at once.
- `level` keeps the rules and the bot cars, but gives a derby layout a derby race type (seen with a banger race). It also sets a weather for
  the track. The log shows no rules change, unlike for `eventloop`.
- `eventloop next` after `level` went on from the loop's own position.
- An unknown track id or an index outside the loop changes nothing, and the log says nothing.
- `eventloop select N` changes nothing after `eventloop disable`.
- `weather <id>` changes the weather at once, also when it is sent right after `level`. It lasts until the next track is loaded. The id is the
  name of a `.weat` file from the layout's list, without the extension.
- `laps`, `bots`, `grid_size` and `damage` with a value change the current race. `event`, `rules` and `bots` print it.

During a cup (U):

- `eventloop select` and `next` use the cup's own races. An index outside them is answered with "Invalid index 2! Valid index values are
  [0-1]".
- `eventloop reload` loads the event loop's race and `level` loads its track, both with the cup still active.
- `cup` answers "Cup is active." or "Cup is inactive.".

During a race with players:

- `eventloop select` changes nothing and is answered with "Level change not currently allowed!" (U, 2026-12-28).
- `level` says "Level change currently not allowed!". It did so 12 times of 12 when sent right after `Server Started`, while the first
  track was loading, and worked at the next try (U, 2026-12-30, without players).
- `eventloop reload` read the event loop but loaded no level: the log had "Rules changed" and "Event loop 'default_loop' loaded.", and the race
  went on. After "Race Abandoned" the same command loaded the first race (U, 2026-12-29, one case). Not known: which race comes next if the race
  is driven to its end.

### Changing files while the server runs

The guide says to stop the server before any edit. The app does that for all files but event loops and cups. Tried on local servers without
players (U, 2026-12-28):

**Event loops**

- `eventloop load NAME` switches to that event loop and loads its first race. The server writes the name to `server_config.scnf` at once, and it
  is still there after a stop. An unknown name changes nothing, without a message.
- `eventloop reload` takes an edited loop, and loads its first race at once.
- `eventloop reload` with an empty event loop, or without the file, loads no level. The server keeps running. Without the file it logs "Event
  loop 'save/NAME.becl' doesn't exist!" and does not make a new one.
- An edited event loop that is not in use changes nothing: no level is loaded and nothing is logged. The server reads the file at the next
  `eventloop load`, also if it had loaded that event loop before.
- One that is not in use can be renamed or deleted. `eventloop next` went on, and nothing was logged (U, 2026-12-30).

**Cups**

- `cup reload` takes an edited cup file. It answers "Cup config reloaded." and does not interrupt the race. During a cup it answers "Failed to
  load cup config."
- The event loops of the cups are read at the start and by `cup reload`. Without it a cup starts with the old races.
- A cup whose event loop file was gone still started and went on to its second race. `cup reload` then took the new name (U, 2026-12-30).

**After a stop**

- Edited event loops and cups were byte for byte the same after `shutdown`, also without a reload. An edited event loop was the same after the
  server was killed. The next start used them.
- The server wrote over an edited `server_config.scnf`.

### Editing the event loop from the console

On a server without players (U, 2026-12-28):

- `eventloop replace` puts the current race, with the changes made to it, in its place in the loop. `insert N` adds the current race at N, and
  `remove N` removes one. None of them loads a level.
- Nothing is written until `eventloop save`, or `eventloop save NAME` for a copy.
- `eventloop create NAME` switches to an empty loop, and makes no file.
- There is no command for a race's time limit, flags, bot cars or allowed cars, and none to move a race.

### Chat

`message TEXT` reached the server's chat, also with quotes and ä (U). A message can have 128 characters ("Message too long! (200/128)").

- The log then has `29-12-2026 13:36:22.866: Chat: ?? (id: 0): TEXT`. Lines of the server have the same time, followed by the text.
- The console shows the chat too, with the time only, also between a command and its answer.

### Set only in the game's lobby

Seen by one player on a local server, and in its log (U, 2026-12-28):

- *Opponents* is the bot cars (`ai set path`), not `car restriction`. A choice changed the cars of the bots at once. The player kept theirs and
  could take another one. `eventloop select` brought back the bot cars of the race that it loaded.
- Bot difficulty (*Expert* was tried) stayed in the lobby's menu after `eventloop select`. That the bots drove accordingly was not checked.
- The log names neither of the two. A new choice of bot cars shows only as new `Car N (...) loaded` lines.
- No way was found to set the difficulty from outside. The guide, `help`, `rules` and `print_config` do not have it. `eventloop save` drops
  `ai difficulty` from an event loop, also inside `rules` and `level`. Hosting guides that name an `ai_difficulty` line seem to mean the first
  Wreckfest.

## The log

- Events go to the log file when `log file name` is set. Replies to commands do not: they are only on the console's screen.
- Each start adds to the same log (U).
- While the server runs, its log can be read and copied, but not renamed or emptied by a Windows program (U, under Proton). Emptied from Linux,
  the server went on writing to it. Renamed from Linux, it went on in the renamed file.
- Loading a track with 24 bots added about 2 KB (U).

| Line | Meaning |
|---|---|
| `--- Server log started ---` | A start begins |
| `Server Error: …` | What the server rejects in its files, before `Server Started`. It counts races from 0 there (U) |
| `Server Error: Failed to start server!` | Seen when the game port is in use (Proton, 29 December 2026) |
| `Server Started` | From here on it takes commands |
| `Loading level`, `Level loaded` | A track is loaded |
| `Player joined: 9, NAME (id: STEAM_ID)`, `Player left: 9, …` | The number is the player id. Bots have other lines |
| `Server is reachable from public network.` | Online servers only. Within 2.5 s of the start (U, three starts). Missing when the port was not forwarded (U, one start) |
| `Server address set to:` | Online servers only, also when the port was not forwarded |
| `Router port forwarding using UPnP unavailable. Use manual port forwarding if needed.` | Online servers, a few seconds later |

- Each join had its leave in 52 starts of the author's servers, also after a kick and a lost connection (U, December 2026).
- "Server is unreachable." in the exe stands among connection errors (R). It also has "Router port forwarded using UPnP." (R, not seen).
- With `--server` under Proton the log has "PlayFab: Failed to register for app state change notifications (hr=0x80070078)" at start (U). The code
  is Windows' "not implemented". The server went on to log "Server is reachable from public network." and "Server Started". What does not work
  without it is not known. The app's notice shows the error and says that Proton lacks the function.

## Console control on Linux

Tested on 2026-12-27 with build 385103 and Proton-CachyOS 11.0-100, `--local-server` (U).

### Starting the server outside Steam

- `proton run` or `proton runinprefix`, with `SteamAppId=1203190`, `STEAM_COMPAT_DATA_PATH` and `STEAM_COMPAT_CLIENT_INSTALL_PATH`. Steam was
  running. It was ready in about 3.5 s.
- The server makes a console of its own with `AllocConsole`. A pseudo-terminal around Proton therefore gets no output, and what is typed into it
  does not reach the server.
- Started with `STARTF_USESHOWWINDOW` and `SW_HIDE`, its window stays hidden, and commands and reading work the same.

### Typing and reading

- A small Windows program run in the same prefix with `proton runinprefix` can type into that console: `AttachConsole`, open `CONIN$`,
  `WriteConsoleInputW`. A command took about 0.2 s.
- The same kind of program can read the answers from the screen (`ReadConsoleOutputCharacterW`). New text does not clear what was under it, so the
  helper empties the screen first.
- `shutdown` sent this way ended the server in 1.1 s with exit code 0.

### Commands that come too early

What is typed before the log says `Server Started` is dropped without an error (T, 29 December 2026).

- With `--local-server` that line comes at once. With `--server` it came 5 seconds after the start of the log, after the server had asked the
  router about UPnP (the author's log, 29 December 2026).
- `shutdown` was lost 7 times of 7 when typed up to 2 s after the process appeared, and worked after 3 s and when sent again (U, 2026-12-28, local
  servers). When the server takes it, it answers "Requesting shutdown..." and logs "Shutdown requested".

### What it was tried with

- Starting, console commands, a track change and stopping: Proton Experimental 11.0-20261221, Proton Hotfix 20261207-2, Proton-CachyOS
  11.0-20261204 and Proton-Wineland 11.0-20261222 (U).
- The author has run the app with the real server on Windows, also with one that Steam started. One that Steam started with Proton works too
  (29 December 2026).

## Telemetry

Tried on 2026-12-29 with local servers under Proton (U). The app does not use it.

- The server sends UDP packets if both `udp[].enabled` and `server[].enabled` in `telemetry/config.json` are 1. With only the first it sent next to
  nothing. The file was there before the server started. A change while it runs was not tried.
- The format is in the server's `telemetry/TelemetryDataFormatPino.h` (R). The main packet came about 62 times a second, damage 2 times and the
  names once.
- In the lobby it had the right track id, track name, laps and time limit, also after `laps 7` and `eventloop next`. The race type and damage were
  255, which is "other". A race was not tried.
- The header has no weather, number of bots, share of runners or Steam IDs (R).
- For comparison, a console command took 0.6 to 0.8 s. *Current race* took 1.85 s then, and about 0.6 s since it asks everything in one go.
