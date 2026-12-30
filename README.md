<p align="center">
  <img src="assets/servergui-logo.png" alt="Wreckfest 2 ServerGUI" width="640" />
</p>

# Wreckfest 2 ServerGUI

Set up and run a *Wreckfest 2* dedicated server without editing files or typing
commands.

- **Events** - pick tracks by name and build event loops and cups, or let the app
  generate the loops.
- **Sharing** - import event loops, cups and presets that others have made.
- **While it runs** - change the track, weather and rules with people on the server.
- **Players** - see who is on, kick, ban and hand out roles.
- **Safe to try** - each save keeps a backup that you can go back to.
- **Up to date** - tracks, cars and weathers are read from your installed server.
  When an update adds new ones, they usually show up without a new version of the app.

Runs on Windows 10 and 11 and on Linux through Steam and Proton. You need
the free dedicated server but not the game.

<img src="assets/readme/event-loop.png" alt="The Events tab: a 44-race event loop with the second race open for editing" width="100%" />

**Work in progress.** Used with real servers on Windows and Linux, but not with a
full lobby yet. [Reporting a bug](#reporting-a-bug) says what helps. This page
follows the newest code, so the latest release can lack some of it.

<h4 align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
  <a href="#updates">Updates</a> &nbsp;·&nbsp;
  <a href="#virus-warnings">Virus warnings</a> &nbsp;·&nbsp;
  <a href="#events">Events</a> &nbsp;·&nbsp;
  <a href="#cups">Cups</a> &nbsp;·&nbsp;
  <a href="#roles-and-bans">Roles and bans</a>
  <br /><br />
  <a href="#running-the-server">Running</a> &nbsp;·&nbsp;
  <a href="#your-files">Your files</a> &nbsp;·&nbsp;
  <a href="#known-issues">Known issues</a> &nbsp;·&nbsp;
  <a href="#reporting-a-bug">Bugs</a>
</h4>

## Quick start

### 1. Download the app

<h3 align="center">
  <a href="https://github.com/pairomaniac/wf2-servergui/releases/latest">Download the latest release</a>
</h3>

**Windows** - take **`wf2-servergui-*-win.zip`**. Unzip it anywhere and run
**`wf2-servergui.exe`**. Keep the `_internal` folder beside it. If Windows warns
about it, see [Virus warnings](#virus-warnings).

**Linux** - take **`wf2_servergui-*.whl`**. Install it with
[pipx](https://pipx.pypa.io), which your distribution has. It needs Python 3.11
or newer:

```bash
sudo dnf install pipx    # Fedora; sudo apt install pipx on Debian and Ubuntu
pipx install ./wf2_servergui-*.whl
wf2-servergui
```

The first start asks whether to add the app to your application menu.

To uninstall, first press **Remove from application menu** under **Settings**,
because pipx leaves the shortcut behind. Then run
`pipx uninstall wf2-servergui`.

Do not use plain `pip install`. It can mix the app with your distribution's own
Qt for Python, and then the app does not start.

### 2. Install the server

**With Steam** - install **Wreckfest 2 Dedicated Server** (Library → Tools). The
app has a button for it. Then start the server once from Steam so that it writes
its files.

**Without Steam**, on Windows only - press **Install without Steam** in the app
and choose a folder. The download is about 2.5 GB, needs no account and
can be cancelled. Then press **Start server** once.

The app finds the server through Steam. If yours is somewhere else, set the
folders under **Settings**. The Proton version on Linux is there too.

### 3. Set it up and start

<img src="assets/readme/server.png" alt="The Server tab with name, password, port, lobby timers, flags and ban policy" width="100%" />

1. Set the name, password and port on the **Server** tab.
2. Choose the races on the **Events** tab.
3. Press **Save**.
4. Choose **Local** or **Online** at the top and press **Start server**.

**Online** servers show up in the game's server list. **Local** ones do not, but
people can still join them over the internet.

### 4. Let others join

- **Router** - forward the game port. It is **UDP 30100** by default.
- **Tunnel**, such as playit.gg - enter its address as **Public address** instead.
- **Windows firewall** - it asks when the server first starts. Allow both private
  and public networks if you are not sure which one yours is.

An **Online** server tests this when it starts. The top bar then says **Reachable**,
or a notice tells you what to forward.

The top bar also has the server's two addresses, with a button to copy each.

- **Local IP** - for players in your own network.
- **Public IP** - for everyone else. It is covered until you press **Show**. The
  **Log** tab can show it too.

A **Local** server does not know its public address. The app then asks
`checkip.amazonaws.com`, but only when you press **Show** or copy it.

## Updates

The app looks for new versions of itself and of the server when it opens. A
notice at the bottom tells what it found. **Not now** hides it until you open
the app again. The **Settings** tab has the details.

### The app

<img src="assets/readme/app-update.png" alt="The About section of the settings, with a newer version and a button for its download page" width="100%" />

You download and install a new version yourself. The app asks GitHub for the
newest release and sends nothing about you or your server.

### The server

<img src="assets/readme/server-update.png" alt="The Server version section of the settings, with a newer build and the buttons Open Steam and Check for updates" width="100%" />

Press **Check for updates** once to turn this on. The app asks you and then
downloads Valve's SteamCMD, about 260 MB. It needs no account.

Stop the server before you update it. Steam installs the update. If you
installed the server without Steam, press **Update server**.

## Virus warnings

The exe is signed with a Certum open-source code signing certificate
(Properties → Digital Signatures). SmartScreen can still warn about it until
enough people have used it. Press **More info** and then **Run anyway**.
Every release is built on GitHub from this repository.

## Events

The list on the left has your event loops, your cups and the tracks.

An event loop is the list of races that the server repeats. **Use this** picks
the one to run. **+** beside **Event loops** makes an empty one.

### Races

<p align="center">
  <img src="assets/readme/add-to.png" alt="The list of tracks with three layouts selected and the Add to menu open" width="49.5%" />
  <img src="assets/readme/several-races.png" alt="The settings of five selected races. Mixed stands where they differ" width="49.5%" />
</p>

**Add races** opens the list of tracks. Select one or more, press **Add to** and
choose the event loop.

Select a race to change its track, race type, laps, time limit, cars, bots,
damage and rules. Select several with Ctrl or Shift, or all with Ctrl+A, and a
change goes to all of them. **Mixed** stands where they differ.

Drag races to move them. **Shuffle** puts them all in a random order. **Add to**
above their settings copies them to another event loop or a new cup.

At the bottom, **Undo** takes back your last change and **Redo** makes it again.
**Revert all** drops everything since the last save. All three work on every
tab. Press F1 for the keyboard shortcuts.

### Presets

<p align="center">
  <img src="assets/readme/presets.png" alt="The presets of a race, opened from the button above its settings. The one in use is ticked" width="49.5%" />
  <img src="assets/readme/allowed-cars.png" alt="The window for allowed cars. The two ticked ones are banned, and that is saved as a preset" width="49.5%" />
</p>

Presets keep settings that you want to use again. There are three kinds:

- **A race's settings** - under **Preset** on a race.
- **Allowed cars** - on a race and on a cup.
- **Points** - on a cup.

Click the button and pick one. It is used at once, for all races that are
selected. **Choose cars** and **Edit points** in the same menu set them by hand.
**Rename** and **Delete** are there too.

### Generate

<img src="assets/readme/generator.png" alt="The window that generates races: how many of each type, the order, the rules and the ticked tracks" width="100%" />

**Generate** in the **⋯** menu of an event loop makes the races for you. Choose how many of each type you want,
tick the tracks and pick the order. **Mixed** spreads the special race types
evenly over the loop. Nothing is saved until you press **Save**.

### Import, duplicate, rename and reset

Select **Event loops** or **Cups** on the left to see **Import**. It opens:

- `.becl` files with event loops
- `.ccnl` files with cups
- `presets.json` from an export of this app

**Duplicate** in the **⋯** menu makes a second one from the loop you are looking at.
**Rename** changes its name, also in the cups that use it. Both this and
**Delete** work while the server runs, except for the event loop in use.
**Reset** in the **⋯** menu of `default_loop` and of **Cups** brings back what
comes with the server.

To delete several, select **Event loops** or **Cups** on the left. Select them in
the list with Ctrl or Shift and press **Delete**. Copies of event loops are kept
under **Backups**.

## Cups

<p align="center">
  <img src="assets/readme/cup.png" alt="The settings of a cup, with its races, start order and points" width="49.5%" />
  <img src="assets/readme/points.png" alt="The window for points, with a number for each of the 24 positions" width="49.5%" />
</p>

A cup is an event loop with points. You can set the start order, the points and
bonuses, whether bots score, and which cars are allowed.

**+** beside **Cups** makes a new one. Drag the cups to change their order. The
server takes nine at most.

### Cups from an event loop

<img src="assets/readme/split-into-cups.png" alt="The window that splits an event loop into cups: how many races each gets, which go together, and a preview with the names of the cups" width="100%" />

**Split into cups** in the **⋯** menu of an event loop shares its races out among
new cups. You choose:

- how many races each cup gets
- which races go together
- what happens to the races left over

You see the cups first and can name them. The event loop stays as it is.

To pick the races yourself, select them and choose **New cup** under **Add to**.

### Races and cars of a cup

**Edit races** opens the cup's races as an event loop. The races of the standard
cups cannot be changed, so the app makes a copy of them for you.

Set the allowed cars on the cup. Those of its races do not count, but their car
classes do.

## Roles and bans

<img src="assets/readme/roles-and-bans.png" alt="The Roles and Bans tab, with made-up Steam IDs" width="100%" />

Both go by Steam ID, the 17-digit number. You can change them while the
server runs.

A player can be admin, moderator or VIP. A ban also takes away the player's
role. It can be permanent or end after a set time:

- **Suspended** - cannot join.
- **Silenced** - others do not see their liveries or chat.
- **Censored** - others do not see their liveries.

## Running the server

<img src="assets/readme/running.png" alt="The top bar of a running server with the number of players, the track, the two addresses and the buttons Restart and Stop server" width="100%" />

The top bar shows the number of players, the track and the weather.

- **Stop server** shuts the server down properly. It asks first if somebody is
  on it.
- **Restart** stops the server and starts it again.
- **Force stop** ends a server that does not react. It appears after
  **Stop server**.

Closing the app does not stop the server. The app finds it again when you open it.

### Change the race

<p align="center">
  <img src="assets/readme/play-now.png" alt="A track with its map, a choice of weather and the Play now button" width="49.5%" />
  <img src="assets/readme/current-race.png" alt="The Current race window with weather, damage, laps, cars and bots" width="49.5%" />
</p>

- **Play now** in the list of tracks switches to that track.
- **Current race** changes the race that is on, or ends it.
- **Use this** switches to another event loop.
- **Start this cup** begins a cup. The event loop carries on after it.

### Players

<img src="assets/readme/players.png" alt="The Players window with made-up players and the buttons to kick, ban and give roles" width="100%" />

**Players** shows who is on the server. Kick them, ban them or give them a role.

### Log

<img src="assets/readme/log.png" alt="The server's log with the answer to a console command" width="100%" />

Read the server's log, chat with the players and send console commands. If you
start the server from Steam, the answers show up only in its own window.

### Change settings while it runs

- **Server** tab - **Save** applies the name, password, countdown and some of
  the rules at once. The grey fields need a stop.
- **Event loops and cups** - **Save** writes the files, and **Apply now** makes
  the server read them. That starts the event loop again from race 1. Without it
  the server uses the changes from its next start.

A warning sign on a cup means that the server may refuse all cups because of it.

## Your files

The settings, event loops, cups, roles, log and backups are all in the save
folder. **Open** under **Settings** shows it, and the server's own folder too.

- **Passwords** - the settings file and its backups hold the server password in
  plain text. Remember that before you send them to anyone.
- **Settings** - while the server runs, it writes this file itself. The app sends
  your changes to the server instead.
- **Unknown settings** - the app leaves them alone. The server removes the ones
  that it does not know.
- **Log** - when it is over 10 MB, **Start server** begins a new one. The five
  newest old logs are kept.

### Backups

<img src="assets/readme/backups.png" alt="The Backups window with older versions of each file and the number of races in them" width="100%" />

Every save first puts a copy of the old file in the folder `backups`, beside the
server's files. The newest 20 of each file are kept.

**Backups** under **Settings** puts one back while the server is stopped. A
deleted event loop can come back that way too.

### Launch, export, import and reset

<img src="assets/readme/launch-export-reset.png" alt="The sections of the settings with the launch parameters and with the buttons Export, Import, Backups and Reset server" width="100%" />

**Extra parameters** under **Settings** are added when the app starts the
server. The whole command is shown below them.

**Export** under **Settings** packs the settings, event loops, cups, roles,
bans and your presets into one zip file. It asks whether to include the server
password. The Steam IDs of roles and bans are always included.

**Import** beside it brings all of that back, also on another computer. Stop the
server first.

- Files with the same name are replaced. Copies of the old ones go to the
  backups.
- Your other event loops stay, and the presets are added to yours.
- If the zip has no server password, yours stays.

On a new computer start the server once before, so that its folder is there.

**Reset server** under **Settings** starts over with the server's own settings,
`default_loop` and cups. The old files go to the backups. Your other event
loops, roles and bans stay.

## Known issues

- **An event loop cannot set the weather.** The server ignores it and picks
  one that the track allows. You can change it while the server runs.
- **Bot difficulty is not in the app.** Set it in the game's lobby. We found no
  way to set it from outside the game.
- **A cup can have too many races.** The server may refuse one with more than 44.
  Then no cup can be started. The app warns about it.
- **Do not allow only class A.** No car fits it at the moment, so bots ignore it.
- **Not tried with a full lobby yet.**

## Planned

- **Mods** - see the server's mods, switch them on and off, and use their tracks.
- **Remote servers over SSH** - set up and run a server on another computer.

## Reporting a bug

Open an [issue](https://github.com/pairomaniac/wf2-servergui/issues) with:

- the app's version and the server build from **Settings**
- Windows or Linux, and the Proton version on Linux
- what you were doing just before
- the text from **Copy details**, if the app showed an error window

Add the server's log if the server is what went wrong. Check it for names and
addresses first.

## Working on the code

[docs/DEVELOPING.md](docs/DEVELOPING.md) has the setup and how the releases
are built. [docs/FORMATS.md](docs/FORMATS.md) describes the server's files
and console.

## AI disclaimer

Most of the code, the tests and the documentation was written with an LLM.
What the app does and how it works is decided by a person, who tries it by hand
on Windows and Linux and hosts real races with it. Much of it was changed or
rebuilt after that.

How the server behaves is not taken from the LLM either. It comes from Bugbear's
guide, the server's own files and tests against a real server.

## Credits

These projects were helpful as inspiration, reference and research:

- [wf2s](https://github.com/kvgenius/wf2s) by [@gerp93](https://github.com/gerp93)
- [WSM2](https://github.com/weijc01/WSM2) by [@weijc01](https://github.com/weijc01)
- The Wreckfest 2 projects of [@olawton](https://github.com/olawton)
- [SplutBot](https://splutbot.com/) by Splut

## Licence

[MIT](LICENSE). The Windows download also contains Python and Qt under their
own licences. They are in the `licenses` folder.

Not affiliated with Bugbear Entertainment or THQ Nordic. *Wreckfest 2* is
theirs.
