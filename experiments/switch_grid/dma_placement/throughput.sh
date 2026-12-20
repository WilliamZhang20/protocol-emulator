#!/usr/bin/env bash
# Isolate DMA bandwidth with continuously ready consumers and valid producers.
set -eu
cd "$(git rev-parse --show-toplevel)"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export PATH="$PWD/.tools/oss-cad-suite/bin:$PATH"
sed -n '/^module mesh (/,/^);/p' src/mesh.v > "$work/mesh.v"
cat >> "$work/mesh.v" <<'RTL'
  assign rd_ready = 1;
  assign rd2_ready = 1;
  assign wr_valid = 1;
  assign wr2_valid = 1;
  assign wr_data = 16'h155;
  assign wr2_data = 8'haa;
endmodule
RTL
iverilog -g2012 -DFUNCTIONAL -s dma_throughput_tb -o "$work/sim" \
    "$work/mesh.v" src/mesh_soc.v src/stream_*.v src/sram_*.v \
    test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v \
    experiments/switch_grid/dma_placement/dma_throughput_tb.sv
vvp "$work/sim"
iverilog -g2012 -DFUNCTIONAL -s packet_accounting_tb -o "$work/packets" \
    "$work/mesh.v" src/mesh_soc.v src/stream_*.v src/sram_*.v \
    test/models/RM_IHPSG13_1P_{core_behavioral,1024x8_c2}_bm_bist.v \
    experiments/switch_grid/dma_placement/packet_accounting_tb.sv
vvp "$work/packets"
