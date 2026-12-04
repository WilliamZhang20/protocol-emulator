#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=mesh3x5-tie-local
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_sram_tie_locality_v5_20261204/slurm.log
set -euo pipefail
BASE_RUN=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
SOURCE_RUN=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
DEST_RUN=/scratch/wzhang20/eda/candidate4_3x5_sram_tie_locality_v5_20261204
ROOT=/home/wzhang20/Documents/protocol-emulator
EXP="$ROOT/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204"
mkdir -p "$DEST_RUN"
if [ ! -f "$DEST_RUN/src/project.v" ]; then cp -a "$BASE_RUN/." "$DEST_RUN/"; fi
rsync -a --exclude='runs/' "$SOURCE_RUN/src/" "$DEST_RUN/src/"
cp "$EXP/config_sram_tie_locality.json" "$DEST_RUN/src/config.json"
cp "$ROOT/librelane_plugin_mesh_regions.py" "$ROOT/librelane_plugin_sram_pdn.py" "$DEST_RUN/"
cp "$ROOT/odb_mesh_regions.py" "$ROOT/odb_restore_obstructions.py" "$ROOT/odb_sram_stripes.py" "$ROOT/odb_firm_placements.py" "$DEST_RUN/"
cd "$DEST_RUN"
sha256sum src/config.json src/mesh.v src/mesh_soc.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py librelane_plugin_sram_pdn.py \
  odb_mesh_regions.py odb_restore_obstructions.py odb_sram_stripes.py odb_firm_placements.py
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST_RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag current3x5_sram_tie_locality_v5 \
  --overwrite src/config.json
