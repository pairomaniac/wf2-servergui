#!/bin/bash
# run.sh SCRIPT [ARGUMENTS]: run a lab script on a virtual screen, for at most 100 seconds.
here=$(dirname "$(realpath "$0")")
repo=$(realpath "$here/../../..")
export PYTHONPATH="$here" PYTHONDONTWRITEBYTECODE=1
env -u WAYLAND_DISPLAY -u XAUTHORITY timeout 100 xvfb-run -a "$repo/.venv/bin/python" -u "$@" 2>&1 | grep -v propagateSizeHints
exit "${PIPESTATUS[0]}"
