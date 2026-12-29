---
name: release
description: Release wf2-servergui, or replace the current release under the same version, and check the published files. Use when the user asks to release, re-release or tag, or to check whether a release is good.
---

# Release

Only when the user asks for it. A yes to committing or pushing is not a yes to a release.

1. `git fetch`, and look at `git log origin/main` and `gh run list`. Another conversation may be releasing: if a
   run is in progress, wait for it.
2. Run ruff and pytest. If starting, saving, events or the console changed, run the `try-live` skill too.
   If the look changed, retake the screenshots. Before a new version run its `running.py`, `restore.py`, `manage.py`,
   `split.py`, `cars.py` and `protons.py` as well, and the `hard-test` skill with new seeds.
   - Before every release run `.venv/bin/python tools/check_server.py`, outside the sandbox. The user's server must be
     stopped: ask, do not stop it. If something does not fit or has changed, tell the user before going on
     (`docs/DEVELOPING.md`, *After an update of the server*).
   - Before a larger release run the `audit` skill too.
3. Commit and push to `main`, if the user has approved that.
4. Which version: ask. Suggest a new number, because the app's update notice does not notice a replaced release. The
   user decided this with 0.2. Three numbers, such as `v0.3.0`: the tag is in the file names and in the app. Put the
   same version into `pyproject.toml` and the example in `docs/DEVELOPING.md` before step 3.
5. Run in the background, outside the sandbox. It takes about 5 minutes:

       .claude/skills/release/release.sh ship v0.3.0

   It waits for CI on `main`, moves the tag, waits for the release, and then checks the signature and that the
   zip and the wheel hold exactly the tagged code. It stops at the first failure and prints CI's log.
6. Read the release notes (`gh release view v0.3.0`) and correct what is no longer true, such as known issues.
   A new release has automatic notes. Write ours, with the changes since the last release only, with
   `gh release edit v0.3.0 --notes-file FILE`.
7. If the user has allowed it, install the new wheel: `pipx install --force WHEEL`.
8. Report what was checked. After a replaced release, say that earlier downloads show the same version number.

`release.sh check v0.3.0` only checks what is published and changes nothing.

A change to `launcher/` or `ui/icon.ico` needs a newly signed launcher: `docs/DEVELOPING.md`, *The committed launcher*.
