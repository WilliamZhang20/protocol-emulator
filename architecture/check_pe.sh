#!/usr/bin/env bash
# Compare the register wrappers and combinational PEak steps for every input.
set -eu
cd "$(dirname "$0")/.."
case "$1" in
    logic) modes=(-DLUT_CASCADE -DCOMPACT_LOGIC "") ;;
    io) modes=("") ;;
    *) exit 2 ;;
esac
top=$1_pe
for defines in "${modes[@]}"; do
"${YOSYS:-.tools/oss-cad-suite/bin/yosys}" -Q -p "
    read_verilog -sv -nosynthesis $defines formal/$top/original.v.ref
    prep -flatten -top $top; memory; opt; rename $top gold; design -stash g
    read_verilog -sv -nosynthesis $defines src/$top.v
    prep -flatten -top $top; memory; opt; rename $top gate; design -stash t
    design -copy-from g gold; design -copy-from t gate
    equiv_make gold gate equiv; hierarchy -top equiv; opt_clean
    equiv_simple -seq 1; equiv_induct -seq 2; equiv_status -assert
"
done
