#!/usr/bin/env bash
# Configuration-aware STA of every compiled program for a contract on one GDS
# run: per program and corner, setup/hold worst slack, and every control-actor
# output the program uses with its worst slack (paths through a combinational
# actor's cut buffer, or from and to a registered actor's output flop).
#   tools/sta/sweep.sh RUN_DIR OUT_DIR CONTRACT [PROGRAM...]
set -euo pipefail
RUN=$(realpath "$1"); OUT=$(realpath -m "$2"); CONTRACT=$3; shift 3
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
COMPILED=${COMPILED_DIR:-$REPO/experiments/grid_fabric/reorg/compiled}
case $CONTRACT in *_grid15|*_grid15_dual) COMPILED=${COMPILED_DIR:-$REPO/experiments/grid_fabric/reorg/grid15/compiled_sw} ;; *_sw) COMPILED=${COMPILED_DIR:-$REPO/experiments/grid_fabric/reorg/compiled_sw} ;; esac
# A configured program's routes are timed whole: keep the switch chains
# (mesh_chip.sdc cuts them for unconfigured signoff only).
export STA_SWITCH_CHAINS=full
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
# ACTOR=1 chips: paths through each actor_cut buffer. ACTOR=2 chips: paths
# from and to each actor output flop (the net its Q drives is *registered.r;
# -to the D pin: OpenSTA 2.7 segfaults on -to an instance).
foreach c [get_cells -quiet -hierarchical *actor_cut_buf] {
  set x [get_pins -of_objects \$c -filter "direction == output"]
  set paths [find_timing_paths -through \$x -path_delay max -group_path_count 1]
  if {[llength \$paths]} { puts "[get_full_name \$c] [get_property [lindex \$paths 0] slack]" }
}
foreach n [get_nets -quiet -hierarchical *actor.out*registered.r] {
  set q [get_pins -quiet -of_objects \$n -filter "direction == output"]
  if {![llength \$q]} continue
  set f [get_cells -of_objects \$q]
  # Read each slack before the next search: a search frees the last one's paths.
  set worst {}
  foreach dir [list -from -to] obj [list \$f [get_pins -of_objects \$f -filter "name == D"]] {
    set paths [find_timing_paths \$dir \$obj -path_delay max -group_path_count 1]
    if {[llength \$paths]} {
      set s [get_property [lindex \$paths 0] slack]
      if {\$worst eq {} || \$s < \$worst} { set worst \$s }
    }
  }
  if {\$worst ne {}} { puts "[get_full_name \$n] \$worst" }
}
sta::redirect_file_end
TCL
  "$HERE/run.sh" "$RUN" "$d" "$d/extra.tcl" > "$d/run.txt" 2>&1 || echo "$p: STA failed (see $d)"
done
python3 - "$OUT" "${progs[@]}" <<'PY'
import os, sys, re
from pathlib import Path
out = Path(sys.argv[1])
bad, worst = [], []
corners = ["nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C"]
print(f"{'program':40s} {'setup slow':>10s} {'hold fast':>10s} {'hold slow':>10s}  actor outputs timed (worst slow slack)")
for p in sys.argv[2:]:
    row = {}
    for c in corners:
        f = out / p / c / "summary.txt"
        row[c] = dict(l.split()[:2] for l in f.read_text().splitlines()) if f.exists() else {}
    a = out / p / "nom_slow_1p08V_125C" / "actors.txt"
    acts = [l.split() for l in a.read_text().splitlines() if not l.startswith('Warning')] if a.exists() else []
    actor = f"{len(acts)} ({min(float(s) for _, s in acts):.3f})" if acts else "0"
    g = lambda c, k: row[c].get(k, "FAIL")
    print(f"{p:40s} {g(corners[0],'setup_ws'):>10s} {g(corners[2],'hold_ws'):>10s} {g(corners[0],'hold_ws'):>10s}  {actor}")
    vals = [g(corners[0], 'setup_ws'), g(corners[2], 'hold_ws'), g(corners[0], 'hold_ws')]
    if any(v == "FAIL" or float(v) < 0 for v in vals) or (acts and min(float(s) for _, s in acts) < 0):
        bad.append(p)
    else:
        worst.append((float(vals[0]), p))
worst.sort()
print(f"{len(sys.argv) - 2} programs; {len(bad)} failing {bad}; worst setup slow "
      f"{worst[0][0] if worst else 'n/a'} ({worst[0][1] if worst else ''})")
# STA_GATE=1 (CI): every compiled program must meet timing configured.
sys.exit(1 if bad and os.environ.get("STA_GATE") == "1" else 0)
PY
