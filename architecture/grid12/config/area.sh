#!/usr/bin/env bash
# Run from the repository root with the same library as make temporal-area.
set -eu
: "${LIBERTY:?set LIBERTY to the SG13 typical Liberty file}"
out=build/loader
yosys=${YOSYS:-yosys}
"${PEAK_PYTHON:-.tools/peak39/bin/python}" -m architecture.grid12.config.compare "$out" --yosys "$yosys"
for top in serial_bank token_bank indexed_bank; do
  "$yosys" -p "
    read_liberty -lib -ignore_miss_func $LIBERTY
    read_verilog -DSYNTHESIS -sv src/config_latch.v src/config_block.v $out/config_shift.v $out/config_byte_token.v architecture/grid12/config/bank.sv
    hierarchy -check -top $top
    synth -flatten -noabc
    dfflibmap -liberty $LIBERTY
    abc -liberty $LIBERTY
    clean
    check -assert
    stat -liberty $LIBERTY
  " >"$out/$top.log" 2>&1
  grep 'Chip area' "$out/$top.log"
done
# Use exactly the production synthesis recipe with a different source root.
make temporal-area BUILD_DIR="$out" LIBERTY="$LIBERTY" YOSYS="$yosys" \
  AREA_REPLACE="src/project.v src/config_block.v src/temporal_soc.v src/temporal_grid.v src/temporal_array.v" >"$out/page.log" 2>&1
grep 'Chip area' "$out/page.log"
