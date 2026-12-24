#!/usr/bin/env bash
# Use an isolated compiler built with channel_compiler.patch and a generated
# full-width cb-base mesh. Never install these images in the production tree.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rtl=$(cd "$here/../../.." && pwd)
compiler=$(cd "${1:?supply the patched compiler checkout}" && pwd)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -p "$work/test" "$work/programs"
cp -r "$rtl/src" "$work/"
cp "$rtl"/build/edge_study/cb-base/mixed/{mesh,tile_shifter,shifter_pe}.v "$work/src/"
cp -r "$rtl"/test/{Makefile,cocotb_tests,models,peers,tb.v} "$work/test/"
cp "$compiler/experiments/heldout/can_window_test.py" "$work/test/"
(cd "$work" && patch -s -p1 < "$here/channel_test.patch" && patch -s -p1 < "$here/channel_can.patch")
export SPATIAL_RTL_DIR="$work"
cd "$compiler"
cli=${SPATIAL_FRONTEND:-"$compiler/target/debug/spatial"}
cp examples/{ethernet_rx,ethernet_tx_coded,usb_device,usb_device_in,crc_link_trace,usb}.spt \
  experiments/heldout/can_window.spt "$work/programs/"
PYTHONPATH=experiments/arch_study python3 - "$work/programs" <<'PY'
from corpus import generate
from pathlib import Path
import sys
name = 'combo_sfull16_sfull16_stx37.spt'
(Path(sys.argv[1])/name).write_bytes(generate('combos3')[name])
PY
for source in "$work"/programs/*.spt; do
  "$cli" build --target grid15 "$source"
done
# Give the restart event its own host pulse, so the probe independently
# tests each port without also routing the shifter's done signal.
for cell in 6 7 9 10 13; do
  src="$work/programs/can_$cell.spt"
  sed -e 's/restart: bits.done/restart: reset_crc/' \
      -e '/^flag no_end/i event reset_crc' \
      -e '/^test /i export fn reset_engine() { fire reset_crc }' \
      -e '/^    frames.write_packet/i\    reset_engine()' \
      experiments/heldout/can_window.spt >"$src"
  SPATIAL_CB_TEST_CELL=$cell APPTAINERENV_SPATIAL_CB_TEST_CELL=$cell \
    "$cli" build --target grid15 "$src"
  python3 - "$work/programs/target" "$cell" <<'PY'
from pathlib import Path
import json, sys
cell = int(sys.argv[2])
load = next(Path(sys.argv[1]).glob(f'can_{cell}.*.load.json'))
assert {(i['kind'],i['cell']) for i in json.loads(load.read_text())['pe_held']} == {
    ('shifter',cell), ('crc',15)}
PY
done
INCLUDE_EXPERIMENTAL_PROGRAMS=1 make -C "$work/test" SIM=verilator GRID15=1 LUT_CASCADE=1 \
  CHIP_COMPILED="$work/programs/target" COCOTB_TEST_FILTER=chip_compiled_programs \
  COCOTB_RESULTS_FILE="$work/results.xml"
tools/test_grid15_pins.sh
