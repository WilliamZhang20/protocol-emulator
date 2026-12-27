#!/bin/bash
# Same Liberty functions as synthesis, without interconnect delay.
set -eu
out=build/blind
mkdir -p "$out"
"${YOSYS:-yosys}" -qp "read_liberty -ignore_miss_func -ignore_miss_dir $LIBERTY; write_verilog -noattr $out/cells.v"
sources=("$out/cells.v" "$1" test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v)
iverilog -g2012 -DFUNCTIONAL -DSIM -s gate_trial -o "$out/gates" "${sources[@]}" experiments/sigrok/blind/gates.sv
verilator --cc --exe --build -j 6 --timing -Wno-fatal -DFUNCTIONAL -DSIM \
  --top-module tt_um_protocol_emulator --Mdir "$out/gobj" "${sources[@]}" \
  "$PWD/experiments/sigrok/blind/pins.cpp"
