# wf2-servergui

GUI for configuring and running a Wreckfest 2 dedicated server, for Windows and Linux (Steam/Proton).

**Early development.** It edits the server's main settings (`server_config.scnf`) and the
event loops, cups, roles and bans, and shows the tracks. It starts and stops the server, sends console commands and shows the
log. Settings can be saved only while the server is stopped; every save makes a backup beside the
file. Backups contain the server password.

On Linux, start the server once in Steam first, so that its Proton prefix exists.

Not affiliated with Bugbear Entertainment or THQ Nordic.

## Run from source

Needs Python 3.11 or newer.

    python3 -m venv .venv
    .venv/bin/pip install -e .
    .venv/bin/wf2-servergui

On Windows use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.

Working on the code: [docs/DEVELOPING.md](docs/DEVELOPING.md).

## Licence

[MIT](LICENSE)
