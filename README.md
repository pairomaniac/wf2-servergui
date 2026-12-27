# wf2-servergui

GUI for configuring and running a Wreckfest 2 dedicated server, for Windows and Linux (Steam/Proton).

Early development. Not affiliated with Bugbear Entertainment or THQ Nordic.

## Run from source

    python3 -m venv .venv
    .venv/bin/pip install -e '.[dev]'
    git config core.hooksPath .githooks
    .venv/bin/wf2-servergui

On Windows use `py -m venv .venv` and `.venv\Scripts\` instead of `.venv/bin/`.
