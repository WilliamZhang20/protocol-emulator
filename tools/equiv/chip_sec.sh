#!/bin/bash
# Sequential equivalence of the whole chip (tt_um_protocol_emulator) between
# a git revision and the working tree, at the chip's pins, from the all-zero
# state. Use it to prove a refactor changed no behaviour.
#
#   tools/equiv/chip_sec.sh [REV] [WORKDIR]      (REV default HEAD)
#
# Each side is read with its own source list (info.yaml); the IHP cells and
# the SRAM get the same behavioural models (models.v) on both sides. The
# miter is written as AIGER with every flop zero-initialised (otherwise
# write_aiger -zinit gives each flop a free initial value and the check is
# meaningless) and proved by ABC dprove (unbounded), with bmc3 as a quick
# counterexample search (time-limited). Prints EQUIVALENT or NOT EQUIVALENT.
#
# Before trusting a pass, check the tool bites: plant a change in a copy
# (e.g. a host register read) and expect NOT EQUIVALENT.
set -u
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
REV=${1:-HEAD}
W=${2:-$(mktemp -d)}
Y=$ROOT/.tools/oss-cad-suite/bin/yosys
mkdir -p $W/gold $W/out
git -C $ROOT archive $REV src | tar -x -C $W/gold --strip-components=1
list() { grep -oE '^\s+- "[A-Za-z0-9_]+\.v"' "$1" | grep -oE '[A-Za-z0-9_]+\.v'; }
git -C $ROOT show $REV:info.yaml > $W/gold.yaml
GF=$(for f in $(list $W/gold.yaml); do echo -n "$W/gold/$f "; done)
TF=$(for f in $(list $ROOT/info.yaml); do echo -n "$ROOT/src/$f "; done)
M=$ROOT/tools/equiv/models.v
$Y -q -l $W/out/yosys.log -p "
read_verilog -sv $M $GF; hierarchy -top tt_um_protocol_emulator; proc; flatten; memory; opt_clean; rename tt_um_protocol_emulator gold; design -stash g;
read_verilog -sv $M $TF; hierarchy -top tt_um_protocol_emulator; proc; flatten; memory; opt_clean; rename tt_um_protocol_emulator gate; design -stash t;
design -copy-from g -as gold gold; design -copy-from t -as gate gate;
miter -equiv -flatten gold gate miter; hierarchy -top miter;
memory_map; opt -fast; techmap; opt -fast; dffunmap; async2sync; setundef -zero -init; setundef -zero; aigmap; opt_clean;
write_aiger -zinit -map $W/out/miter.map $W/out/miter.aig" > /dev/null 2>&1 || { echo "yosys failed: $W/out/yosys.log"; exit 2; }
echo "miter: $(grep -c '^input' $W/out/miter.map) inputs, $(grep -c '^latch' $W/out/miter.map) latches"
R=$(${Y}-abc -c "read $W/out/miter.aig; dprove; read $W/out/miter.aig; bmc3 -F ${FRAMES:-30} -T ${BMC_T:-300}" 2>&1 | sed 's/\x1b\[[0-9;]*m//g')
echo "$R" | grep -E "asserted|No output|Networks are" | sed 's/^/  /'
if echo "$R" | grep -q "Networks are equivalent"; then echo EQUIVALENT; exit 0; fi
echo NOT EQUIVALENT; exit 1
