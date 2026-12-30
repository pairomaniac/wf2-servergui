# Testing

The app is small, so each check has one job. They go from quick and frequent to slow and rare.

| What | Finds | Needs | When | Time |
|---|---|---|---|---|
| `tests/` | a feature that no longer does what it did | nothing | each change, and CI on each push | about 40 s, a minute in CI |
| `tools/check_server.py` | what an update of the server changed | the server | after its update, before a release | about 45 s |
| Skill `try-live` | the app and a real server not working together | the server | after a change to starting, stopping, saving or the console | minutes |
| Skill `hard-test` | what nobody thought of, by random use | nothing, or the server | after a larger change to the window or the generator | about 25 s without a server |
| Skill `audit` | what got old, security holes, untested code | the internet, MinGW | before a larger release | about a minute, and then reading |

The skills are in `.claude/skills/`. Their scripts also run without Claude. Each `SKILL.md` says how.

## How they fit together

1. **`tests/`** pretends to have a server. A test clicks the real window, without a screen, and looks at the files and the
   commands that come out. It cannot know whether the real server agrees.
2. **`check_server.py`** closes that gap for values. It gives a real server every value that the app can write, and
   compares what the server keeps. That is why `tests/` does not repeat each limit.
3. **`try-live`** closes it for behaviour: the real window starts, changes and stops a real server.
4. **`hard-test`** looks for what the tests above did not think of. What it finds becomes a small test in `tests/`.
5. **`audit`** checks the checks. It breaks the code in 24 places, one at a time, and lists the breaks that no test noticed.
   It also runs `hard-test`, and looks for old versions and known security holes.

CI runs `tests/`, `ruff` and `mypy` on Windows, on Ubuntu, and on Ubuntu with the oldest supported versions. It also builds
the wheel and the Windows version and starts both. It never has a server, so it cannot show that the app works with one.

## What is in `tests/`

- **Files and rules** (`test_server_config.py`, `test_tracks.py`, `test_generator.py`, `test_backups.py` and others): `core/`
  without a window.
- **The window** (`test_window.py`, and a file for each tab or page): buttons, notices, saving, keys and sizes.
- **Conditions** (`test_conditions.py`): files of the newest release, a full or locked disk, two windows, only a keyboard.
- **Security**, beside what it is about: paths that lead out of the folder, HTML in names, chat that looks like a line of the
  server, damaged files, and passwords in error texts and the log.

No test touches real settings, a real save folder or the internet. An error in a button's code fails the test, although Qt
only prints it (`raised` in `conftest.py`).

## What an update can break

| Update | What notices | What to do |
|---|---|---|
| The server | `check_server.py`. `tests/` and CI do not have it and stay green | DEVELOPING.md, *After an update of the server* |
| PySide6 | CI takes the newest, so a push can fail without a fault of ours. The Windows release has a fixed version | Compare with the last green run. Fix it, or limit the version in `pyproject.toml` |
| Python | CI takes the newest 3.14 for the tests. The Windows release has a fixed version | The audit says when to raise it |
| ruff or mypy | CI takes the newest: a new rule can fail a push | Follow the rule or turn it off |
| A renamed button or function | The tests that use it. `hard-test` and `try-live` use the window too, and CI does not run them | Run `hard-test` after a larger change |
| A website that `audit` asks | It prints `LOOK not checked` and goes on | Correct `facts.py` |

- `breaks.py` reads the code each time, so it needs no care when the code changes.
- `tests/old_files.py` runs with the code of the newest release and with today's. If a function that it uses gets another name,
  it has to know both until the next release.
- A new release of the app needs nothing: the tests find its tag by themselves.

## Adding a test

- Add one if a user would notice the fault. Break the code once and see the test fail.
- Extend a test that already has the situation before you write a new one.
- Leave out timeouts, retries, indentation, sizes of logs and backups, and what `check_server.py` compares.
- Random tests, tests that need a server, and tests that take more than two seconds belong in a skill and not in `tests/`.
