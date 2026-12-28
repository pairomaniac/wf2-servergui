#!/bin/bash
# spam.sh [PYTEST ARGUMENTS]: the random sessions $SEED and on, $SESSIONS of them, or what the arguments name.
here=$(dirname "$(realpath "$0")")
repo=$(realpath "$here/../../..")
cd "$repo" || exit 1
export PYTHONPATH="$repo/tests" PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen
[ $# -gt 0 ] || set -- "$here/test_spam.py::test_spam"
timeout "${LIMIT:-110}" .venv/bin/pytest -q -p no:cacheprovider -p conftest --rootdir="$repo" --tb=short "$@"
code=$?
[ $code -ne 124 ] || echo "Stopped after ${LIMIT:-110} seconds. A dialog may be waiting for an answer."
exit $code
