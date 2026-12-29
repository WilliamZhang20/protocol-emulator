#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=build/stream
mkdir -p "$out"
drivers=$PWD/test/stream
obj=$out/obj
if [[ ${1:-} == --fresh ]]; then
  drivers=${GRID12_DRIVERS:?Set GRID12_DRIVERS to the native host headers}
  obj=$out/native-obj
  for fixture in test/stream/fixtures/*; do
    cmp "$fixture" "$out/${fixture##*/}"
  done
else
  cp test/stream/fixtures/* "$out/"
fi
rtl=$(sed -n 's/^    - "\([^"]*\.v\)"$/src\/\1/p' info.yaml)
verilator --cc --exe --build -j 6 --assert --timing -Wno-fatal \
  -DGRID_STREAM_ASSERT -DGRID12 -DLUT_CASCADE -DFUNCTIONAL -Isrc \
  --top-module tt_um_protocol_emulator --Mdir "$obj" $rtl \
  test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v \
  -CFLAGS "-I$PWD/$out -I$drivers" "$PWD/test/stream/stream_pins.cpp"
"$obj/Vtt_um_protocol_emulator"
