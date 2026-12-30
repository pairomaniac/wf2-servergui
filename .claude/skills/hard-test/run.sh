#!/bin/bash
# run.sh [FIRST_SEED] [SESSIONS]: everything that needs no server, at the same time. Fails if any part does.
here=$(dirname "$(realpath "$0")")
seed=${1:-0}
export SESSIONS=${2:-40}
"$here/../../../.venv/bin/python" "$here/solver.py" "$seed" & jobs=($!)
"$here/spam.sh" "$here/test_text.py::test_text_fits" & jobs+=($!)
"$here/spam.sh" "$here/test_text.py::test_the_state_can_be_read" & jobs+=($!)
SEED=$seed "$here/spam.sh" "$here/test_damaged.py" & jobs+=($!)
export SESSIONS=$(((SESSIONS + 1) / 2))
for part in 0 1 2 3 4 5; do
  SEED=$((seed + part * SESSIONS)) "$here/spam.sh" & jobs+=($!)
done
for part in 0 1 2 3 4 5 6 7; do
  LIMIT=170 PART=$part OF=8 SEED=$seed "$here/spam.sh" "$here/test_pairs.py" & jobs+=($!)
done
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
[ $failed = 0 ] && echo "All passed." || echo "Something failed."
exit $failed
