# wf2-servergui

GUI for configuring and running a Wreckfest 2 dedicated server, for Windows and Linux (Steam/Proton).

**Early development.** It opens an empty window; nothing can be configured yet.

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
