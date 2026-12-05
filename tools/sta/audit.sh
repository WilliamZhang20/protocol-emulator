#!/usr/bin/env bash
# Sign-off audit of a CI GDS run, all three corners: tools/sta/run.sh with
# audit.tcl (every check type, preset/clear arcs) and an SDC that times what
# mesh_chip.sdc leaves out. The configuration write's hold check
# (clk -> cfg_strobe) is a false path there; the write holds data and address
# a full clock after the latches close (config_store.v), so here it is
# checked at the strictest same-edge requirement instead (hold multicycle 1
# against setup multicycle 2 puts it on the closing edge).
#   tools/sta/audit.sh RUN_DIR OUT_DIR      (env as for run.sh)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
OUT=$(realpath -m "$2"); mkdir -p "$OUT"
grep -q '^set_false_path -hold -from \[get_clocks {clk}\] -to \[get_clocks {cfg_strobe}\]$' "$REPO/src/mesh_chip.sdc" \
  || { echo "mesh_chip.sdc no longer has the expected config-write hold exception: update audit.sh" >&2; exit 1; }
sed 's/^set_false_path -hold -from \[get_clocks {clk}\] -to \[get_clocks {cfg_strobe}\]$/set_multicycle_path -hold 3 -from [get_clocks {clk}] -to [get_clocks {cfg_strobe}]/' \
  "$REPO/src/mesh_chip.sdc" > "$OUT/audit.sdc"
STA_SDC="$OUT/audit.sdc" "$HERE/run.sh" "$1" "$OUT" "$HERE/audit.tcl"
