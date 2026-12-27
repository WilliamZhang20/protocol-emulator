#!/bin/bash
set -eu
mkdir -p build/blind
rtl=$(python3 -c 'from architecture.grid12.placement.profile import RTL; print(" ".join("src/"+x+".v" for x in RTL))')
verilator --cc --exe --build -j 6 --assert --timing -Wno-fatal -DGRID_STREAM_ASSERT -DGRID12 -DLUT_CASCADE -DFUNCTIONAL -Isrc --top-module tt_um_protocol_emulator --Mdir build/blind/obj $rtl test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v "$PWD/experiments/sigrok/blind/pins.cpp"
