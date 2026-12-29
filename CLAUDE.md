# Wreckfest 2 ServerGUI (wf2-servergui)

PySide6 desktop GUI for configuring and running a Wreckfest 2 dedicated server.
Must work on both Windows and Linux (Steam/Proton). It is a small app: keep code, docs and
tooling small too. `docs/DEVELOPING.md` covers setup, commands and layout.

Read `docs/FORMATS.md` before touching file formats, dropdown values, launch options or the
server console, and `docs/NOTES.md` before starting a feature: it holds the design,
what is planned or decided against, and the open questions. Ask about an open question, do not guess.

## Checks

- Run `.venv/bin/ruff check .`, `.venv/bin/mypy` and `.venv/bin/pytest` before proposing a commit.
  A skipped test tested nothing; say which skipped.
- The checks do not prove that the app works with a real server. Say what was not tried.

## Changes

- Small and working beats ambitious and broken.
- Every feature works on Windows and Linux, or falls back cleanly. Keep platform code in `core/platform/`.
- `core/` has no Qt imports. `ui/` has no file or process logic.
- Avoid dependencies without prebuilt wheels for current Python on Windows and Linux. The author runs Python 3.15.
- Written from scratch. Do not copy code from other server managers (wf2s is AGPL-3.0, WSM2 has no licence).
- Commit only when asked. Never push without being asked. Commit messages: one plain summary
  line of what changed and why.
- Never add Claude as co-author or add any AI attribution to commits or PRs.

## Safety

- Never commit real server configs, passwords or Steam IDs. Fixtures use dummy values.
- Never write to the live save directory from tests. Use `tmp_path`.
- While the server runs, save only event loops and cups: it leaves those files alone (docs/FORMATS.md). Refuse to save
  the others, because it writes them after some console commands. Change them only through console commands
  (`core/live_config.py`).
- Preserve unknown keys, `bbmeta` and key order. Steam IDs exceed 2^53: Python int, strings through Qt.
- Files hold plaintext passwords: mask in the UI, never log.
- Never write into the server's or game's `data/`. Never extract from the encrypted `.rpck`
  archives, never commit or ship game images. The one exception is the author's logo
  (`assets/servergui-logo*.png`, `ui/logo.png`, `ui/icon.ico`), which uses the game's wordmark and key art.

## Writing

- Short sentences with few commas. Use a list instead of a long sentence.
- Code comments and READMEs: brief, factual, no opinions. Each module and class says what it is for in a line.
  A function needs that only if its name does not say it.
- Docs: plain English. Say what a thing does first, then how. One point per sentence.
  Keep every id, path, limit and number exact.
- README pictures come from the skill `try-live` (`screenshots.py`), which rounds their corners like the app's. Retake
  them when the look changes. Show them at 100% width, or as a pair of the same size at 49.5%. One row for a section.
- No emojis in the README and release notes.
- The README is for people running a server: no project history, no session details.
- NOTES.md says how the app is now. When a plan is built, turn it into a description or remove it.
- Docs have a heading for each topic, and a table for what is looked up. No list of more than about ten points.
- Docs state only what has been seen, tested or read, with its source. Mark anything untested as such.
