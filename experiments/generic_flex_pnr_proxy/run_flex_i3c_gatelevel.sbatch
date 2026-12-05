#!/bin/bash
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=flex-i3c-gl
#SBATCH --output=/scratch/wzhang20/eda/flex_i3c_gatelevel_20261205/slurm-%j.log
set -euo pipefail

SOURCE=/home/wzhang20/Documents/protocol-emulator-flex-physical
PNR=/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-gap022/src/runs/generic-flex-3x5-flex-gap022
IMAGES=/scratch/wzhang20/eda/flex_named_pin_20261204/named_images
RUN=/scratch/wzhang20/eda/flex_i3c_gatelevel_20261205/run
EDA=/home/wzhang20/Documents/protocol-emulator/.tools/oss-cad-suite/bin
PDK=/scratch/wzhang20/eda/pdk_overlay

mkdir -p "$RUN" "$RUN/gl-local"
rsync -a --exclude='.git/' --exclude='test/sim_build/' --exclude='test/results.xml' \
  --exclude='build/' --exclude='.tools/' --exclude='.venv/' "$SOURCE/" "$RUN/"
cp "$PNR/final/pnl/tt_um_protocol_emulator.pnl.v" \
  "$RUN/gl-local/gate_level_netlist.v"

sha256sum "$PNR/final/pnl/tt_um_protocol_emulator.pnl.v" \
  "$IMAGES/i3c_sdr_target.mesh_3x5_flex_pe3_sh4tc5_win.hex" \
  "$SOURCE/test/cocotb_tests/test_chip.py" > "$RUN/source.sha256"
git -C "$SOURCE" rev-parse HEAD >> "$RUN/source.sha256"

export PATH="$EDA:$PATH"
export COCOTB_CONFIG="$EDA/cocotb-config"
export CHIP_CONTRACT=mesh_3x5_flex_pe3_sh4tc5_win
export CHIP_COMPILED_DIR="$IMAGES"
export CHIP_PROGRAM=i3c_sdr_target
export GATES=yes

set +e
make -C "$RUN/test" GATES=yes SIM=icarus PDK_ROOT="$PDK" \
  PWD="$RUN/gl-local" SIM_BUILD="$RUN/gl-local/build" \
  COCOTB_CONFIG="$COCOTB_CONFIG" > "$RUN/gatelevel.log" 2>&1
status=$?
set -e
printf 'make_exit=%s\n' "$status" | tee -a "$RUN/source.sha256"
exit "$status"
