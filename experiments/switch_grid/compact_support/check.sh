#!/usr/bin/env bash
# Arguments are the scratch directory and IHP typical standard cell Liberty.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -m "$1")
lib=$(realpath "$2")
python3 "$here/study.py" "$out" "$lib"
cd "$out"
for job in proof_host proof_cfg proof_edge41 host00 host11 edge00 edge41 cfg0 cfg4; do
    "${YOSYS:-yosys}" -s "$job.ys" >"$job.log" 2>&1 || { tail -30 "$job.log"; exit 1; }
    echo "$job"
    grep -E 'Chip area for module|Equivalence successfully proven|SAT proof finished' "$job.log"
done
