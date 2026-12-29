#!/bin/bash
# run.sh [FIRST_SEED] [SESSIONS]: everything that needs no server, at the same time. Fails if any part does.
here=$(dirname "$(realpath "$0")")
seed=${1:-0}
export SESSIONS=${2:-40}
"$here/../../../.venv/bin/python" "$here/solver.py" "$seed" & jobs=($!)
"$here/spam.sh" "$here/test_text.py::test_text_fits" & jobs+=($!)
SEED=$seed "$here/spam.sh" "$here/test_damaged.py" & jobs+=($!)
for part in 0 1 2; do
  SEED=$((seed + part * SESSIONS)) "$here/spam.sh" & jobs+=($!)
done
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
[ $failed = 0 ] && echo "All passed." || echo "Something failed."
exit $failed
