---
name: hard-test
description: Try to break wf2-servergui with brute force and random use - thousands of random plans against a solver, long sessions of random clicks, drags and server starts in the window, cut-off text at several sizes and fonts, and every generated race compared with a real server. Use after a larger change to the window, the Events tab or the event loop generator, before a release, or when the user asks for proper, hard, brute force or spam testing.
---

# Try to break it

The tests in `tests/` check what was thought of. These look for what was not. On 28 December 2026 they found settings
of another race than the selected one, a menu that broke when it was opened again, and cut-off text.

## Without a server

    .claude/skills/hard-test/run.sh [FIRST_SEED] [SESSIONS]

It works in the sandbox and takes about a minute: 120 sessions in six processes, or three times SESSIONS. Take a new first seed each time, such as 5000: the same seeds do the same things again.

- `solver.py SEED [SECONDS]` makes random plans for the generator. It fails if a count is wrong, a track is used too
  often, or a track follows itself although some order avoids that.
- `test_spam.py` clicks, types, drags, resizes, saves, and starts and stops a pretended server at random. After each step
  it fails on any error in a button's code, if the list and the settings are about different races, or if a file could
  not be saved as JSON. It uses the fixtures of `tests/conftest.py`, so all files are in a temporary folder.
- It also presses *Undo* and *Redo*. When nothing is left to undo, every file must be as it is on the disk.
- It also imports good and broken files at random, and splits event loops into cups. Each race must be in one cup.
- `test_pairs.py` is about Save, Undo, Redo and Revert. It makes every two kinds of change after each other, looks at other tabs
  and entries in between, and ends with each of the three. Then it does the same in long random orders. After each step
  the files, the buttons and the fields must agree, and each Undo and Redo must lead to exactly the state before or after.
  A new kind of change belongs in `tests/unsaved.py`, as a `do_` method. `tests/test_unsaved.py` then has it too.
- Both also look for buttons and menu entries that are grey without a reason in their tooltip.
- `test_damaged.py` opens event loops and cups with one value replaced by something odd, for 20 seconds. A failure names
  the seed, the file and the value.
- `test_text.py` opens every page at three window sizes and four font sizes and names text that does not fit.
  With a running server it checks that the top bar still says so, also with large text.

It does not find a wrong or late message, or a button that does the wrong thing without an error. Those need a test of
their own in `tests/`.

A failure prints the seed, the step and the last actions. To see it again:

    SEED=5012 SESSIONS=1 .claude/skills/hard-test/spam.sh

That nothing moves when the server starts, a notice comes or a change is saved is in `tests/`: `test_nothing_moves`.

## With real servers

    for part in 0 1 2; do
      .claude/skills/try-live/run.sh .claude/skills/hard-test/every_race.py $part 3 &
    done; wait

Outside the sandbox, as in the skill `try-live`. `every_race.py PART OF` generates a loop of every layout with random
settings, goes to each race of its part and compares the server's `event`, `rules` and `bots` with the file. It takes
about 90 seconds and ports 30410 and up. Allowed cars and bot cars are in the file, but are not compared.

## Rules

- When it finds something, find the cause first. Then add a small test to `tests/` that fails without the fix.
- A step that hangs is often a dialog that nobody answers. `test_spam.py` answers those it knows: add a new dialog there.
- Add new buttons that must not be pressed, such as ones that open a browser or start a program, to `NEVER`.
- After a change to these scripts, break something on purpose once and see them fail.
- Run it on the final code. Say how many sessions ran and what they do not cover: Windows, online mode, players and a
  real mouse on a real desktop.
