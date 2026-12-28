#!/bin/bash
# run.sh SCRIPT [ARGUMENTS]: run a lab script on a virtual screen of its own, for at most 100 seconds or $LIMIT.
# Not xvfb-run: two that start together can get the same screen, and the first to end takes it away.
here=$(dirname "$(realpath "$0")")
repo=$(realpath "$here/../../..")
export PYTHONPATH="$here" PYTHONDONTWRITEBYTECODE=1
unset WAYLAND_DISPLAY XAUTHORITY
number=$(mktemp)
Xvfb -displayfd 3 -screen 0 1280x1024x24 -nolisten tcp 3>"$number" 2>/dev/null &
screen=$!
trap 'kill $screen 2>/dev/null; rm -f "$number"' EXIT
for _ in $(seq 50); do [ -s "$number" ] && break; sleep 0.1; done
[ -s "$number" ] || { echo "Xvfb did not start"; exit 1; }
DISPLAY=:$(cat "$number")
export DISPLAY
timeout "${LIMIT:-100}" "$repo/.venv/bin/python" -u "$@" 2>&1 | grep --line-buffered -v propagateSizeHints
exit "${PIPESTATUS[0]}"
