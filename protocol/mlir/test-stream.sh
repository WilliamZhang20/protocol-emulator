#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
tool=${PROTOCOL_OPT:-build/protocol-opt}
out=build/stream
mkdir -p "$out"
pins='{"sck":0,"miso":1,"mosi":2,"crc_fault":3}'
compile() {
  "$tool" "protocol/mlir/examples/$1.mlir" --grid12 50000000 --ping-pong "$out/$2" "$pins" "$3" "${@:4}"
}
compile spi_stream spi 8
compile spi_stream paged_spi 8 --pages protocol/mlir/examples/grid12/prefetch.mlir
"$tool" protocol/mlir/examples/alternating_adc.mlir --grid12 50000000 --ping-pong "$out/pair" '{"sck":0,"miso":1,"aux":2}' 8
compile edge_rx adc 32
compile edge_rx full_bank 1024
compile spi_stream full_duplex 512
compile edge_tx pixels 64
compile edge_rx checked 8 --crc writer crc8
compile edge_tx protected_tx 8 --crc reader crc16
# Exercise identical RX plan contents on filesystems with coarse timestamps.
touch -r "$out/pair.h" "$out/checked.h"
for site in 1 3 4 6 7 8 9 11; do
  sed "s/grid12.site = 4/grid12.sram, grid12.site = $site/" protocol/mlir/examples/grid12/pages.mlir >"$out/pages$site.mlir"
  "$tool" "$out/pages$site.mlir" --pages "$out/pages$site"
done
"$tool" protocol/mlir/examples/grid12/prefetch.mlir --pages "$out/prefetch"
rtl=$(sed -n 's/^    - "\([^"]*\.v\)"$/src\/\1/p' info.yaml)
verilator --cc --exe --build -j 6 --assert --timing -Wno-fatal \
  -DGRID_STREAM_ASSERT -DGRID12 -DLUT_CASCADE -DFUNCTIONAL -Isrc \
  --top-module tt_um_protocol_emulator --Mdir "$out/obj" $rtl \
  test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v \
  -CFLAGS "-I$PWD/$out -I$PWD/protocol/mlir" "$PWD/protocol/mlir/stream_pins.cpp"
"$out/obj/Vtt_um_protocol_emulator" --generate
for name in bank long; do
  "$tool" "$out/$name.mlir" --pages "$out/$name"
done
"$out/obj/Vtt_um_protocol_emulator"
