---
name: audit
description: Audit the whole wf2-servergui project - code, tests, documents, user experience, security, dependencies, CI and what the release ships. Use when the user asks for an audit, a full review or a health check of the project, or before a larger release. Not for reviewing one change.
---

# Audit

Look at the project as someone who has never seen it. Report first and change nothing until the user has chosen.

On 29 December 2026 the first audit found 17 things. The tests had all passed. Most came from reading the code, from
damaged and hostile files, and from trying other versions of Python and Qt.

## 1. Start

- `git fetch`, `git status` and the last CI run on `main`. Note the commit.
- Read CLAUDE.md, `docs/NOTES.md` and `docs/DEVELOPING.md`. Do not report what NOTES.md has as decided against or left as
  it is on purpose, unless the reason no longer holds.
- Read all of `src/` line by line. A search finds only what you already think of.

## 2. Run the checks

Outside the sandbox. About a minute:

    .claude/skills/audit/run.sh [SEED]

It changes nothing in the repository. Each line begins with `ok` or `LOOK`. The parts can also be run alone:

- **quick**: ruff, and mypy for both systems.
- **facts** (`facts.py`): pinned Python, PySide6 and actions against the newest ones, known holes on osv.dev, secrets in the
  whole history, `console.exe` built again from its source, dead links, and renamed buttons in the README. It needs the
  internet and MinGW.
- **odd**: all tests in a folder with spaces, `'`, `&`, `#`, `%` and letters such as ä, on a Finnish system.
- **hard**: the skill `hard-test`, with damaged files.
- **breaks** (`breaks.py`): breaks 24 places in copies, one at a time. Read each one that no test noticed, and say which
  matter. Another seed breaks other places. `breaks.py all` breaks every place, which takes about 20 minutes with all
  processors. It is not part of an audit: run it only if the user asks for it. These need no test: timeouts, retries,
  indentation, sizes of logs and backups, limits that `check_server.py` compares, colours and drawing.

`tests/test_conditions.py` runs with all tests, also in CI: files made by the newest release, a full disk, a locked file,
two windows, and only a keyboard. Look at what a new feature needs there.

At the same time or after it, with real servers: `smoke.py`, `running.py`, `restore.py`, `manage.py` and `protons.py` of `try-live`,
`every_race.py` of `hard-test`, `tools/check_server.py`, and `release.sh check TAG` for the newest release.

## 3. Find out what the scripts cannot

Do these yourself. Do not hand them to the user as a list. Write a small script where one is needed, and keep it here if
it is of use the next time.

**As a new user.** Follow the README word by word with `Lab` from `try-live`: an empty save folder, first start, name and
races, *Save*, *Start server*. Compare each step and name with what the window has.

**Look at it.** Take the pictures with `screenshots.py`, light and dark, and at 720 × 540 with large text. Look at each one.

**Security.** This is a small desktop app that opens no port of its own. Only four things can do harm. Look at what has
changed in them since the last release, and stop there:
- *Files and names from others*: event loops, cups, presets, zips of an export, chat and player names. Tests cover paths that lead out of
  the folder, HTML in names, chat that looks like a line of the server, and damaged files. Does new code use
  `stays_inside`, `plain` and the console's own checks?
- *The password and Steam IDs*: tests cover error texts, the log and exports. Is there a new place that shows, logs or
  sends them?
- *What is downloaded*: SteamCMD from Valve, and the version of the newest release from GitHub. Is there a new address, or
  one without https? Does the README say what the app sends?
- *What is shipped*: `facts` checks known holes, pinned actions, `console.exe` and secrets in the history. Has a job in
  `ci.yml` more permissions than it uses?

Not worth a report: someone who already controls the user's account, the password in the server's own file (the server
needs it there), huge files that only slow the app down, and holes in parts of a library that the app does not use.

**Losing work.** Does every button that drops changes ask first? What if the server is started, stopped or updated
elsewhere meanwhile?

**When it goes wrong.** Cause each one: a port in use, no internet, a killed server, a timeout, a killed SteamCMD.
- Does the text say what happened and what to do?
- Can slow work be cancelled? Does a process or a temporary file stay behind?

**Left open for days.** What is worked out once but can change while the app is open: times that pass, lists, versions,
addresses, and what is selected when a list is filled again? What does each show after *Restart*?

**Windows and Linux.** Do `windows.py` and `linux.py` have the same functions, and does each feature work or fall back?

**What is shipped.** Read `ci.yml` and `tools/bundle.py`.
- Is everything in the zip needed, and is its licence in `licenses/`?

**Keeping it up.**
- Files that do too much, code that is there twice, code and settings that nothing uses.
- Is a platform detail outside `core/platform/`, Qt in `core/`, or file work in `ui/`?
- Does a stand-in in the tests still answer like the real server?

**Documents.** Is each statement in the README, NOTES.md, DEVELOPING.md and FORMATS.md still true?

## 4. Report

- Try to reproduce each finding before you report it. Say which ones you only read in the code.
- Order by what it does to the user. Leave out matters of taste.
- For each: what happens, where, and what to do. One or two sentences.
- Say what was not checked. Windows, online mode and real players usually were not.
- End with the numbered list of changes that you suggest, so that the user can choose.

## 5. After the changes

- Each fix gets a test that fails without it.
- Run step 2 again, and then see that CI passed on GitHub: it has other fonts, versions and Windows.
- Update the documents, and add to this file what this audit should have asked.
