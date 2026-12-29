#!/usr/bin/env bash
set -eu
dir=$(dirname "$0")
mkdir -p build/rows
for spec in temporal_memory:1:0:0 rows:1:0:0 rows:1:1:0 rows:2:0:0 rows:2:1:0 rows:2:1:1 rows:2:0:1 rows:2:1:1:1 rows:2:1:1:2; do
  IFS=: read -r top writers dual prefetch crc <<<"$spec"
  params=""
  if [[ $top == rows ]]; then
    params="chparam -set W $writers -set DUAL $dual -set PREFETCH $prefetch -set CRC ${crc:-0} rows;"
  fi
  log=build/rows/${spec//:/_}.log
  "${YOSYS:-yosys}" -p "
    read_liberty -lib -ignore_miss_func $LIBERTY
    read_verilog -sv -lib src/sram_wrapper.v
    read_verilog -sv src/stream_bank.v src/stream_reader.v src/stream_writer.v src/temporal_memory.v build/rows/row_*.v $dir/rows.sv
    $params
    hierarchy -check -top $top
    synth -flatten -noabc
    dfflibmap -liberty $LIBERTY
    abc -liberty $LIBERTY
    clean
    check -assert
    stat -liberty $LIBERTY
  " >"$log" 2>&1
  echo "$spec $(grep 'Chip area' "$log" | tail -1)"
done
