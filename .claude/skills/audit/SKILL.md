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

## 2. Run

These need no server and can run at the same time:

    .venv/bin/ruff check . ; .venv/bin/mypy ; .venv/bin/mypy --platform win32
    .venv/bin/pytest -rs
    .venv/bin/python .claude/skills/audit/facts.py
    .claude/skills/audit/alone.sh
    .claude/skills/hard-test/run.sh NEW_SEED

- `facts.py` needs the internet and MinGW. It compares the pinned Python, PySide6 and actions with the newest ones, asks
  osv.dev for known holes, looks for secrets in the whole history, builds `console.exe` again and asks each link.
- `alone.sh` runs each test file by itself with the font of GitHub's Ubuntu.
- The oldest versions that `pyproject.toml` allows: see that their CI job is there and passed.

With real servers, outside the sandbox: all scripts of the skill `try-live`, `every_race.py` of `hard-test`,
`tools/check_server.py`, and `release.sh check TAG` for the newest release.

## 3. Think through

Each line is a question. Answer it by trying it, where that is possible.

**Files and names from others.** Event loops, cups, chat and player names can come from anyone.
- Can a path in a file lead out of its folder, or to another computer (`//host/x`, `C:`, `..`)?
- Can a name be shown as HTML? Look at every new label, tooltip and message box.
- Can chat or a player's name pass for a line of the server, in the log or in a console answer?
- What does a zip or an imported file of a huge size do?

**Secrets.** The password, tokens and Steam IDs.
- Are they in an error text, the log tab, a traceback, an export, a command line or a temporary file?
- What does the app send over the network, and to whom? Does the README say the same?

**Losing work.**
- Does every button that drops changes ask first? Close, Revert, Reset, Restore, Import, a server that starts meanwhile.
- What if a file is damaged, read-only, locked by another program, or the disk is full? Is the old file still there?
- What if two windows of the app are open, or the server is started or updated elsewhere?
- Do settings, presets and backups of the previous release still open? Try with files made by that release.

**When it goes wrong.**
- Does each failure say what happened and what to do? A port in use, no internet, a crash, a timeout, a killed SteamCMD.
- Can slow work be cancelled? Does anything stay behind when the app is closed: processes, temporary files?

**Using it.**
- Every page with the keyboard only, in dark mode, with large text, and at 720 × 540.
- Paths with spaces and letters such as ä. Another language of the system.
- As a new user: follow the README from the start, word by word.

**Windows and Linux.** Do `windows.py` and `linux.py` have the same functions, and does each feature work or fall back?
List what has only been tried on one of them.

**What is shipped.**
- Is anything pinned too old to get fixes? `facts.py` says it. A pin that is never raised is worse than none.
- Is everything in the zip needed, and is its licence in `licenses/`?
- Who can start a release or read the signing secrets? Read `ci.yml` for that, and check that no job has more
  permissions than it uses.

**Keeping it up.**
- Files that do too much, code that is there twice, code and settings that nothing uses.
- Is a platform detail outside `core/platform/`, Qt in `core/`, or file work in `ui/`?
- Do the tests notice a fault? Break five important places on purpose, one at a time, in a copy.
- Does a stand-in in the tests still answer like the real server?

**Documents.** Is each statement in the README, NOTES.md, DEVELOPING.md and FORMATS.md still true, and are the pictures
like the app now?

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
