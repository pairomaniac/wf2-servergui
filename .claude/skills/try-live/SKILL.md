---
name: try-live
description: Try wf2-servergui or a claim about the Wreckfest 2 server against a real, throwaway server through the real window, without showing windows on the desktop. Use before stating how the server behaves, after a change to starting, stopping, saving, events, cups or the console, and to retake the README screenshots.
---

# Try it on a real server

`lab.py` opens the app's real window with a save folder, Proton prefix and settings of its own, and a server
that only that window sees. The user's server, save folder and settings are not written. Linux only.

Run everything through `run.sh`, outside the sandbox (Steam and Proton are not reachable inside it). It uses a
virtual screen and stops after 100 seconds:

    .claude/skills/try-live/run.sh .claude/skills/try-live/smoke.py
    .claude/skills/try-live/run.sh .claude/skills/try-live/screenshots.py OUTPUT_FOLDER [dark]

- `smoke.py` takes about 20 seconds: start, answers to commands, Play now, reopen the window, stop.
- `running.py` takes about 40 seconds: changes the settings and an event loop and imports a cup while the server runs,
  then stops it, compares its files and starts it again.
- `restore.py` exports the config, imports it into the files of a new server and starts that.
- `first_start.py` takes half a minute: resets the files and starts, then starts as on a new computer. It needs a network of its own, as its first lines say.
- `end_cup.py` takes half a minute: a cup in the way of another race or of saved changes can be ended from the question.
- `manage.py` takes a minute: moves and adds several races, then renames and deletes event loops while the server runs, also
  one whose cup is being played. Run it after a change to those.
- `split.py` splits an event loop into cups, renames one of theirs and compares the races that the server plays with the files. Run it after a
  change to cups or event loops.
- `cars.py` checks which car rules hold, outside and in cups, and takes about a minute. Run it after an update of the
  server. `cars.py join [PORT]` is for a player too, and prompts them in the game's chat. Run that in the background with
  `LIMIT=1h`. If a rule has changed, correct FORMATS.md, the README and the texts under *Allowed cars*.
- `faults.py` takes a minute: a port in use, a killed server, one that hangs, and *Play now* while the first
  track loads. It prints what the window says.
- `protons.py` starts a server with each installed Proton.
- `speed.py [big]` times common actions. Run it after a change to lists, loading or the poll, and compare with the
  numbers in the file.
- `join.py FOLDER [PORT] [ADMIN_ID]` keeps a server up that the user can join. Run it in the background with `LIMIT=3h`.
  Port 30100 only if the user asks for it and their own server is stopped. Never write their Steam ID to the repository.

These can run at the same time, also with those of `hard-test`. Each has ports of its own: 30388, 30389 and 30391-30400, `protons.py`
30401 and up, `every_race.py` 30410 and up. Two servers on one port do not both start.

## Your own check

Copy the pattern of `smoke.py` to the scratchpad. `Lab(port, config, files)` takes the files to begin with;
`start()`, `stop()`, `say(command)`, `until(condition, seconds)`, `levels`, `log`, `window`, `save` do the rest.

- Give each lab its own port, 30391 or higher. Never 30100: the user's own server uses it. `tools/check_server.py`
  uses 30390 and wants every server stopped.
- Two labs can run at the same time, each through its own `run.sh`, which gives it a screen of its own. Do not use
  `xvfb-run -a` for that: two can get the same screen, and the server of one dies when the other ends.
- Click the real buttons, and read the result from the server's files, its log or a console answer. That the app
  shows a value does not prove that the server took it.
- The server cuts or drops bad values without always saying so. To see what it accepts, compare the file before and
  after the start, or use `eventloop save NAME`.
- Cars show which rules the bots follow: `Car N (car09:ai_1) loaded` in the log. A race on the same track loads no level,
  so put another track between two tests.
- That no file or command has a setting does not prove that the server lacks it. The game's lobby can set some things
  itself (`docs/FORMATS.md`, *Set only in the game's lobby*). Ask the user to look there.
- A pretended server in `tests/` has to answer like the real one, with its spaces, prompts and log lines. Copy an answer
  from here. A test once passed while the real server always took the slow way.
- After a speed-up, time it here before and after, and count how often the fast way was taken.
- Afterwards `pgrep -af wf2-lab` should find nothing, and `/tmp` no `wf2-lab-*` folder. A stopped test can leave one.

## The window itself

- Fill fields with the longest and largest values, odd text and long lists after a change to them. Type with `QTest`:
  setting a value skips what goes wrong while typing. Then look at a picture, also at the smallest window size.
- `QApplication.sendEvent` does not pass a mouse wheel on to the parents. `QTest.wheelEvent` on the window does.
- Asking Qt where a row is (`visualItemRect`) puts it there. To find rows that jump, compare two pictures.
- Click, save and then look again in the first second: a message can cover a newer one that matters more.
- Change the text size while the window is open too, not only before it opens.
- For a new test in `tests/`, take the fix out once and see it fail. Do not expect a size in pixels: fonts
  differ, and with narrow letters more fits beside each other. Let the layouts settle before measuring.

Players, online mode and Windows cannot be tried this way. Say so in the answer.

## Afterwards

Put what was seen into `docs/FORMATS.md` with its source mark. After a server update run
`tools/check_server.py` first: it compares every value the app can write.

The README's pictures have round, see-through corners and two kinds of size: over the full width, or a pair of the same
size. Add new ones to `screenshots.py` with its own functions, not with `grab`. Retake them after any change to the top bar, colours or texts. The script lists which pictures differ from `assets/readme/`. Look at those and copy them there. `log.png`
and `roles-and-bans.png` always differ by their times. They use made-up names and IDs.
