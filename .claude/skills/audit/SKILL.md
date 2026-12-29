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
- **alone** (`alone.sh`): each test file by itself with the font of GitHub's Ubuntu.
- **odd**: all tests in a folder with spaces, `'`, `&`, `#`, `%` and letters such as ä, on a Finnish system.
- **conditions** (`test_conditions.py`):
  - Settings, presets, config and backup made by the code of the newest release are opened with the code of today.
  - The disk is full, or another program has the file open. The old file has to stay and nothing half may be left.
  - Two windows of the app are open.
  - The Tab key has to reach every field and button, and each of them needs a name for a screen reader.
- **hard**: the skill `hard-test`, with damaged files.
- **breaks** (`breaks.py`): breaks 24 places in copies, one at a time. Read each one that no test noticed, and say which
  matter. Another seed breaks other places.

At the same time or after it, with real servers: `smoke.py`, `running.py`, `restore.py` and `protons.py` of `try-live`,
`every_race.py` of `hard-test`, `tools/check_server.py`, and `release.sh check TAG` for the newest release.

## 3. Find out what the scripts cannot

Do these yourself. Do not hand them to the user as a list. Write a small script where one is needed, and keep it here if
it is of use the next time.

**As a new user.** Follow the README word by word with `Lab` from `try-live`: an empty save folder, first start, name and
races, *Save*, *Start server*. Compare each step and name with what the window has.

**Look at it.** Take the pictures with `screenshots.py`, light and dark, and at 720 × 540 with large text. Look at each one.

**Files and names from others.** Event loops, cups, chat and player names can come from anyone.
- Can a path in a file lead out of its folder, or to another computer (`//host/x`, `C:`, `..`)?
- Can a name be shown as HTML? Look at every new label, tooltip and message box.
- Can chat or a player's name pass for a line of the server, in the log or in a console answer?
- What does an imported file of a huge size do?

**Secrets.** The password, tokens and Steam IDs.
- Are they in an error text, the log tab, a traceback, an export, a command line or a temporary file?
- What does the app send over the network, and to whom? Does the README say the same?

**Losing work.** Does every button that drops changes ask first? What if the server is started, stopped or updated
elsewhere meanwhile?

**When it goes wrong.** Cause each one: a port in use, no internet, a killed server, a timeout, a killed SteamCMD.
- Does the text say what happened and what to do?
- Can slow work be cancelled? Does a process or a temporary file stay behind?

**Windows and Linux.** Do `windows.py` and `linux.py` have the same functions, and does each feature work or fall back?

**What is shipped.** Read `ci.yml` and `tools/bundle.py`.
- Is everything in the zip needed, and is its licence in `licenses/`?
- Who can start a release or read the signing secrets? Has a job more permissions than it uses?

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
