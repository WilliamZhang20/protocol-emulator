#!/usr/bin/env bash
# Exhaustive edge check of the switch-grid routing graph on a GDS run, and
# its per-edge delay table (tools/sta/edges.py; the edge list is
# tools/sta/edges_grid15.json from the compiler's fabric_graph/exhaustive.py).
#   tools/sta/edges.sh RUN_DIR OUT_DIR [CASES.json]
# Writes OUT_DIR/delays.json ({corner: {edge: ns}}); exits 1 if any edge
# of the graph is missing from the layout. Environment as tools/sta/run.sh.
set -euo pipefail
RUN=$(realpath "$1"); OUT=$(realpath -m "$2")
HERE=$(cd "$(dirname "$0")" && pwd)
CASES=$(realpath "${3:-$HERE/edges_grid15.json}")
NETLIST=${STA_NETLIST:-$RUN/final/nl/tt_um_protocol_emulator.nl.v}
mkdir -p "$OUT"
python3 "$HERE/edges.py" tcl "$NETLIST" "$CASES" "$OUT/edges.tcl"
STA_SWITCH_CHAINS=full "$HERE/run.sh" "$RUN" "$OUT" "$OUT/edges.tcl" > "$OUT/run.txt" 2>&1 || true
python3 "$HERE/edges.py" report "$OUT" "$CASES" "$OUT/delays.json"
