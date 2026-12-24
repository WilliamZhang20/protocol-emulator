#!/usr/bin/env bash
# Compile from source, generate the dual32 cb-byte RTL and load over chip pins.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
rtl=$(cd "$here/../../.." && pwd)
compiler=$(cd "${1:?supply the compiler checkout}" && pwd)
cli=${SPATIAL_FRONTEND:-"$compiler/target/debug/spatial"}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir "$work/programs"
python3 "$here/prepare_dual.py" "$work"
cp "$compiler"/examples/usb_device{,_in}.spt "$work/programs/"
for source in "$work"/programs/*.spt; do
  "$cli" build --target grid15-dual "$source"
done
sim=(make -C "$work/test" SIM=verilator GRID15=1 LUT_CASCADE=1
     CHIP_COMPILED="$work/programs/target" CHIP_CONTRACT=mesh_3x5_edgeio_d_grid15_dual)
"${sim[@]}" COCOTB_TEST_FILTER=chip_compiled_programs COCOTB_RESULTS_FILE="$work/normal.xml"
"${sim[@]}" COCOTB_TEST_MODULES=usb_crc_pins COCOTB_RESULTS_FILE="$work/retry.xml"
