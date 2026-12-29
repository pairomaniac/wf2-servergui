<p align="center">
  <img src="assets/servergui-logo.png" alt="Wreckfest 2 ServerGUI" width="640" />
</p>

# Wreckfest 2 ServerGUI

Sets up and runs a *Wreckfest 2* dedicated server from a window instead of
four JSON files and a console.

- Pick tracks by name and build event loops and cups, or let the app generate them.
- Keep your own presets for rules, cars and points.
- Import event loops and cups that others have made.
- Hand out roles and bans, and kick players.
- Start the server, and change the track, weather and rules while people are on it.
- Get told about new versions of the server and the app.
- Go back to an older version of any file.

Runs on Windows 10 and 11 and on Linux through Steam and Proton. You need
the free dedicated server but not the game.

<img src="assets/readme/event-loop.png" alt="The Events tab: a 44-race event loop with the second race open for editing" width="100%" />

**Work in progress.** It has been used with real servers on Windows and Linux
but not with a full lobby yet. [Reporting a bug](#reporting-a-bug) says what
helps. This page is about the newest code. The latest release can lack some of it.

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

Install **Wreckfest 2 Dedicated Server** from Steam (Library → Tools). The app
has a button for it if the server is missing. Start the server once from Steam
so that it writes its files. On Linux this also creates its Proton
prefix.

On Windows you can also do it **without Steam**. No account is needed:

1. Press **Install without Steam** in the app and choose a folder.
2. Wait for the download. It is about 2.5 GB.
3. Press **Start server** once so that the server writes its files.

**Windows** - download `wf2-servergui-*-win.zip` from the
[latest release](https://github.com/pairomaniac/wf2-servergui/releases/latest).
Unzip it anywhere and run `wf2-servergui.exe`. Keep the `_internal` folder
beside it.

**Linux** - download the `.whl` file from the same page. Install it with
[pipx](https://pipx.pypa.io) from your distribution's packages. It needs
Python 3.11 or newer:

```bash
sudo dnf install pipx    # Fedora; sudo apt install pipx on Debian and Ubuntu
pipx install ./wf2_servergui-*.whl
wf2-servergui
```

Plain `pip install` can mix it with your distribution's own Qt for Python.
The app then does not start.

The app finds the server and its save folder through Steam. If yours are
somewhere else, set them under **Settings**. You can also add launch
parameters there and pick the Proton version on Linux. The light or dark look
follows your system.

Then:

1. Set the name, password, port and timers on the **Server** tab.
2. Choose the races on the **Events** tab.
3. Press **Save**.
4. Choose **Local** or **Online** at the top and press **Start server**.

An **Online** server shows up in the game's server list. A **Local** one does
not, but people can still join it over the internet.

For players outside your network, forward the game port on your router. It
is UDP 30100 by default. If you use a tunnel such as playit.gg, enter its
address as **Public address** instead.

An **Online** server tests this itself when it starts. The top bar then says
**Reachable from the internet**, or a notice tells you what to forward.

Windows asks about the firewall when the server first starts. Allow both
private and public networks if you are not sure which one yours is.

<img src="assets/readme/server.png" alt="The Server tab with name, password, port, lobby timers, flags and ban policy" width="100%" />

## Updates

The app looks for new versions of itself and of the server each time it opens.
What it finds is on the **Settings** tab.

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
  <img src="assets/readme/apply-to-all.png" alt="The menu of a race with Apply to all races open" width="49.5%" />
</p>

**Add races** opens the list of tracks. Select one or more, press **Add to** and
choose the event loop.

Select a race to change its track, race type, laps, time limit, cars, bots,
damage and rules. **Apply to all races** in its **⋯** menu copies a setting to
the rest of the loop.

Drag a race to move it. **Shuffle** puts them all in a random order. Press F1
for the keyboard shortcuts.

### Presets

<p align="center">
  <img src="assets/readme/presets.png" alt="The menu of a race with its presets open. The one in use is ticked" width="49.5%" />
  <img src="assets/readme/allowed-cars.png" alt="The window for allowed cars. The two ticked ones are banned, and that is saved as a preset" width="49.5%" />
</p>

Presets keep settings that you want to use again. There are three kinds:

- **A race's settings** - in the race's **⋯** menu.
- **Allowed cars** - in the window for cars.
- **Points of a cup** - in the window for points.

The name of a preset in use is on the buttons and in the list of races.

### Generate

<img src="assets/readme/generator.png" alt="The window that generates races: how many of each type, the order, the rules and the ticked tracks" width="100%" />

**Generate** makes the races for you. Choose how many of each type you want,
tick the tracks and pick the order. **Mixed** spreads the special race types
evenly over the loop. Nothing is saved until you press **Save**.

### Import, copy and reset

Select **Event loops** or **Cups** on the left to see **Import**. It opens:

- `.becl` files with event loops
- `.ccnl` files with cups
- `presets.json` from an export of this app

**Copy** in the **⋯** menu makes a second one from the loop you are looking at.
**Reset** in the **⋯** menu of `default_loop` and of **Cups** brings back what
comes with the server.

## Cups

<p align="center">
  <img src="assets/readme/cup.png" alt="The settings of a cup, with its races, start order and points" width="49.5%" />
  <img src="assets/readme/points.png" alt="The window for points, with a number for each of the 24 positions" width="49.5%" />
</p>

A cup is an event loop with points. You can set the start order, the points and
bonuses, whether bots score, and which cars are allowed.

**+** beside **Cups** makes a new one. Drag the cups to change their order. The
server takes nine at most.

**Edit races** opens the cup's races as an event loop. The races of the standard
cups cannot be changed, so the app makes a copy of them for you.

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

The top bar shows the current track and weather. **Stop server** shuts the
server down properly. Closing the app does not stop it, and the app finds it
again when you open it.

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

While the server runs, it writes the settings file itself. The app then sends
your changes to the server and does not touch the file.

Settings that the app does not know are left alone. The server removes the ones
that it does not know when it writes the file.

When the log is over 10 MB, **Start server** renames it with the date and the
server begins a new one. The five newest old logs are kept.

The settings file and its backups hold the server password in plain text.
Remember that before you send them to anyone.

### Backups

<p align="center">
  <img src="assets/readme/backups.png" alt="The Backups window with older versions of each file and the number of races in them" width="560" />
</p>

<img src="assets/readme/backups.png" alt="The Backups window with older versions of each file and the number of races in them" width="100%" />

Every save first puts a copy of the old file in the folder `backups`, beside the
server's files. The newest 20 of each file are kept.

**Backups** under **Settings** puts one back while the server is stopped. A
deleted event loop can come back that way too.

### Export

**Export** under **Settings** packs the settings, event loops, cups, roles,
bans and your presets into one zip file. It asks whether to include the server
password. The Steam IDs of roles and bans are always included.

The zip holds a `Wreckfest 2` folder laid out like the server's own. To use it
again, stop the server and unpack it where that folder is:
`%LOCALAPPDATA%` on Windows, or `AppData/Local` in the server's Proton prefix.
Your presets are in `wf2-servergui/presets.json` in the zip. **Import** on the
**Events** tab adds them to the ones you have.

### Reset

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
- **Do not allow only class A.** No car fits it at the moment. For bots, the class
  limit and the allowed cars then do nothing.
- **Not tried with a full lobby yet.**

## Planned

- **Mods** - see the server's mods, switch them on and off, and use their tracks.
- **Remote servers over SSH** - set up and run a server on another computer.

## Reporting a bug

Open an [issue](https://github.com/pairomaniac/wf2-servergui/issues) with:

- the app's version from the window title
- the server build from **Settings**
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

LLMs are part of the toolchain here: most of the code, the tests and the
documentation was written with one. How the server behaves comes from
Bugbear's guide, the server's own files and scripted tests against a real
server. The scope, the design choices and the playing on real servers are
human.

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
