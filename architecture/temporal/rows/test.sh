#!/usr/bin/env bash
set -eu
dir=$(dirname "$0")
for dual in 0 1; do
  "${PYTHON:-python3}" -m architecture.temporal.rows.vectors "$dual" "$@" >build/rows/vectors
  verilator --binary --timing -j 4 --timescale 1ns/1ps -DFUNCTIONAL --top-module rows_tb -GDUAL=$dual \
    --Mdir build/rows/test$dual "$dir"/rows{,_tb}.sv build/rows/row_*.v \
    src/stream_bank.v src/sram_wrapper.v src/sram_pin_{dly,buf,ff}.v test/models/RM_IHPSG13_1P*.v
  build/rows/test$dual/Vrows_tb +vectors=build/rows/vectors
done
