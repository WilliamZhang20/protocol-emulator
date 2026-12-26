#!/usr/bin/env bash
# Replay all configured images against a finished LibreLane run.
# Use the environment of tools/sta/run.sh. Argument 1 is the physical directory.
set -euo pipefail
repo=$(cd "$(dirname "$0")/../../.." && pwd)
physical=$(realpath "$1")
run=$physical/src/runs/cost
out=$physical/extracted
export STA_SDC="$physical/src/mesh_chip.sdc"
net=$run/final/nl/tt_um_protocol_emulator.nl.v
spef=$run/final/spef/nom/tt_um_protocol_emulator.nom.spef
for file in "$net" "$spef" "$STA_SDC"; do
    [[ -s "$file" ]] || { echo "Missing signoff input $file" >&2; exit 1; }
done
cases=("$physical"/cases/compiled*.tcl)
[[ ${#cases[@]} == 84 ]] || { echo "Expected 84 timing cases" >&2; exit 1; }
mkdir -p "$out"
export STA_SWITCH_CHAINS=full
export run out repo
printf '%s\0' "${cases[@]}" | xargs -0 -P "${CASE_JOBS:-4}" -n1 bash -ec '
    dir="$out/$(basename "$1" .tcl)"
    mkdir -p "$dir"
    bash "$repo/tools/sta/run.sh" "$run" "$dir" "$1" > "$dir/results.log"
    if grep -Eq "no parasitics|Warning: .*pin .*not found|^Error:" "$dir"/*/sta.log; then
        echo "Incomplete STA for $1" >&2
        exit 1
    fi
' replay
python3 - "$out" <<'PY'
from pathlib import Path
import sys
import math
reports = list(Path(sys.argv[1]).glob('compiled*/*/summary.txt'))
if len(reports) != 84*3:
    raise SystemExit(f'Expected 252 reports, got {len(reports)}')
failed = False
for field in ('setup_ws', 'hold_ws'):
    values = [(float(dict(line.split() for line in p.read_text().splitlines())[field]), p)
              for p in reports]
    if not all(math.isfinite(x) for x, _ in values):
        raise SystemExit('Unconstrained timing check')
    slack, path = min(values)
    print(field, slack, path)
    failed |= slack < 0
sys.exit(int(failed))
PY
