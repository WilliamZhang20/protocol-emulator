#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
out=../../../build/memory-study
mkdir -p "$out"
export TMPDIR="$(realpath "$out")"
for pages in 0 1; do
  exe="$out/bank$pages"
  iverilog -g2012 -DFUNCTIONAL -s memory_tb -Pmemory_tb.PAGES="$pages" -o "$exe" \
    memory_tb.sv shared_rx.sv ../../../src/page_rx.v \
    ../../../src/{stream_memory,stream_reader,stream_writer,stream_bank,sram_wrapper,sram_pin_ff,sram_pin_buf,sram_pin_dly}.v \
    ../../../test/models/RM_IHPSG13_1P*.v
  for pressure in 0 1 2 3; do
    for period in 4 8 10 16 20 40 160; do
      vvp "$exe" +period="$period" +pressure="$pressure"
    done
  done
  for period in 10 16 20 24 40; do
    vvp "$exe" +period="$period" +pressure=2 +gap=16
  done
done
iverilog -g2012 -DFUNCTIONAL -s read_service_tb -o "$out/read" read_service_tb.sv \
  ../../../src/{stream_memory,stream_reader,stream_bank,sram_wrapper,sram_pin_ff,sram_pin_buf,sram_pin_dly}.v \
  ../../../test/models/RM_IHPSG13_1P*.v
for busy in 0 1; do
  for crossing in 0 1; do
    for period in 1 2 4 5 6 8 16; do
      vvp "$out/read" +busy="$busy" +crossing="$crossing" +period="$period"
    done
  done
done
for period in 5 6 8 16; do
  vvp "$out/read" +busy=1 +period="$period" +gap=16
done
