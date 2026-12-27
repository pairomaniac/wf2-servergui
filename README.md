<p align="center">
  <img src="assets/servergui-logo.png" alt="Wreckfest 2 ServerGUI" width="640" />
</p>

# wf2-servergui

Sets up and runs a *Wreckfest 2* dedicated server from a window instead of
four JSON files and a console.

Pick the tracks by name, build event loops and cups, hand out roles and
bans, start the server and change the track while people are on it.
Windows 10 and 11, and Linux through Steam and Proton. Only the free
dedicated server is needed, not the game.

<img src="assets/readme/event-loop.png" alt="The Events tab: a 44-race event loop with the second race open for editing" width="100%" />

**Work in progress.** Every editor has been tried against a real server on
Linux. Nothing has been tried with a full lobby yet.
[Reporting a bug](#reporting-a-bug) says what helps.

<h4 align="center">
  <a href="#quick-start">Quick start</a> &nbsp;·&nbsp;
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

Install **Wreckfest 2 Dedicated Server** from Steam (Library → Tools) and
start it once, so that it writes its files. On Linux this also creates its
Proton prefix.

**Windows** - download `wf2-servergui-*-win.zip` from the
[latest release](https://github.com/pairomaniac/wf2-servergui/releases/latest),
unzip it anywhere and run `wf2-servergui.exe`. The `_internal` folder
beside it has to stay.

**Linux** - download the `.whl` file from the same page and install it with
[pipx](https://pipx.pypa.io), from your distribution's packages. It needs
Python 3.11 or newer:

```bash
sudo dnf install pipx    # Fedora; sudo apt install pipx on Debian and Ubuntu
pipx install ./wf2_servergui-*.whl
wf2-servergui
```

Plain `pip install` can mix it with your distribution's own Qt for Python,
and then it does not start.

The server and its save folder are found through Steam. If yours are
somewhere else, point to them under **Settings**, where you can also add
launch parameters and, on Linux, pick the Proton version.

Then:

1. **Server** - name, password, port, timers and ban policy.
2. **Events** - what is raced, in what order.
3. **Save**, choose **Local** or **Online** at the top, and **Start server**.

An **Online** server is in the game's server list. A **Local** one is not,
but it can still be played over the internet.

For players from outside your network, forward the game port (UDP, 30100
by default) on your router. If you use a tunnel such as playit.gg instead,
enter its address as **Public address**.

<p align="center">
  <img src="assets/readme/server.png" alt="The Server tab with name, password, port, lobby timers, flags and ban policy" width="80%" />
</p>

## Virus warnings

The exe is signed with a Certum open-source code signing certificate
(Properties → Digital Signatures). SmartScreen can still warn until it has
built up a reputation: **More info** → **Run anyway**. Every release is
built on GitHub from this repository.

## Events

The list on the left follows the game's own: event loops, cups and single
races.

An event loop is the list of races the server goes through, over and over.
For each race you set the track, race type, laps, time limit, number of
cars and bots, bot cars, damage and car reset delay. You can rule out car
resets, upgrades and tuning, choose the allowed cars and car classes, and
allow only the on-board view. Bots can drive a mix of cars or all the same
one. **Apply to all races** copies a setting to the rest of the loop. **Use
this event loop** picks the one to run.

To add a race, find the layout under **Single races** and press **Add to**.
It takes its rules from the last race in the loop. **New** makes an
empty loop, and **Copy** a second one from the one you are looking at.
**Reset** on `default_loop`, and on the **Cups** heading, brings back the ones
that come with the server.

## Cups

<img src="assets/readme/cup.png" alt="A cup with its races, points and banned cars" width="100%" />

A cup is an event loop with points. Set the start order, the points for
each position, the bonuses, the multiplier for the last race and whether
bots score. Cars can be limited to the ones you tick, or to all but those.
The server takes nine cups at most.

**Edit races** opens the cup's races as an event loop. The races of the
standard cups come with the server and cannot be changed, so the app makes a
copy for you to edit.

## Roles and bans

<p align="center">
  <img src="assets/readme/roles-and-bans.png" alt="The Roles and Bans tab, with made-up Steam IDs" width="80%" />
</p>

Both go by Steam ID, the 17-digit number. A player can be admin, moderator
or VIP. A ban is for a set time or permanent: *suspended* cannot join,
*censored* has their liveries hidden from others, and *silenced* also cannot
chat. A ban also takes away the player's role. Roles and bans can also be
changed while the server runs.

## Running the server

<p align="center">
  <img src="assets/readme/play-now.png" alt="A track with the Play now button while the server runs" width="49.5%" />
  <img src="assets/readme/log.png" alt="The server's log with a line for console commands" width="49.5%" />
</p>

While the server runs, the top bar shows the current track and weather. You
can:

- **Play now** - switch to any track, shown with its map, and pick its
  weather. The race type changes if the track does not allow the current one.
- **Current race** - change the weather, damage, laps, cars and bots of the
  race the server is on.
- **Players** - see who is on the server, and kick or ban them or give them a
  role.
- **Jump to this race** - go to a race in the event loop.
- **Start this cup** and **End cup**. The event loop carries on after a cup.
- Read the log, chat with the players and send any console command. The
  server's answers show up in the log.

The server's console window stays hidden. If you start the server from Steam
instead, the window is there and the answers show up only in it.

**Stop server** shuts it down properly. The server keeps running if you
close the GUI, and is found again when you open it.

## Your files

The server reads its files when it starts, and writes them when something is
changed while it runs, such as a ban or its name. So the settings, events and
cups can only be edited while it is stopped. Every save first makes a `.bak`
copy beside the file. Settings the GUI does not know are left alone.

When the log is over 10 MB, **Start server** renames it with the date and the
server begins a new one. The five newest old logs are kept.

The server keeps its password in plain text, and so do the backups. Mind
that before sending them to anyone.

## Known issues

- **An event loop cannot set the weather.** The server ignores it there and
  picks one that the track allows. While it runs, you can choose it.
- **Not tried with a full lobby yet.**

## Reporting a bug

Open an [issue](https://github.com/pairomaniac/wf2-servergui/issues) with
the version (in the window title), the server build (under **Settings**),
Windows or Linux with the Proton version, and what you were doing just
before. The server's log helps if the server is what went wrong. Check it for
names and addresses first.

## Working on the code

[docs/DEVELOPING.md](docs/DEVELOPING.md) has the setup and how the releases
are built. [docs/FORMATS.md](docs/FORMATS.md) describes the server's files
and console, in case you are making something of your own.

## Licence

[MIT](LICENSE). The Windows download also contains Python and Qt, under
their own licences (`licenses` folder).

Not affiliated with Bugbear Entertainment or THQ Nordic. *Wreckfest 2* is
theirs.
