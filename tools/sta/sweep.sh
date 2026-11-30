#!/usr/bin/env bash
# Configuration-aware STA of every compiled program for a contract on one GDS
# run: per program and corner, setup/hold worst slack, and every control-actor
# output the program routes to a timed endpoint with its worst slack.
#   tools/sta/sweep.sh RUN_DIR OUT_DIR CONTRACT [PROGRAM...]
set -euo pipefail
RUN=$(realpath "$1"); OUT=$(realpath -m "$2"); CONTRACT=$3; shift 3
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
COMPILED=$REPO/experiments/grid_fabric/reorg/compiled
NETLIST=$RUN/final/nl/tt_um_protocol_emulator.nl.v
mkdir -p "$OUT"
progs=("$@")
[ ${#progs[@]} -eq 0 ] && mapfile -t progs < <(ls "$COMPILED" | sed -n "s/\.$CONTRACT\.hex$//p" | sort)
for p in "${progs[@]}"; do
  d=$OUT/$p; mkdir -p "$d"
  python3 "$HERE/config_case.py" "$NETLIST" "$COMPILED/$p.$CONTRACT" "$d/case.tcl" > "$d/case.txt"
  cat > "$d/extra.tcl" <<TCL
source $d/case.tcl
sta::redirect_file_begin \$::env(OUT)/actors.txt
foreach c [get_cells -hierarchical *actor_cut_buf] {
  set x [get_pins -of_objects \$c -filter "direction == output"]
  set paths [find_timing_paths -through \$x -path_delay max -group_path_count 1]
  if {[llength \$paths]} { puts "[get_full_name \$c] [get_property [lindex \$paths 0] slack]" }
}
sta::redirect_file_end
TCL
  "$HERE/run.sh" "$RUN" "$d" "$d/extra.tcl" > "$d/run.txt" 2>&1 || echo "$p: STA failed (see $d)"
done
python3 - "$OUT" "${progs[@]}" <<'PY'
import sys, re
from pathlib import Path
out = Path(sys.argv[1])
corners = ["nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C"]
print(f"{'program':40s} {'setup slow':>10s} {'hold fast':>10s} {'hold slow':>10s}  actor outputs timed (worst slow slack)")
for p in sys.argv[2:]:
    row = {}
    for c in corners:
        f = out / p / c / "summary.txt"
        row[c] = dict(l.split()[:2] for l in f.read_text().splitlines()) if f.exists() else {}
    a = out / p / "nom_slow_1p08V_125C" / "actors.txt"
    acts = [l.split() for l in a.read_text().splitlines()] if a.exists() else []
    actor = f"{len(acts)} ({min(float(s) for _, s in acts):.3f})" if acts else "0"
    g = lambda c, k: row[c].get(k, "FAIL")
    print(f"{p:40s} {g(corners[0],'setup_ws'):>10s} {g(corners[2],'hold_ws'):>10s} {g(corners[0],'hold_ws'):>10s}  {actor}")
PY
