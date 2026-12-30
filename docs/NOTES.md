# Design notes

How the app is meant to work, and why. The facts about the server behind it are in [FORMATS.md](FORMATS.md).
Where the code is, is in [DEVELOPING.md](DEVELOPING.md).

| Looking for | Read |
|---|---|
| How it looks, and where messages and buttons go | [Look](#look), [Rules for the window](#rules-for-the-window) |
| What happens at *Save* and *Undo* | [Saving and undo](#saving-and-undo) |
| Backups, export, import and reset | [Copies of the files](#copies-of-the-files) |
| Races, presets and the generator | [Event loops and races](#event-loops-and-races) |
| Cups, and importing files of others | [Cups](#cups) |
| Starting, stopping and changing the server | [The running server](#the-running-server) |
| Folders, installation and updates | [Setup and updates](#setup-and-updates) |
| Passwords, files of others and errors | [Safety](#safety) |
| What people have tried | [Tried by hand](#tried-by-hand) |
| What comes next, and what does not | [Planned](#planned), [Decided against](#decided-against) |

## Look

Plain and dense, like a normal desktop program. Qt Widgets with the Fusion style, on Windows and Linux.

### Shapes

- Corners are slightly round and borders thin. `SIZES` in `ui/theme.py` says how round: `round` is for buttons, fields
  and panels, `slight` for ticks and tables.
- Rows inside a table are square. There are no pills or toggle switches.
- Sections have a bold heading with a line after it. Labels are above their fields. Numbers have − and + buttons.
- `ui/section.py` has the heading, the panel and the gaps: `PADDING`, `ROWS`, `SECTIONS`, and `roomy()` for dialogs. Use
  these instead of own numbers.

### Colours

`ui/theme.py` has a light and a dark set. They follow the system. The colours are picked from the game's key art.

| Colour | For |
|---|---|
| Slate blue | The top bar and what is selected |
| Dust grey | The background |
| Orange | The main action (*Start server*, *Save*) and the open tab, nothing else |
| Red | *Stop server*. As a border: *Force stop…* and buttons that remove, delete or reset |

Status texts are green for done or up to date, amber for waiting for the user, red for failed and grey for nothing to do.
The words say it too.

- Text has a contrast of at least 4.5:1, and the edges of fields and buttons at least 3:1, in both sets
  (`test_contrast`). Grey text of what cannot be used and hints in empty fields have less.
- A style sheet takes symbols only from files. So the tick, the arrow, − and + are drawn at start into a temporary
  folder, which is removed when the app ends.
- The logo uses the game's wordmark and key art. No other game images are shipped.

### Pages

| Page | What is where |
|---|---|
| *Server* | *Identity*, *Network and log* and *Lobby*. The flags are beside them, *Moderation* is below |
| *Events*, left | Event loops, cups and *Tracks*, with **+** beside the first two headings |
| *Events*, middle | The list of races. The rules are a second line, only where a race has any. *Event loops* and *Cups* have a list of all of them there |
| *Events*, right | The settings of the selected races or cup |
| *Roles & Bans* | Two lists side by side, with the fields to add someone above each |

- A special race type has its own colour, on the text and as a strip at the row's edge.
- A race has *Add to*, *Duplicate* and *Delete* above its settings.
- A cup has its points as bars, and its cars as names that can be removed.
- *Remove* for a role or a ban lies on the selected row.

### Window sizes

- The windows open at 1200 × 860 and 1200 × 800, but not higher than the screen (`resize_to`).
- No page may need more than the first window's size, or the window grows when the page opens. A test checks it.
- In a narrow window the panels of *Server* and *Roles & Bans* go below each other. How narrow depends on the width of
  the letters.

The smallest window is 720 × 540. There the *Events* tab changes:

- The list on the left becomes a dropdown. It also has *New event loop…*, *Generate…*, *New cup* and *Import…*.
- The list of races and the settings take turns. A click or Enter on a race opens its settings. *All races* goes back,
  and arrows go to the next race. A cup has a *Settings* button.
- Cups cannot be dragged there, so their **⋯** menu has *Move up* and *Move down*.
- It changes below 670 pixels and 51 digits (`COMPACT`), so a larger font changes it earlier. From there the buttons of
  an event loop that is not in use fit. Measured with four font sizes.

## Rules for the window

### Where messages go

Each kind of message has one place.

| Place | What it says |
|---|---|
| Top bar | What the server does, the track, the weather, the players and the addresses |
| Under the top bar | Problems and the first steps |
| Above the bottom bar | Notices that can come at any time, also those about new versions |
| Bottom bar | What the app did, for 8 seconds. Else whether something is unsaved |
| *Settings* tab | Everything about versions. A warning sign and *Update* are then beside its title, in amber |

A reason why saving is not possible is never covered by another message.

### Notices

One row each, with its own buttons (`ui/notice.py`).

- What is the matter is in bold, and then comes what to do. Message boxes for errors have the same two parts (`headed`).
- Problems have a red edge.
- Four can be closed: names that could not be read, damaged settings, a server that stopped by itself, and one that is
  not reachable.
- The two about new versions have *Not now*, which hides them until the next start. They are below the pages because the
  answer comes after the start.

### Nothing moves

Nothing that the user works on moves when something comes or goes. `test_nothing_moves` checks it at two window sizes.

- The lists get lower when a notice comes. Only the field on the *Log* page moves, because it is at the bottom.
- The bottom bar has room for two lines. It says what a running server takes on the open page, and has *Apply now*.
- *Jump to this race* is under the settings.
- Columns are as wide as their longest usual text. The scroll bar of a page always has its room.
- In the top bar buttons are hidden before others are shown. Else a small window grew when the server stopped.

### Buttons that cannot be used

They are grey, and their tooltip says why. `allow` in `ui/allow.py` sets both together, so use it instead of `setEnabled`
for buttons and menu entries. `tests/test_grey.py` looks for ones without a reason.

### Words

| Word | For |
|---|---|
| *Duplicate*, *Delete* | Races, cups and event loops |
| *Rename…* | Cups, event loops and presets |
| *Add to* | Putting tracks or races at the end of an event loop, or races in a new cup |
| *Remove* | A role or a ban, which someone has, and the shortcut |
| *Copy* | The clipboard only |

- "…" means that a question or a window follows.
- A menu says what it is about, so its entries do not.
- Flags say what is on, such as *Tuning* instead of *No tuning*. The flags in the file do not change.
- The app is *Wreckfest 2 ServerGUI* (`core/update.py`). `wf2-servergui` is only the command, files and repository.
- Times are in seconds, and bans in days, hours and minutes, such as *18 h 31 min*.

### Keys, mouse and menus

- `ui/keys.py` lists the keys. The window behind F1 shows them.
- Keys that change something work only in the list that has the focus. So Backspace in a field removes nothing.
- The mouse wheel changes a number or a list only after a click on it (`ui/wheel.py`). Else it scrolls the page.
- A right click opens a menu for the races, and one for the list on the left (`ui/context_menu.py`). They have the same
  entries as the buttons of the page, so nothing is only there.
- Rows are dragged with the app's own code (`ui/reorder.py`). Qt's dragging would copy rows between the lists.
- Rows are selected with `RaceTable.selectRow`. Qt's own looks at the keys that are held: with Ctrl+S it took the
  selection away.

## Saving and undo

### Save and Revert all

*Save*, *Undo*, *Redo* and *Revert all* cover the same: every change that waits, on all tabs.

- *Save* writes all of them.
- *Revert all* drops all of them. It asks first and names the files.
- Looking at another tab or entry changes nothing. `tests/unsaved.py` has every kind of change.

### What counts as a change

Files are compared by what they mean to the server (`JsonFile.same`). These are no change:

- another order of flags or cars
- a missing value that the server fills in itself
- the number in a `bbmeta` tag

So a change that is made and taken back by hand leaves nothing to save.

### Undo and Redo

*Undo* takes back one change, up to 100 of them (`core/history.py`), and goes to where it was. *Redo* makes it again, until
something else is changed.

- What is typed into one field is one step, until the field is left.
- Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z work in a field of the *Server*, *Events* and *Settings* tabs too, instead of the
  field's own.
- They cover what is not saved. Saving a file or reading it again ends its steps.
- An event loop that was generated or split off, and never saved, goes away again. *Redo* brings it back.

### How a file is saved

1. Check it.
2. Copy the old one to `backups/<name>.<timestamp>.bak` in the save folder.
3. Write a temporary file in the same folder and put it in place with `os.replace`.

It is refused if the file has changed on disk since it was loaded.

What the app does not know stays:

- `bbmeta`, every unknown key and the order of the keys
- unknown flags, which are shown too, because the server silently ignores them
- Steam IDs, as Python int. They pass through Qt as strings

Several flags are written with ` | `. The server ignores flags that are separated by spaces. The app says so and corrects
them at the next change.

### Saving while the server runs

- Event loops and cups are saved as usual. See [Event loops and cups](#event-loops-and-cups).
- The server's settings go through its console. See [Settings of the server](#settings-of-the-server).
- Nothing else is saved. Fields without a command are read-only and grey, so their values can still be copied.

### When the files change

- The files are read again when the server changes them, also while it runs, unless there are unsaved changes.
- The selected entry and race stay as they were, also after a save.

## Copies of the files

### Backups

- The newest 20 of each file stay (`back_up` in `core/files.py`). Only names that the app itself makes are deleted, so a
  copy made by hand is safe.
- Older versions of the app left them beside the files. `gather` moves those when the files are read.
- *Backups…* puts one back (`core/backups.py`), also a deleted event loop. The server must be stopped and all changes
  saved. The file that it replaces becomes a backup first. One that cannot be read is refused.

### Export

*Export…* packs the files as they are on disk, so it waits until changes are saved.

- The backups and the log are left out. `telemetry/config.json` and the mod list are included, though the app does not
  edit them.
- It asks before it includes the password.
- The files are in a folder `Wreckfest 2`, laid out like the save folder.
- The presets are in `wf2-servergui/presets.json`, outside that folder, because the server does not read them.

### Import of an export

*Import…* beside it takes such a zip back (`core/export.py`). The server must be stopped and all changes saved.

- It takes only the files that *Export…* packs, and only from their own places in the zip.
- All files are read first. An event loop that cannot be read is left out and named. With another damaged file nothing is
  imported.
- The files that are replaced become backups. If one cannot be written, all are put back as they were.
- Without a password in the zip the old one stays, or the server would be open to everyone.
- The presets are added last. One whose name is taken by another gets a number, and nothing is replaced.

*Import…* on the *Events* tab is for single files. See [Import of others' files](#import-of-others-files).

### Reset

- *Reset server* moves `server_config.scnf`, `default_loop.becl` and `server_cup_config.ccnl` into `backups`
  (`core/reset.py`), all or none. Other event loops, roles and bans stay. The mode goes to *Local*, because the password is gone too.
- *Reset* on `default_loop` and on *Cups* removes that file. The server writes its own at the next start.
- Deleting and resetting move the file to `backups`.

## Event loops and races

### Which files are shown

- Only the event loops and the cup file directly in the save folder. The server can use others (FORMATS.md), but the save
  folder is the server's own already.
- The event loop in use is chosen on the *Events* tab.
- If the event loop in use does not exist, a notice says so. *Start server* then first makes a backup of `default_loop`,
  because the server writes over it (FORMATS.md).

### The list of races

`ui/race_table.py` paints it.

- The text under a race names its rules. All four classes disabled is not named, because the server ignores it.
- Races and cups are dragged by a handle, or moved with Alt+Up and Alt+Down. A line shows where they land. Several selected
  races move together, and are beside each other then.
- *Shuffle* changes the file's order once. It has a button of its own, because it is often pressed several times.
- Adding, removing or moving races drops the `ecnf` tag, which holds the number of races.

### Several races at once

Everything in the settings is for all selected races. Only the track is for one.

- *Mixed* stands where they differ. A tick box has a dash then, and a car class a dashed edge.
- The race types on offer are the ones that all of their tracks allow.

### Tracks and adding races

*Add races* on an event loop only opens *Tracks*.

- *Tracks* lists all layouts, with the venues in the game's own order. They can be limited to those that allow a race type.
- The map and text of the selected one are always in the same place at the right, with *Play now*.
- *Add to* adds the selected ones, or all if none is selected. They get the chosen race type, or else the track's usual one.
- The button is a menu of the event loops, the one in use first. So nothing depends on what was opened before.

### Settings of a race

| Setting | How the app treats it |
|---|---|
| Race type | Offers what the track's file allows (FORMATS.md, *Race types*). Racing and derby files do not name them, so the app holds those lists itself. An unknown type shows its id and "(unknown)" |
| Weather | Neither shown nor offered: the server ignores it (FORMATS.md, *Weather*). A race that is added or gets another track has an empty one |
| Bot cars | Sets of one car are behind *One car*. Sets that the server does not know are pointed out. *Update names* gives them today's names, or all cars |
| Classes | Ticked when allowed. The last one stays ticked, because the server ignores the flags when all four are set |
| *Allowed cars* | The same rule as on a cup (`core/cars.py`) |
| *Runners* | `team split (%)`, and *Auto* is 0. Only for Chase (`gauntlet`), the only race type with teams |
| *Waypoint order* | `collecting order`. Has the place of *Runners*, for a Waypoint Race |
| Bot difficulty | Not offered: it can be set only in the game's lobby (FORMATS.md, *Set only in the game's lobby*) |

- A race type, bot cars or damage that the file leaves empty is shown as what the server uses. The file is not changed.
- Unknown flags stay in their race when a flag is changed. They are named under *Allowed*.
- No car fits when only class A is allowed. Neither the classes nor *Allowed cars* then limit the bots (FORMATS.md, *Cars in
  a race*). A note says so with the tested build. Check that again before raising `TESTED_BUILD`.
- The app cannot tell when *Allowed cars* and the classes leave no car: no class was found in the files, and one model can
  be in more than one class. The dialog says what happens then.
- There is no setting for `number of teams`, which showed no effect.

More about *Waypoint order*:

- `Collecting None` is not offered, but kept if a file has it.
- A value that the server does not know stops the save, because the server then reads nothing of the file. The field is
  then shown for other race types too, except Chase.
- *Current race…* does not have it: `collectingOrder` was not tried while cars were driving.

### Presets

The user's own (`core/presets.py`), in `presets.json` beside the app's settings. There are three kinds: the rules of a
race, allowed cars, and the points of a cup. Only *Default* comes with the app. Do not take values or texts from other
tools.

All work the same way (`PresetButton`):

- A button with an arrow opens them. The one that is picked is used at once, and nothing is written until *Save*.
- *Choose cars…* or *Edit points…* in the menu sets the values by hand. A race has no such entry, because its fields are
  below the button.
- The button has the name of the preset that the values are the same as. Without one it says what is set, such as *All
  cars*, or *Custom*. For several races that differ it says *Mixed*, and none can be saved from them.
- The name is compared each time and not remembered, so it goes when a value changes.
- The windows for cars, points and the generator's *Rules* have the presets beside *OK*, as a start for own values.

A race's preset leaves out the track, the race type and the weather. The window for its name says so.

In the list of races the name of a preset stands for the cars, and a race that is like a race's preset begins with its
name. *Default* is not named there. The tooltip has the rules.

### Rename and delete

- *Rename…* of an event loop renames the file at once, and saves the new name in the cups and settings that use it
  (`rename_loop` in `core/cups.py`). These files must have no other changes. The old file goes last, so an error on the way
  leaves no cup without its races. Then the cups and the settings are put back as they were.
- An event loop that is in use cannot be deleted. While the server runs it cannot be renamed either.
- One that a cup uses is deleted together with the cup, after a question: without its loop one cup stops them all. The
  cups are saved at once then, so their other changes must be saved before.
- All other event loops can be renamed or deleted while the server runs. It has the races of its cups in memory
  (FORMATS.md), so a cup goes on without its file. *Apply now* then tells the server about the cups.
- *Rename…* of a cup is the same as typing its name in the settings.

### Several event loops or cups at once

The pages *Event loops* and *Cups* have a list (`ui/entry_list.py`), where several can be selected and deleted. The list on
the left has one at a time, because it opens the page.

- `default_loop` can only be reset, so it has to be selected alone.
- One question names all event loops, and the cups that go with them. If a file cannot be deleted, the rest stays.
- After *Delete* the next one is selected, here and on the left. So Delete and Enter can be pressed again and again.

### Questions before something is lost

| What | Asked first | Enter means |
|---|---|---|
| Races, cups, roles and bans | No, *Undo* brings them back | |
| Event loops | Yes, they go at once. A backup is kept | Yes |
| Presets, resets, *Restore*, *Import*, ending a race or cup | Yes | Cancel |

### Event loop generator

A window of its own (`core/generator.py`, `ui/generator_dialog.py`). It opens from *Generate…* in the
**⋯** menu of an event loop, on the page *Event loops* and from the **+** beside it. The idea is from wreckevents.com.

| Part | What it sets |
|---|---|
| *Put the races in* | A new event loop with a name, or an existing one. Then it asks whether to add the races or replace the old ones |
| *How many races* | A number for each race type. The derbies share one number, are ticked by type and are shared out evenly |
| *Order* | Mixed, random, or one race type after another |
| *Every race* | Bots, time limit, damage and rules for all races |
| *Tracks* | Every layout with a tick, its race types, its laps and its own settings, which replace the common ones. There is a search field, *Tick all* and *Untick all* |

How races are placed:

- Every ticked track is used once before one is repeated. The same track twice in a row is avoided where possible.
- *Mixed* puts the special races, all but Banger Racing, at even distances and takes their types in turn. The derbies count
  as one type. If a track would then follow itself, only the derbies are spread out.
- The laps of a track are first those of `default_loop`, else of a shipped cup, else 3. The server's own `default_loop` has
  a number for 40 of the 42 layouts that are not derbies.

How the window behaves:

- A race type that no ticked track allows gets a red number. The reason is at the bottom, where it moves nothing. Nothing is
  generated until that is corrected.
- The button at the bottom has the number of races in all.
- The result is a normal event loop, open in the *Events* tab and not saved until *Save*. Its races have the same fields as
  one that is added from *Tracks* to an empty loop.
- For a generated event loop the window opens with the same choices and replaces the races. The app forgets them when it
  closes.
- If the server starts or a file with the same name appears while the window is open, nothing is generated and a message
  says why.

### Track names and maps

- Names come from the server's own files, so the game is not needed. Without a name the track id is shown.
- An unreadable file must never raise into the UI or block saving.
- The track id is saved, never the shown name.
- If any name falls back to an id, or a list is empty, a notice says so.
- The map is drawn from the server's route files (FORMATS.md, *Track maps*): the main route, thinner lines for the other
  routes, or the outline of a derby arena. Without a readable route there is no map.

## Cups

### A cup

- A new one starts from defaults, not from the last cup. There can be 9.
- Its cars are all, only the ticked ones, or all but the ticked ones. Other car rules are kept and cannot be edited.
- It says how many of its races have a list of cars that does not count. It says nothing if they have the cup's own.
- *Edit races* opens its event loop. The server's own are in its `data/` folder, so they are first copied to the save folder
  under a name that the user gives, and the cup is pointed at the copy.
- A cup with more than 44 races gets a warning (`race_warning` in `core/cups.py`). The server may refuse it, and with it all
  cups. FORMATS.md has the measurements.

### Cups from an event loop

A cup needs an event loop of its own, so the app makes them from the races of another (`core/split.py`).

- *Split into cups…* is in the **⋯** menu of an event loop, and *Split an event loop…* on the page *Cups*.
- The window (`ui/split_dialog.py`) asks for the races in each cup, which go together and what happens to those left over: a
  shorter last cup, a longer one, or spread out. It shows the cups, and their names can be changed there.
- *Keep venues together* fills each cup with the largest venues that fit. A venue is split only if none fits.
- *New cup…* in the menu *Add to* takes the selected races.

What comes out:

- The races are copied with all their rules. The event loop that they come from stays as it is.
- The new event loops are named after the cups. Nothing is saved until *Save*, and *Revert all* drops all of it.
- A list of cars that all races of a cup share is put on the cup, because the server ignores that of a race there
  (FORMATS.md). If they differ, the window says that they are lost.

### Import of others' files

*Import…* on the *Events* tab takes event loops, cups and presets (`core/imports.py`). It tells them apart by what is in
them, not by the file name. It is on the *Event loops* and *Cups* headings, in the menu of the first **+** and in the small
window's dropdown.

- An event loop is copied at once, as with *Duplicate…*. If its name is taken the app asks for another one.
- The cups are added to the old ones or replace them, and are not saved until *Save*.
- The event loops of the cups come along if they lie beside the cup file. One with the same name but other races gets a
  number, and the cup uses that one. Files that are not found are named in a message.
- Reverting the cups leaves the imported event loops in the save folder.
- Tracks that the server does not have are named too. The races are kept.

The pages of wreckevents.com and splutbot.com/loop_creator.php say that they export `.becl` files, and splutbot.com
`server_cup_config.ccnl` (read on 28 December 2026).

## Roles and bans

- While the server is stopped, they are edited in the file. While it runs, the same buttons send `role`, `ban` and `pardon`,
  and the server writes the file. *Unban* leaves the entry as an ended ban.
- The lists follow `server_privilege.sprv`, which is looked at each second. A ban that ends while it is shown gets its
  *(over)* without a change to the file.
- The selected row stays selected. Nothing is selected when it goes away.
- Any change gives the first role and the first ban a `bbmeta` tag: the server hangs without it (FORMATS.md).
- With the tested build, a role that the server does not know blocks saving, and a notice says so: the server would not
  start.

## The running server

### Finding it

The server and the game client are both named `Wreckfest2.exe` and differ by folder.

- **Linux:** argv[0] in `/proc/<pid>/cmdline` decides. Steam and Proton wrapper processes also contain the path.
- **Windows:** the full path of each process decides.
- The folder on the disk is compared, not its name, so two servers in folders of the same name are told apart. On Linux the
  drive letters of the Proton prefix are followed (`real_folder` in `core/platform/`).
- If the folder cannot be opened, its name decides. If only the file name is known, the app assumes that the server runs.
- `console.exe` compares the folder in the same way before it types anything.

### Starting

- The chosen Proton is used, or the one that last used the prefix.
- The server runs in a session of its own and stays up when the app is closed. Its window is hidden.
- If the config names no log file, it becomes `server.log`, as in the server's own default.
- If there is no config, such as after a reset, the app writes the server's own defaults with the log's name (`write_first` in
  `core/server_config.py`). The server does not always write one itself then, and the tabs stayed locked.
- Before the very first start the app also makes the save folder (`make_save_dir` in `core/steam.py`), so that this has a log too.
- A log of more than 10 MB is put aside as `<name>-<date>.log`, and the newest five of those stay. That happens only at the
  start: a running server has the file open (FORMATS.md, *The log*).
- Until the log says `Server Started`, the top bar says *Starting…* and nothing can be sent or changed: the server drops
  what is typed before that. *Stop server* and *Force stop…* work. After 30 seconds the app no longer waits for the line.
  Without a log file it does not wait at all.

What the server rejected at its last start is a notice until the next save (`core/logfile.py`). It needs a log file name.
"Failed to start server!" can mean that the port is taken. If it is, the notice names the port. The app checks by opening it
for a moment (`core/network.py`), only while the server is stopped.

### Stopping

- *Stop server* sends `shutdown`. It repeats that for up to 15 seconds until the server answers, because a server that is
  still starting drops it. It does not repeat it if the server's window is visible, since the answer is then only there.
- *Restart* is a stop and a start in the mode that the server ran in. It needs saved changes. The server's own command
  `restart` is not used and was not tried.
- Both ask first when players are on the server, as far as the log tells.
- *Force stop…* takes the place of *Restart* after a stop was sent, when sending it failed, and while no commands can be
  sent. The app never kills the server by itself.
- *Send* in the *Log* tab asks before `exit` and `quit`, which end the server at once.

### When it stops by itself

If nobody pressed *Stop server*, a notice at the bottom has the time and the exit code. It goes at the next start, or can be
closed.

- The code is known only if this app started the server and has not been closed since.
- With code 0 there is no notice: someone stopped it elsewhere. Tried with Proton: 0 after `shutdown` and `exit`, and 1 after
  the process was killed.

### Top bar

- **State:** local or online comes from the options that the server was started with. So it is right for one that was started
  elsewhere too.
- **Track and weather:** from the log.
- **Players:** counted from the lines `Player joined` and `Player left` since the last start, without the bots. Without a log
  there is no count. The server is not asked: a question took 0.55 s with Proton, starts a program each time, and other
  commands wait for it. In a visible window of the server it would be typed there without an answer for the app.
- **Reachable:** what the server found at its start (FORMATS.md, *The log*). A notice says when it is not reachable, and names
  this computer's local address (`core/network.py`). Without a result the app says nothing. It makes no test of its own:
  that takes a computer outside the user's network.
- **Addresses:** the local and the public one, each with a button to copy it (`ui/addresses.py`).

The public address:

- It is the one in the settings, or else the one that an online server logs.
- A local server logs none. Then the app asks `checkip.amazonaws.com`, but only when the user presses *Show* or copies it, and
  again after 10 minutes.
- It is covered until *Show* is pressed. What the app says after copying does not have it either. The *Log* tab does show
  it, because the server writes it there.

A window below 1100 px has only the buttons to copy the addresses. One below 900 px has no logo, so that the state has room.

### Sending commands

`core/console/console.exe` types them into the server's console. It runs directly on Windows and in the server's Proton
prefix on Linux (FORMATS.md, *Console control on Linux*), always with the Proton that last used the prefix.

- Questions go in one run (`control.send_all`), because most of a run is waiting for the answer to end. *Current race* went
  from 1.7 to 0.6 s with that (Proton).
- The *Log* tab shows the answer. If the server's window is visible, as when Steam started it, its text is left alone and
  the app has no answers.
- The server says nothing about many commands that it ignores. So values are read back after a change and compared. The
  bottom bar shows the result for a few seconds.
- If sending fails, the app says so. The error does not name the command, because it can hold the password.

### Settings of the server

*Save* on the *Server* tab sends commands (`core/live_config.py`). The server writes `server_config.scnf`, the app does not.

- These can be changed: name, description, password, public address, countdown, and the flags for the race director, idle
  players, the time after the first finisher and the vote between cups. The rest has no command and stays grey.
- Only what was changed is sent. The file is backed up first, because the server drops unknown flags and keys.
- Then the app reads the file until it has the new values. If one is missing after 3 seconds, it says which, and what was
  typed stays in the fields. This also works when the server's console is visible.
- Refused before anything is sent: an empty name or description, line breaks, a space at the start or end, the word
  `disabled` as password, half seconds, and lines that are too long for the console (FORMATS.md).

### Event loops and cups

*Save* writes the files. The bottom bar then has *Apply now*.

- *Apply now* saves first, because the server reads the files. Then it sends `cup reload`, `eventloop reload` or both, and
  reads the first race back. It is refused during a cup.
- Until then *Jump to this race* and *Start this cup* are grey, because the server counts in its old list.
- When the server refuses the cups, the app opens the cup that it named, and the bottom bar keeps the reason.
- Resetting the cups waits until the server is stopped.
- The app forgets what was not applied when it is closed. The files are saved, so the next start uses them.

| Button | Command |
|---|---|
| *Use this* | `eventloop load`. Waits until all changes are saved |
| *Play now* | `level`, and then `weather` if one was chosen |
| *Jump to this race* | `eventloop select` |
| *Start this cup*, *End cup* | `cup start`, `cup abandon`. If the server refuses, a message says why |
| *Current race…* | Reads with `event`, `rules` and `bots`, and sends a command for each changed value |
| *End race…* in it | `race_end`, after a question. Without a race the server refuses, and the app shows its reason |

A cup that is being played is in the way of another cup, *Jump to this race*, *Use this* and *Apply now*. The app then
asks whether to end the cup, and goes on with what was pressed. It waits until the cup has ended, and tries the race again
for up to 30 seconds while a track loads.

The first track of a start is in the way too, so a refused change is also tried again until the server has run for 30 seconds.
No race is driven that early: the shortest countdown is 30 seconds. During a race the refusal is shown at once.

*Current race…* cannot be used when the server's console is visible, because the answers are only there.

### Players

*Players* lists who is on the server, from `users`. It is read again when the log says that someone came or went.

- *Kick* reads the list again first, because the server gives a player id to someone else later. Afterwards it checks that the
  player is gone.
- *Ban* goes by Steam ID. The server kicks a suspended player itself.

## Setup and updates

### Folders

The user can set the server folder, the save folder, Proton (Linux only) and extra launch parameters.

- **Steam** gives the defaults: `libraryfolders.vdf`, then `appmanifest_<appid>.acf` for the folder name. On Windows its path is
  in the registry. On Linux the native, Flatpak and Snap locations are tried. The library can be outside `$HOME`, so never
  hardcode it.
- **Server folder:** counts only if `Wreckfest2.exe` is in it. A chosen one without it cannot be saved. If Steam has the server
  elsewhere, the notice says to clear the field.
- **Save folder:** `%LOCALAPPDATA%/Wreckfest 2` or `WF2` on Windows, and the same inside the Proton prefix on Linux. Both names
  are checked, and the one that exists is preferred.
- The *Settings* tab shows the build and the folders that follow from what is entered, before it is saved. The server's files are
  opened after saving.

### Proton and launch parameters

- Proton is chosen from the installed versions, under the names that Steam shows: from `appmanifest_*.acf` for Valve's own and
  `compatibilitytool.vdf` for others. A saved one that is gone stays in the list and cannot be saved.
- Extra parameters are split with `shlex` and passed as a list, never with `shell=True`. On Windows backslashes are literal.
- `--server`, `--local-server` and `--save-dir` are rejected there, because the app sets them. The whole command is shown.
- `--save-dir` is used only when it differs from the default. Under Proton it becomes `Z:\...`. The app warns about spaces.

### Where the app keeps its settings

In `settings.json` under `%APPDATA%\wf2-servergui` on Windows, and `~/.config/wf2-servergui` or `XDG_CONFIG_HOME` on Linux. A
file that cannot be read is renamed to `settings.damaged-1.json`, and a notice says so.

### Installing the server with Steam

*Install in Steam* opens `steam://install/3519390`. Steam does the rest and keeps the server up to date. The window looks every
second for the server. The save folder is made at the first start.

There is no Linux version of the server. Asked for one, SteamCMD answers `Invalid platform` (28 December 2026).

### Installing it without Steam

*Install without Steam…* is only on Windows: on Linux the server needs Steam's Proton. `core/steamcmd.py` downloads Valve's SteamCMD to `steamcmd/` beside
the server's folder and runs it without a window. *Update server* runs the same command again.

- The login is anonymous.
- A first run can fail with `Missing configuration`. `+app_info_update 1` and another try get past it. The app tries three times.
- SteamCMD keeps `appmanifest_3519390.acf` in the server's own `steamapps/`, not two folders up.
- The folder is saved in *Settings*, because Steam does not know this server.
- *Update server* shows when `steamcmd/steamcmd.exe` is beside the server's folder. Otherwise the tab says who updates the
  server: Steam, or the user's own SteamCMD.
- *Cancel* ends SteamCMD and what it started. What was downloaded stays. It is not known that the next try goes on from there.
- Closing the app during a download asks first.
- Steam's own `steamapps` folders are refused, so that two programs do not manage one copy.

### Updates of the server

*Check for updates* runs SteamCMD with `app_info_print` and compares the build of the public branch with the installed one.

- SteamCMD is downloaded only after a question, to `~/.cache/wf2-servergui` or `%LOCALAPPDATA%\wf2-servergui`. If the server was
  installed without Steam, its own SteamCMD is used.
- If it is there, the app checks at each start. If not, the text says to press the button once.
- The result, its time or an error is beside the button. The message goes away when the installed build changes.
- It takes 264 MB. On Linux it took 18 s the first time, when it updates itself, and 3 s after that (28 December 2026).
- Its files are in a home folder of its own, so nothing is written to `~/Steam`.
- The app does not update a server that Steam installed. *Open Steam* opens `steam://open/downloads`, a link from the Valve
  Developer Community's wiki. The app never opens Steam by itself.

### A build that was not tested

The *Settings* tab shows Steam's build id of the server and the last tested one, `TESTED_BUILD` in `core/steam.py`. With another
build, values outside the limits and unknown roles give a warning and can be saved. Raise it as in DEVELOPING.md, *After an
update of the server*.

### Updates of the app

At start the app asks for `releases/latest` on GitHub, which forwards to the newest release. The tag at the end of the address is
compared with the app's version. No answer means no notice. A release that is replaced under the same version is not noticed.

### The shortcut on Linux

pipx installs only the command, so the app asks at its first start whether to add itself to the application menu.

- It writes `applications/wf2-servergui.desktop` and an icon under `~/.local/share` or `XDG_DATA_HOME`.
- Only a copy that pipx installed offers it, not `pipx run` or the source folder.
- `shortcut-asked` beside `settings.json` remembers the question. It does not ask if a shortcut is there already.
- *Settings* has a button that adds or removes it.
- pipx runs nothing of the app when it uninstalls, so the shortcut has to be removed in the app before. KDE went on showing one
  whose command was gone, although it has `TryExec`: its menu is only read again when a shortcut changes (29 December 2026).

## Safety

### Files and names from others

Event loops, cups, chat and player names can come from anyone.

- A path in a file must stay inside its folder (`stays_inside` in `core/files.py`). One with a drive, `..` or the name of another
  computer is not looked at: on Windows a look alone would tell that computer the user's name.
- Such text is shown as it is written, never as HTML. Labels have the format `PlainText`. Tooltips and message boxes get it
  through `plain()` in `ui/plain.py`.
- The app takes no commands from the chat.
- A line of the log counts only from its time on, so a chat message cannot pass for a line of the server.
- Chat that comes while a command is answered is in the console too. Those rows are dropped from the answer (`core/control.py`).

### Passwords

- They are masked in the window and never logged. The *Log* tab masks them in commands and in the answers to `print_config` and
  `password`.
- A command is an argument of the console helper, so other programs on this computer can see a new password for about a second.
  The same goes for `password` typed in the *Log* tab.

### Unexpected errors

An error that nothing catches is shown in a window with *Copy details* (`ui/error_window.py`), and the app goes on.

- The text has the versions of the app, the system, Python, Qt and the server's build, and the traceback.
- The server's password, Steam IDs and the path of the home folder are replaced (`core/errors.py`).
- Each error is shown once until the app is closed. All of them still go to stderr.
- It covers buttons, timers and background work. An error before the window opens is shown by the Windows launcher, or goes to
  stderr on Linux.

## Tried by hand

What a person has done with the real server. The rest is covered by tests, or by scripts with a server without players.

| What | Where and when |
|---|---|
| Installing without Steam, starting with `--local-server` and `--server` | Windows, 29 December 2026 |
| *Check for updates* | Windows, 29 December 2026. The Windows SteamCMD does not start under Proton |
| *Restart* | Windows, 29 December 2026. With Proton: four, each in less than 6 seconds |
| A server that stops by itself | Windows, 29 December 2026: ended in the Task Manager, and a real crash |
| *Open Steam* and an update | 29 December 2026 |
| A start without a save folder | Windows, 30 December 2026: the app made it, and the server put its files there |
| *Install in Steam* | By a friend of the author |
| *End race…* during a race | 29 December 2026 |
| *Players* with a real player | 29 December 2026 |
| The waypoint orders in the game | 29 December 2026, as expected |
| A cup pack from the cup builder of splutbot.com, four cups with 21 races | 30 December 2026, by script: imported through the app, and the server took all four |
| Importing six event loops, and two cup files of 329 races from splutbot.com | 28 December 2026. The server loaded the event loops |

Tried by script on a real server: a generated loop of all 47 layouts and all seven race types. For each race `event`, `rules` and
`bots` gave the generated track, race type, laps, limits, damage and flags. Allowed cars and bot cars were not compared.

Not tried:

- a full lobby, and a tunnel
- two servers at once on Windows
- *Cancel* with a real download, only with a stand-in program

## Planned

Both are in the README. The user postponed them on 29 December 2026.

### Mods

See which mods the server has, switch them on and off, and use their tracks. What is known is in FORMATS.md (*All commands*,
`modlist.mods`). First to find out, with a real mod on a test server:

- whether the app lists a mod's tracks, and how the server names them
- how mods get into the `mods` folder, and whether players need them too
- how to tell which mod a missing track is from. Today the app only says that a track was not found

### Remote servers over SSH

`olawton/wreckfest-2-headless-server` runs the server with real standard input and output. It injects a DLL and has no licence,
so read it only as a reference.

### To look into

A memory leak in the server, which the README of `olawton/wreckfest-2-egg` calls known. It suggests a restart each day. Measure
it first. If it is there, a restart at a set time would help. The user set this aside for now.

### Only if users ask

- several servers or profiles
- translations
- telemetry (measured in FORMATS.md)
- switching off a race without removing it

## Decided against

- **Using the app without a server on the computer.** The names of tracks, cars and weathers come from the server's files, so
  the app would have to ship its own list and keep it up to date.
- **Other places for event loops and cups** than the save folder.
- **Opening the port in the firewall.** It needs administrator rights.
- **An app that updates itself**, a web page for remote control, defaults that races can override, and a README section for
  players who cannot join.

Left as it is on purpose:

- Creating or deleting an event loop and resetting the cups do not check again for a running server when they write. It matters
  only if the server is started elsewhere while the question is open.
- A later change of the router does not show in *Reachable*.
- A Proton that is installed while the app is open is listed after a save, a stop of the server or a restart of the app.

## Open questions

None at the moment.
