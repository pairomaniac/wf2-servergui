# Notes

This document says how the app is meant to work.
[FORMATS.md](FORMATS.md) has the facts about the server that these choices rest on.

## Settings

The user can set the server folder, save folder, Proton (Linux only)
and extra launch parameters.

- Detect defaults through Steam: `libraryfolders.vdf`, then `appmanifest_<appid>.acf` for the
  folder name. Windows: Steam path from the registry. Linux: native, Flatpak and Snap Steam
  locations. The library can be outside `$HOME`; never hardcode it.
- The Settings tab shows the build and the folders that follow from what is entered, before it is saved. The
  server's files are opened after saving.
- Default save folder. Windows: `%LOCALAPPDATA%/Wreckfest 2` (or `WF2`). Linux: the same inside
  the Proton prefix. Check both names, prefer the one that exists.
- Proton is chosen from the installed versions, under the names that Steam shows: from `appmanifest_*.acf` for Valve's
  own and `compatibilitytool.vdf` for others. A saved one that is gone stays in the list and cannot be saved.
- Extra parameters: parse to a list with `shlex` (on Windows backslashes are literal), pass as a list,
  never `shell=True`. Reject `--server`, `--local-server` and `--save-dir`; the app sets those.
  Show the resulting command.
- `--save-dir` only when it differs from the default. Under Proton convert it to `Z:\...`.
  Warn about spaces.
- Stored in `settings.json`. Windows: `%APPDATA%\wf2-servergui`. Linux: `~/.config/wf2-servergui`
  or under `XDG_CONFIG_HOME`. A file that cannot be read is renamed to `settings.damaged-1.json`, and a notice says so.

A server folder counts only if `Wreckfest2.exe` is in it. A chosen folder without it cannot be saved. If Steam has
the server elsewhere, the notice says to clear the field.

If the server is not found, *Install in Steam* opens `steam://install/3519390`. Steam does the rest, and also keeps
the server up to date. The window looks every second for the server, and then for the save folder that its first
start makes. A friend of the author has tried the button.

There is no Linux version of the server. Asked for one, SteamCMD answers `Invalid platform` (28 December 2026).

*Install without Steam* is for Windows only: on Linux the server needs Steam's Proton. `core/steamcmd.py`
downloads Valve's SteamCMD to `steamcmd/` beside the server's folder and runs it without a window. The notice shows
the percentage and has *Cancel*. *Update server* runs the same command again. The user tried
the installation on Windows on 29 December 2026, and it worked.

- The login is anonymous. Tried on Windows without an account: the server installs, and starts both with
  `--local-server` and `--server`.
- A first run can fail with `Missing configuration`. `+app_info_update 1` and another try get past it. The app tries three times.
- SteamCMD keeps `appmanifest_3519390.acf` in the server's own `steamapps/`, not two folders up.
- The folder is saved in Settings, because Steam does not know this server.
- *Update server* shows when `steamcmd/steamcmd.exe` is beside the server's folder. Otherwise the Settings tab
  says who updates the server: Steam, or the user's own SteamCMD.
- *Cancel* ends SteamCMD and what it started. What was downloaded stays. Tested with a stand-in program, not
  with a real download, so it is not known that the next try goes on from there. Closing the app during a download asks first.
- Steam's own `steamapps` folders are refused, so that two programs do not manage one copy.

## The shortcut on Linux

pipx installs only the command, so the app asks at its first start whether to add itself to the application menu.

- It writes `applications/wf2-servergui.desktop` and an icon under `~/.local/share` or `XDG_DATA_HOME`.
- Only a copy that pipx installed offers it, not `pipx run` or the source folder.
- `shortcut-asked` beside `settings.json` remembers the question. It does not ask if a shortcut is there already.
- *Settings* has a button that adds or removes it.
- pipx runs nothing of the app when it uninstalls, so the shortcut has to be removed in the app before. KDE went on showing one
  whose command was gone, although it has `TryExec`: its menu is only read again when a shortcut changes (29 December 2026).

## Colours

`ui/theme.py` holds them, in a light and a dark set that follow the system. They are picked from the game's
key art: slate blue for the top bar and selections, dust greys for the background. Orange is only for the
main action (*Start server*, *Save*) and the open tab. *Stop server* is red. *Force stop…* and buttons that
remove, delete or reset have a red border. The logo uses the game's
wordmark and key art. No other game images are shipped.

- Status colours: green is done or up to date, amber waits for the user, red failed, grey needs nothing.
  The words say it too.
- A style sheet takes symbols only from files. The tick, the arrow and − and + are drawn at start, in the colours of
  the set, into a temporary folder that is removed when the app ends.
- `ui/section.py` has the heading with a line, the panel with a thin border, and the gaps: `PADDING`, `ROWS`, `SECTIONS`
  and `roomy()` for dialogs. Use these instead of own numbers.
- The windows open at 1200 × 860 and 1200 × 800, but not higher than the screen (`resize_to`).
- No page may need more than the first window's size, or the window grows when the page opens. A test checks it.

## Name and notices

The app is *Wreckfest 2 ServerGUI*, in `core/update.py`. `wf2-servergui` is only for the command, files and repository.

- Notices are one row each with its own buttons (`ui/notice.py`). What is the matter is in bold, and then comes what to
  do. Message boxes for errors have the same two parts (`headed`). Problems have a red edge. Four can
  be closed: names that could not be read, damaged settings, a server that stopped by itself, and one that is not
  reachable.
- *Save*, *Undo*, *Redo* and *Revert all* cover the same: every change that waits for Save, on all tabs. Looking at another tab
  or entry changes nothing. `tests/unsaved.py` has every kind of change.
- *Save* writes all of them. *Revert all* drops all of them. It asks first and names the files.
- Files are compared by what they mean to the server (`JsonFile.same`). The order of flags or cars, a missing value that
  the server fills in itself and the number in a `bbmeta` tag are no change. So a change that is made and taken back by
  hand leaves nothing to save.
- *Undo* takes back one change, up to 100 of them (`core/history.py`), and goes to where it was.
  - What is typed into one field is one step, until the field is left.
  - *Redo* makes it again, until something else is changed.
  - Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z in a field of the Server, Events and Settings tabs do the same, instead of the
    field's own.
  - They cover what is not saved. Saving a file or reading it again ends its steps.
  - An event loop that was generated or split off, and never saved, goes away again. *Redo* brings it back.
- The notice about reachability names this computer's local address (`core/network.py`). Nothing is sent to find it.
- Nothing that the user works on moves when something comes or goes. `test_nothing_moves` checks this at two window sizes.
  - Problems and the first steps are under the top bar. All other notices are above the bottom bar, because they can come
    at any time. The lists get lower then. Only the field on the *Log* page moves, because it is at the bottom.
  - The bottom bar has room for two lines. It says what a running server takes on the open page, and it has *Apply now*.
  - *Jump to this race* is under the settings. Buttons that have to wait are grey and their tooltip says why.
  - Columns are as wide as their longest usual text, and the scroll bar of a page always has its room.
  - In the top bar buttons are hidden before others are shown. Else a small window grew when the server stopped.
- Each kind of message has one place:
  - The top bar says what the server does, and whether it is local or online. That comes from the options that it was
    started with, so it is right for a server that was started elsewhere too.
  - It also counts the players, without the bots. The count comes from the log, from the lines `Player joined` and
    `Player left` since the last start. Without a log there is no count.
    The server is not asked: a question took 0.55 s with Proton, starts a program each time, and other commands wait for
    it. In a visible window of the server it would be typed there without an answer for the app.
  - It has two addresses of the running server, each with a button to copy it (`ui/addresses.py`).
    - The local one is this computer's own.
    - The public one is the public address in the settings, or else the one that an online server logs. A local server logs
      none. Then the app asks `checkip.amazonaws.com`, but only when the user presses *Show* or copies it, and again after 10
      minutes.
    - The public one is covered until *Show* is pressed. What the app says after copying does not have it either. The *Log*
      tab does show it, because the server writes it there.
    - A window below 1100 px has only the buttons to copy them. One below 900 px has no logo, so that the state has room.
  - The bottom bar says what the app did, for 8 seconds, and else whether there are unsaved changes. A reason why
    saving is not possible is never covered.
  - Updates are on the *Settings* tab, beside their buttons. The tab is then named *Settings (update)*. A notice for each
    is below the pages, because the answer comes after the start and nothing may move then. *Not now* hides it until
    the next start.
- Text has a contrast of at least 4.5:1 on its background, and the edges of fields and buttons at least 3:1, in both
  themes (`test_contrast`). Grey text of what cannot be used and hints in empty fields have less.
- The keys are listed in `ui/keys.py`, which the window behind F1 shows. Keys that change something work only in the
  list that has the focus, so that Backspace in a field removes nothing.
- What is grey says why in its tooltip. `allow` in `ui/allow.py` sets both together, so use it instead of `setEnabled`
  for buttons and menu entries. `tests/test_grey.py` looks for ones without a reason.
- One word for one action: *Duplicate* and *Delete* for races, cups and event loops, and *Rename…* for the last two. *Add
  to* puts tracks or races at the end of an event loop. The
  menu says what it is about, so the entry does not. "…" means that a question or a window follows. *Remove* is for a
  role or a ban, which someone has, and for the shortcut. *Copy* is for the clipboard.
- Several races can be selected, and everything in their settings is for all of them. Only the track is for one race.
  - *Mixed* stands where they differ. A tick box has a dash then, and a car class a dashed edge.
  - The race types on offer are the ones that all of their tracks allow.
- A right click opens a menu for the races, and one for the list on the left (`ui/context_menu.py`). They have the same
  entries as the buttons of the page, so nothing is only there.
- Rows are selected with `RaceTable.selectRow`. Qt's own looks at the keys that are held: with Ctrl+S it took the
  selection away.
- Presets are the user's own (`core/presets.py`), in `presets.json` beside the app's settings. The only one that comes
  with the app is *Default*. They exist for the rules of a race, allowed cars and the points of a cup. A race's preset
  leaves out the track, the race type and the weather. The window for its name says so.
- All presets work the same way (`PresetButton`):
  - A button with an arrow opens them. The one that is picked is used at once, and nothing is written until *Save*.
  - To choose the values by hand, the menu has *Choose cars…* or *Edit points…*, which opens a window. A race has no such
    entry, because its fields are below the button.
  - The button says the name of the preset that the values are the same as. Without one it says what is set, such as
    *All cars*, or *Custom*. For several races that differ it says *Mixed*, and none can be saved from them.
  - The name is compared each time and not remembered, so it goes when a value changes.
  - The windows for cars, points and the generator's *Rules* have the presets beside *OK*, as a start for own values.
- In the list of races the name of a preset stands for the cars, and a race that is like a race's preset begins with its
  name. *Default* is not named there. The tooltip has the rules. Do not take values or texts from other tools.

## Loading and saving

- Only the event loops and the cup file directly in the save folder are shown. The server can use others (FORMATS.md).
  Decided against: the save folder is the server's own already.
- If the event loop in use does not exist, a notice says so, and *Start server* first makes a backup of `default_loop`:
  the server writes over it (FORMATS.md).
- Refuse to save while the server runs, except event loops and cups. The settings then go through console commands, see
  *Server settings while it runs*.
- Preserve `bbmeta`, every unknown key and key order.
- Keep Steam IDs as Python int; pass them through Qt as strings.
- Keep unknown flags and show them in the UI: the server silently ignores tokens it does not know.
- Several flags are written with ` | `. Flags separated by spaces are ignored by the server; the UI says so
  and corrects them on the next change.
- The UI shows countdown and voting times in seconds, and bans in days, hours and minutes, such as *18 h 31 min*.
- The mouse wheel changes a number or a list only after a click on it (`ui/wheel.py`). Else it scrolls the page.
- Fields that a running server has no command for are read-only and grey, so values can still be copied.
- Refuse to save if the file has changed on disk since it was loaded.
- Save: validate, back up as `backups/<name>.<timestamp>.bak` in the save folder, write a temp file in the same directory,
  `os.replace`. The newest 20 backups of each file stay (`back_up` in `core/files.py`). Only names that the
  app itself makes are deleted, so a copy made by hand is safe.
  Older versions of the app left them beside the files. `gather` moves those when the files are read. The server leaves the
  folder alone (tried on 29 December 2026).
- *Backups…* in *Settings* puts one back (`core/backups.py`), also a deleted event loop. The server must be stopped and all
  changes saved. The file that it replaces becomes a backup first. One that cannot be read is refused.
- Mask passwords in the UI and never log them.
- *Reset server* moves `server_config.scnf`, `default_loop.becl` and `server_cup_config.ccnl` into `backups`
  (`core/reset.py`). Other event loops, roles and bans stay. The mode goes to *Local*, because the password is gone too.
- *Export* packs the files as they are on disk, so it waits until changes are saved. The backups and the log are left
  out. It asks before it includes the password. The zip has the layout of the save folder, in a folder named
  `Wreckfest 2`. It includes `telemetry/config.json` and the mod list, which the app does not edit.
  The presets are in `wf2-servergui/presets.json`, outside that folder, because the server does not read them.
- *Import…* beside it takes such a zip back (`core/export.py`). The server must be stopped and all changes saved. *Import…*
  on the *Events* tab takes single files from an unpacked one.
  - It takes only the files that *Export* packs, and only from their own places in the zip.
  - All files are read first. An event loop that cannot be read is left out and named. With another damaged file nothing
    is imported.
  - The files that are replaced become backups. If one cannot be written, all are put back as they were.
  - Without a password in the zip the old one stays, or the server would be open to everyone.
  - The presets are added. One whose name is taken by another gets a number, and nothing is replaced.

## Server settings while it runs

*Save* on the *Server* tab sends commands (`core/live_config.py`). The server writes `server_config.scnf`, the app does not.

- These can be changed: name, description, password, public address, countdown and the flags for the race director, idle
  players, the time after the first finisher and the vote between cups. The rest has no command and stays grey.
- Only what was changed is sent. The file is backed up first, because the server drops unknown flags and keys.
- Then the app reads the file until it has the new values. If one is missing after 3 seconds, it says which. What was typed
  stays in the fields. This also works when the server's console is visible and its answers cannot be read.
- Refused before anything is sent: an empty name or description, line breaks, a space at the start or end, the word
  `disabled` as password, half seconds and lines that are too long for the console (FORMATS.md).
- The password is masked in the Log tab. It is an argument of the console helper, so other programs on this computer can
  see it for about a second. The same goes for `password` typed in the Log tab.
- *Current race…* has *End race…*, which sends `race_end` after a question. The user tried it during a race on
  29 December 2026, and it worked. Without a race the server refuses and the app shows its reason.

## Files and names from others

Event loops, cups, chat and player names can come from anyone.

- A path in a file must stay inside its folder (`stays_inside` in `core/files.py`). One with a drive, `..` or the name of
  another computer is not looked at: on Windows a look alone would tell that computer the user's name.
- Such text is shown as it is written, never as HTML. Labels have the format `PlainText`. Tooltips and message boxes get
  it through `plain()` in `ui/plain.py`.
- The app takes no commands from the chat.
- A line of the log counts only from its time on, so a chat message cannot pass for a line of the server.
- Chat that comes while a command is answered is in the console too. Those rows are dropped from the answer
  (`core/control.py`).

## A server that stops by itself

If the server stops and nobody pressed *Stop server*, a notice at the bottom has the time and the exit code. It goes at
the next start, or can be closed.

- The code is known only if this app started the server and has not been closed since. With code 0 there is no notice:
  someone stopped it elsewhere.
- Tried with Proton: 0 after `shutdown` and `exit`, and 1 after the process was killed. The user tried it on
  Windows on 29 December 2026 by ending the server in the Task Manager, and also saw it work with a real crash.

## Unexpected errors

An error that nothing catches is shown in a window with *Copy details* (`ui/error_window.py`), and the app goes on.

- The text has the versions of the app, the system, Python, Qt and the server's build, and the traceback.
- The server's password, Steam IDs and the path of the home folder are replaced (`core/errors.py`).
- Each error is shown once until the app is closed. All of them still go to stderr.
- It covers buttons, timers and background work. An error before the window opens is shown by the Windows launcher, or
  goes to stderr on Linux.

## App updates

At start the app asks for `releases/latest` on GitHub, which forwards to the
newest release. The tag at the end of the address is compared with the app's version. No answer means no
message. A release that is replaced under the same version is not noticed.

## Server updates

*Check for updates* in Settings runs SteamCMD with `app_info_print` and compares the build of the public branch with
the installed one (`core/steamcmd.py`).

- It is downloaded only after a question, to `~/.cache/wf2-servergui` or `%LOCALAPPDATA%\wf2-servergui`. If the server
  was installed without Steam, its own SteamCMD is used.
- Measured on Linux (28 December 2026): 18 s the first time, when it updates itself, and 3 s after that. It takes 264 MB.
- If it is there, the app checks at each start. The result, its time or an error is
  beside the button. If it is not there, the text says to press the button once.
- It keeps its files in a home folder of its own, so nothing is written to `~/Steam`.
- The app does not update a server that Steam installed. *Open Steam* opens `steam://open/downloads`. That link is from
  the Valve Developer Community's wiki. The user tried the button and an update on 29 December 2026, and both worked. Only that button opens Steam, never the app itself.
- The message goes away when the installed build changes.
- The user tried it on Windows on 29 December 2026, and it worked. The Windows SteamCMD does not start under Proton, so
  it cannot be checked on Linux.

## Detecting a running server

On Linux, match on argv[0] in `/proc/<pid>/cmdline`. The server and the game client are both named
`Wreckfest2.exe` and differ by folder. Steam and Proton wrapper processes also contain the path.
On Windows, use the full path of each process.

- The folder on the disk is compared, not its name, so two servers in folders of the same name are told apart. On Linux
  the drive letters of the Proton prefix are followed (`real_folder` in `core/platform/`).
- If the folder cannot be opened, its name decides. If only the file name is known, assume the server runs.
- `console.exe` compares the folder in the same way before it types anything. Commands work with
  Proton and on Windows. Two servers at once were not tried on Windows.

## Events tab

- The Events tab lists event loops, cups and one *Tracks* entry on the left and the selected entry on the right.
  The event loop in use is chosen there.
- *Add races* on an event loop only opens *Tracks*.
- Rows are dragged with the app's own code (`ui/reorder.py`). Qt's dragging would copy rows between the lists.
- `ui/race_table.py` paints the list of races. The text under a race names its rules. All four classes disabled is not
  named, because the server ignores it.
- *Shuffle* changes the file's order once.
- *Tracks* lists all layouts, with the venues in the game's own order. They can be limited to those that allow a race
  type. The map and text of the selected one are at the right, always in the same place, with *Play now*. *Add to* adds
  the selected ones, or all if none is selected, with the chosen race type or else the track's usual one. The button is a
  menu of the event loops, the one in use first, so nothing depends on what was opened before.
- An event loop's weather is not shown or offered: the tested server build ignores it (FORMATS.md, *Event*). A race
  that is added or gets another track has an empty one. While the server runs, *Play now* sends `weather` after
  `level` if one was chosen.
- A race type, bot cars or damage that the file leaves empty is shown as what the server uses. The file is not changed.
- Bot sets of one car are behind *One car*. *Car classes* are ticked when allowed, and the last one stays ticked:
  the server ignores the flags when all four are set. No car fits when only A is allowed, and neither the classes
  nor *Allowed cars* then limit the bots (FORMATS.md, *Event*). A note says so with the tested build. Check that again
  before raising `TESTED_BUILD`.
- Bot difficulty is not offered: it can be set only in the game's lobby (FORMATS.md, *Set only in the game's lobby*).
- *Allowed cars* of a race is the same rule as on a cup (`core/cars.py`). The app cannot tell when the list and the
  classes leave no car: no class was found in the files, and one model can be in more than one class. The
  dialog says what happens then.
- *Runners* is `team split (%)`, and *Auto* is 0. It is shown only for Chase (`gauntlet`), the only race type with teams. There
  is no setting for `number of teams`, which showed no effect (FORMATS.md, *Event*).
- *Waypoint order* is `collecting order`. It has the place of *Runners* and is shown for a Waypoint Race. `Collecting None`
  is not offered, but kept if a file has it. A value that the server does not know stops the save, because the server then
  reads nothing of the file. The field is then shown for other race types too, except Chase. *Current race…* does not have
  it: `collectingOrder` was not tried while cars were driving. The user saw the orders in the game on 29 December 2026,
  and they were as expected.
- Unknown flags stay in their race when a flag is changed. They are named under *Allowed*.
- *Rename…* of a cup is the same as typing its name in the settings.
- *Rename…* of an event loop renames the file at once, and saves the new name in the cups and the settings that use it
  (`rename_loop` in `core/cups.py`). The old file goes last, so an error on the way leaves no cup without its races.
  These files must have no other changes.
- While the server runs, any event loop but the one in use can be renamed or deleted. The server has the races of its cups
  in memory (FORMATS.md), so a cup goes on without its file. *Apply now* then tells the server about the cups.
- The race types on offer are the ones that the track's file allows (FORMATS.md, *Event*). The file of a racing or derby
  layout does not name them, so the app holds those lists itself. A type without a name in the app shows its id and
  "(unknown)".
- Bot cars that the server does not know are pointed out. *Update names* gives them today's names, or all cars.
- An event loop that is in use cannot be deleted. One that a cup uses is deleted together with the cup, after a question:
  without its loop one cup stops them all. The cups are saved at once then, so their other changes must be saved before.
  *Reset* on `default_loop` and on *Cups* removes the file, and the server writes its own at the next start.
  Deleting and resetting move the file to `backups`.
- Adding, removing or moving races drops the `ecnf` tag, which holds the number of races.

## While the server runs

- When the server refuses the cups, the app opens the cup that it named, and the bottom bar keeps the reason.
- *Apply now* saves first. The server reads the files, so without that it got the old ones again.
- Event loops and cups can be edited while the server runs. *Save* writes the files. The bottom bar then has *Apply now*,
  which sends `cup reload`, `eventloop reload` or both, and reads the first race back. It is refused during a cup.
  - Until then *Jump to this race* and *Start this cup* are grey, because the server counts in its old list.
  - *Use this* sends `eventloop load`. It waits until all changes are saved.
  - Deleting an event loop and resetting the cups wait until the server is stopped.
  - The app forgets what was not applied when it is closed. The files are saved, so the next start uses them.
- While the server runs, *Play now* sends `level`, *Jump to this race* sends `eventloop select`, *Start this
  cup* sends `cup start` and *End cup* sends `cup abandon`.
  If the server refuses to start a cup, a message says why.
- *Current race* reads the race with `event`, `rules` and `bots`, and sends a command for each changed value. It
  cannot do so when the server's console is visible, because the answers are only there.
- The lists of roles and bans follow `server_privilege.sprv`, which is looked at each second. A ban that ends while it is
  shown gets its *(over)* without a change to the file. The selected row stays selected, and nothing is selected when
  it goes away.
- *Players* lists who is on the server, from `users`. It is read again when the log says that someone came or
  went. The user tried that with a real server on 29 December 2026. *Kick* reads the list again first, because the server
  gives a player id to someone else later, and afterwards checks that the player is gone. *Ban* goes by Steam ID, and the
  server kicks a suspended player itself.
- After a change the values are read back and compared with what was asked for, because the server says nothing
  about many commands that it ignores. The bottom bar shows the result for a few seconds.
- The top bar names the current track and weather. They come from the log.
- The top bar also says when the server has found itself reachable from the internet, and a notice says when it has
  not (FORMATS.md, *Server console*). The result counts until the next start. Without one the app says nothing. The
  app makes no test of its own: that takes a computer outside the user's network.
- *Start server* names the log file `server.log` if the config names none, as in the server's own default. The very
  first start, when the server still has to make its config, has no log.
- *Start server* also puts a log of more than 10 MB aside as `<name>-<date>.log` and keeps the newest five of those.
  Not while the server runs: it has the file open (FORMATS.md, *Server console*).

## Track names and maps

- Names come from the server's own files, so the game is not needed.
- Fallback order: name, then track id. An unreadable file must never raise into the UI or block saving.
- Always save the track id, never the display name.
- If any name falls back to an id, or a list is empty, a notice says so. The Settings tab shows Steam's build id
  of the server and the last tested one, `TESTED_BUILD` in `core/steam.py`. Raise it after
  `tools/check_server.py` finds that the app fits, and save its snapshot (DEVELOPING.md, *After an update of the server*).
- A track shows its map, drawn from the server's route files (FORMATS.md, *Track maps*): the main route, thinner
  lines for the other routes, or the outline of a derby arena. Without a readable route there is no map.

## Cups, roles and bans

- *Edit races* on a cup opens its event loop. The server's own are in its `data/` folder, so they are copied to
  the save folder first, under a name that the user gives, and the cup is pointed at the copy.
- The files are read again when the server changes them, also while it runs, unless there are unsaved changes.
  The selected entry and race stay as they were, also after a save.
- *Import…* takes event loops and cups (`core/imports.py`). It tells them apart by what is in them, not by the file name.
  Its pages say that wreckevents.com and splutbot.com/loop_creator.php export `.becl` files, and splutbot.com
  `server_cup_config.ccnl` (read on 28 December 2026). Real files were imported on the same day: six event
  loops, which the server loaded, and two cup files from splutbot.com.
  - *Import…* is on the *Event loops* and *Cups* headings, in the menu of the first **+** and in the small window's dropdown.
  - An event loop is copied at once, as with *Duplicate…*. If its name is taken the app asks for another one.
  - The cups are added to the old ones or replace them, and are not saved until *Save*.
  - The event loops of the cups come along if they lie beside the cup file. One with the same name but other races gets
    a number, and the cup uses that one. Files that are not found are named in a message.
  - Tracks that the server does not have are named too. The races are kept.
  - A cup with more than 44 races gets a warning at the import and on its page (`race_warning` in `core/cups.py`). The
    server may refuse it, and with it all cups. The two from splutbot.com had 329. FORMATS.md has the measurements.
  - Reverting the cups leaves the imported event loops in the save folder.
- A new cup starts from defaults, not from the last cup. At most 9 cups.
- Cups are made from the races of an event loop (`core/split.py`), because a cup needs an event loop of its own:
  - *Split into cups…* is in the **⋯** menu of an event loop, and *Split an event loop…* on the page *Cups*. The window
    (`ui/split_dialog.py`) asks for the races in each cup, which go together and what happens to those left over: a shorter last cup, a
    longer one, or spread out. It shows
    the cups, and their names can be changed there.
  - *Keep venues together* fills each cup with the largest venues that fit. A venue is split only if none fits.
  - *Make a cup…* above the settings of several selected races takes those. The right-click menu has it for one race too.
  - A cup says how many of its races have a list of cars that does not count. It says nothing if they have the cup's own.
  - The races are copied with all their rules. The event loop that they come from stays as it is.
  - A list of cars that all races of a cup share is put on the cup, because the server ignores that of a race there (FORMATS.md).
    If they differ, the window says that they are lost.
  - The new event loops are named after the cups. Nothing is saved until *Save*, and *Revert* drops all of it.
- A cup's cars are all, only the ticked ones, or all but the ticked ones. Other car rules are kept, and
  cannot be edited.
- While the server is stopped, roles and bans are edited in the file. While it runs, the same buttons send `role`,
  `ban` and `pardon`, and the server writes the file. *Unban* leaves the entry as an ended ban.
- With a server build other than the tested one, values outside the limits and unknown roles give a
  warning and can be saved.
- What the server rejected at its last start is shown as a notice until the next save (`core/logfile.py`). It
  needs a log file name.
- "Failed to start server!" can mean that the port is taken. If it is, the notice names the port. The app checks by
  opening it for a moment (`core/network.py`), only while the server is stopped.
- With the tested build, a role that the server does not know blocks saving, and a notice says so: the server would not start.
- Any change to roles or bans gives the first role and the first ban a `bbmeta` tag: the server hangs without it (FORMATS.md).

## Console control

- `core/console/console.exe` types commands into the server's console. Questions go in one run (`control.send_all`):
  most of a run is waiting for the answer to end. *Current race* went from 1.7 to 0.6 s with that (Proton).
- The app runs that program directly on Windows and in the server's Proton prefix on Linux (FORMATS.md, *Console control on Linux*).
- The app starts the server with the chosen Proton, or with the one that last used the prefix. Commands
  always use the one that last used the prefix: that is the one the running server uses.
- The server runs in a session of its own and stays up when the app is closed.
- The server's window is hidden when the app starts it. The helper then returns the answer to a command, and the
  Log tab shows it. If the window is visible, as when Steam started the server, its text is left alone.
- The password is masked in the answers to `print_config` and `password`.
- Until the log says `Server Started`, the top bar says *Starting…* and nothing can be sent or changed in the running
  server: it drops what is typed before that. *Stop server* and *Force stop* work. After 30 seconds the app no longer waits
  for the line. Without a log file it does not wait at all.
- *Stop server* and *Restart* ask first when players are on the server, as far as the log tells.
- *Restart* is a stop and a start in the mode that the server ran in. It needs saved changes. The server's own command
  `restart` is not used and was not tried. Tried with Proton: four restarts, each in less than 6 seconds. The user tried it on
  Windows on 29 December 2026, and it worked.
- *Force stop…* takes the place of *Restart* after a stop was sent, when sending it failed, and while no commands can be sent.
- *Stop server* sends `shutdown` again, for up to 15 seconds, until the server answers that it is stopping: a server
  that is still starting drops it. Not if the server's window is visible, since the answer is then only there.
- *Send* in the Log tab asks before `exit` and `quit`, which end the server at once.
- An error about a command does not name the command, because it can hold the password.
- If sending fails, say so. Do not silently kill the server; offer a forced stop as a separate action.

## Layout

Plain and dense, like a normal desktop program. Qt Widgets with the Fusion style, on Windows and Linux.

- Corners are slightly round and borders thin. `SIZES` in `ui/theme.py` has how round: `round` for buttons, fields and
  panels, `slight` for ticks and tables. Rows inside a table are square. No pills or toggle switches.
- Sections have a bold heading with a line after it. Labels are above their fields. Numbers have − and + buttons.
- Flags say what is on, such as *Tuning* instead of *No tuning*, and *Kick idle players* instead of *Don't kick idle
  players*. The flags in the file do not change.

Events and cups have three parts:

- Left: event loops, cups and *Tracks*, with **+** beside the first two headings.
- Middle: the list of races. Rules are a second line under a race, only where the race has any. A special race type has
  its own colour, on the text and as a strip at the row's edge.
- Right: the settings of the selected race or cup. A race has *Add to*, *Duplicate* and *Delete* at the top. A cup has
  its points as bars, and its cars as names that can be removed.

Races and cups have a handle and are dragged into order, or moved with Alt+Up and Alt+Down. A line shows where the race
lands. Several selected races move together, and are beside each other then.

Server: *Identity*, *Network and log* and *Lobby*, the flags beside them, *Moderation* below. Roles & Bans: the two lists
side by side, with the fields to add someone above each. *Remove* lies on the selected row. In a narrow window the
panels of both pages go below each other. How narrow depends on the width of the letters.

Small windows, down to 720 × 540:

- The list on the left becomes a dropdown. The list and the settings of a race take turns to fill the window, with *All
  races* to go back and arrows to the next race.
- The Events tab changes below 670 pixels and 51 digits (`COMPACT`), so that a larger font changes it earlier. From there
  the buttons of an event loop that is not in use fit. Measured with four font sizes.
- The dropdown also has *New event loop…*, *Generate…*, *New cup* and *Import…*. Cups cannot be dragged
  there, so the cup's **⋯** menu has *Move up* and *Move down*.
- A click or Enter on a race opens its settings. A cup has a *Settings* button.

## Event loop generator

A window of its own (`core/generator.py`, `ui/generator_dialog.py`). It opens from *Generate…* above the races and from
the **+** beside *Event loops*. The idea is from wreckevents.com.

- *Put the races in*: a new event loop with a name, or an existing one. For an existing one it asks whether to add the
  races at the end or replace the old ones.
- *How many races*: a number for each race type. The derbies share one number and are ticked by type. They are shared out
  evenly.
- *Order*: mixed, random, or one race type after another. *Mixed* puts the special races, all but Banger Racing, at even
  distances and takes their types in turn. The derbies count as one type. If a track would then follow itself, only the
  derbies are spread out.
- *Every race*: bots, time limit, damage and rules for all races.
- *Tracks*: every layout with a tick, the race types it allows, its laps and its own settings. Own settings replace the
  common ones. There is a search field, *Tick all* and *Untick all*.

Rules:

- Use every ticked track once before one is repeated. Avoid the same track twice in a row where possible.
- A race type that no ticked track allows gets a red number. The reason is at the bottom of the window, where it moves
  nothing. Nothing is generated until that is corrected. The button at the bottom has the number of races in all.
- The result is a normal event loop, open in the Events tab and not saved until *Save*.
- For a generated event loop the window opens with the same choices and replaces the races. The app forgets them when it
  closes.
- The laps of a track are first those of `default_loop`, else of a shipped cup, else 3. Every race in a file needs a
  number of laps. The server's own `default_loop` has one for 40 of the 42 layouts that are not derbies.
- A race of a generated loop has the same fields as one that is added from *Tracks* to an empty loop.
- If the server starts or a file with the same name appears while the window is open, nothing is generated and a message
  says why.
- Tried on a real server without players: a loop of all 47 layouts and all seven race types. For each race the server's
  `event`, `rules` and `bots` gave the generated track, race type, laps, limits, damage and flags. Its answers were
  not compared for allowed cars and bot cars.

## Planned

Both are in the README. The user postponed them on 29 December 2026.

- **Mods.** See which mods the server has, switch them on and off, and use their tracks. What is known is in
  FORMATS.md (*Server console*, `modlist.mods`). First to find out, with a real mod on a test server:
  - whether the app lists a mod's tracks, and how the server names them;
  - how mods get into the `mods` folder, and whether players need them too;
  - how to tell which mod a missing track is from. Today the app only says that a track was not found.
- **Remote servers over SSH.** `olawton/wreckfest-2-headless-server` runs the server with real standard input and
  output. It injects a DLL and has no licence, so read it only as a reference.

To look into: a memory leak in the server, which the README of `olawton/wreckfest-2-egg` calls known. It suggests a
restart each day. Measure it first. If it is there, a restart at a set time would help. The user set this aside for now.

Not tried yet: a full lobby, and a tunnel.

Left as it is on purpose: creating or deleting an event loop and resetting the cups do not check again for a running
server when they write. It matters only if the server is started elsewhere while the question is open.

Also left as it is: *Reachable* is what the server found at its start, so a later change of the router does not show. A
Proton that is installed while the app is open is listed after a save, a stop of the server or a restart of the app.

Decided against: using the app without a server on the computer. The names of tracks, cars and weathers come from the
server's files, so the app would have to ship its own list and keep it up to date.

Only if users ask: several servers or profiles, translations, telemetry (measured in FORMATS.md), switching off a race
without removing it.

Not planned: a README section for players who cannot join, defaults that races can override, a web page for remote
control, an app that updates itself, opening the port in the firewall (it needs administrator rights).

## Open questions

None at the moment.
