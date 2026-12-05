#!/bin/bash
# Gate-level top-pin regression on the exact generic CRC11 16-active 3x6
# source's mapped synthesis netlist. This is pre-placement GL evidence.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=1
#SBATCH --time=04:00:00
#SBATCH --job-name=gl3x6-crc11
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_gl-%j.log
set -euo pipefail

ROOT=/home/wzhang20/Documents/protocol-emulator
RTL=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11
PNR=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_pnr
NETLIST="$PNR/src/runs/resource16_crc11_pnr/06-yosys-synthesis/tt_um_protocol_emulator.nl.v"
GLDIR="$PNR/gl"
mkdir -p "$GLDIR"
test -s "$NETLIST"
cp "$NETLIST" "$GLDIR/gate_level_netlist.v"
# Run from the scratch build directory so Icarus/cocotb artifacts never land
# under the source tree. The shared testbench normally writes a waveform; use
# a GL-only copy without that dump block to keep this behavioral regression
# small and prevent simulator permissions from affecting the design result.
ln -sfn "$ROOT/test/models" "$GLDIR/models"
ln -sfn "$ROOT/test/cocotb_tests" "$GLDIR/cocotb_tests"
ln -sfn "$ROOT/test/peers" "$GLDIR/peers"
sed '9,15d' "$ROOT/test/tb.v" > "$GLDIR/tb.v"
unset VERILATOR_ROOT
export PATH="$ROOT/.tools/oss-cad-suite/bin:$PATH"
export CHIP_CONTRACT=mesh_3x6_sh3tc7_io2_logic3_crc11_T2
cd "$GLDIR"
make -f "$ROOT/test/Makefile" GATES=yes SIM=icarus FST= \
  COCOTB_CONFIG="$ROOT/.tools/oss-cad-suite/bin/cocotb-config" \
  PDK_ROOT=/scratch/wzhang20/eda/pdk_overlay \
  SRC_DIR="$RTL/src" \
  CHIP_RTL_ROOT="$RTL" \
  CHIP_COMPILED_DIR="$RTL/pincheck/compiled_crc11" \
  CHIP_CONTRACT=mesh_3x6_sh3tc7_io2_logic3_crc11_T2 \
  SIM_BUILD="$GLDIR/build" \
  COCOTB_RESULTS_FILE="$GLDIR/results.xml" \
  COCOTB_TESTCASE=chip_compiled_programs
