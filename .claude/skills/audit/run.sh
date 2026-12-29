#!/bin/bash
# run.sh [SEED]: all checks of the audit that need no server, in about a minute and a half. Changes nothing in the repository.
# Needs the internet and MinGW, and runs outside the sandbox. What needs a look is printed last.
here=$(dirname "$(realpath "$0")"); repo=$(realpath "$here/../../.."); hard="$here/../hard-test"
cd "$repo" || exit 1
seed=${1:-$RANDOM}; python=.venv/bin/python
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
export QT_QPA_PLATFORM=offscreen PYTHONDONTWRITEBYTECODE=1
last=$(git tag --sort=-v:refname | head -1)
mkdir "$work/old"; git archive "$last" src | tar -x -C "$work/old"

quick() { .venv/bin/ruff check . && .venv/bin/mypy && .venv/bin/mypy --platform win32; }
# Folders as "Käyttäjä ö & 'x'", and a system in Finnish.
# SteamCMD does not work with such letters, and the app refuses them. Its tests get the other signs only.
odd() {
  mkdir "$work/odd"; export LC_ALL=fi_FI.UTF-8
  $python -m pytest -q -p no:cacheprovider --basetemp="$work/odd/Käyttäjä ö & 'x' #1 %20" --ignore=tests/test_steamcmd.py tests &&
  $python -m pytest -q -p no:cacheprovider --basetemp="$work/odd/a & 'x' #1 %20" tests/test_steamcmd.py
}
conditions() { OLD_SOURCE="$work/old/src" "$hard/spam.sh" "$here/test_conditions.py"; }
start() { name=$1; shift; { "$@"; echo "exit $?"; } > "$work/$name.txt" 2>&1 & }

start quick quick
start facts $python "$here/facts.py"
start alone "$here/alone.sh"
start odd odd
start conditions conditions
start hard "$hard/run.sh" "$seed"
wait
start breaks $python "$here/breaks.py" "$seed"  # alone: it takes all processors
wait
echo "Seed $seed. The newest release is $last."
for name in quick facts alone odd conditions hard breaks; do
  file="$work/$name.txt"
  if [ "$(tail -1 "$file")" = "exit 0" ] && ! grep -q '^LOOK' "$file"; then
    echo "ok    $name: $(grep -E 'passed|places|Success|answer' "$file" | tail -1)"
  else
    echo "LOOK  $name"
    grep -E '^LOOK|^    [-+] |^FAILED|^E   +[A-Z]|^SKIPPED|error|passed|failed|not noticed' "$file" | cut -c1-200 | sed 's/^/        /' | head -60
  fi
done
