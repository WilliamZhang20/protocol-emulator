#!/usr/bin/env bash
# One reproducible Ethernet clock/jitter trial on a freshly compiled image.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
compiler=$(cd "${1:?supply the compiler checkout}" && pwd)
cli=${SPATIAL_FRONTEND:-"$compiler/target/debug/spatial"}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
python3 "$here/prepare_dual.py" "$work"
cp "$compiler/examples/ethernet_rx.spt" "$work/"
"$cli" build "$work/ethernet_rx.spt"
make -C "$work/test" SIM=verilator GRID15=1 LUT_CASCADE=1 \
  CHIP_COMPILED="$work/target" CHIP_CONTRACT=mesh_3x5_edgeio_d_grid15_dual \
  COCOTB_TEST_MODULES=cocotb_tests.protocol_margins COCOTB_TEST_FILTER=ethernet_margin
