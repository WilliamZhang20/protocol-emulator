#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=p10-gap022-regions
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_gap022_regions_20261204/slurm.log
set -euo pipefail
BASE_RUN=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
SOURCE_RUN=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
CONTROL_RUN=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204
DEST_RUN=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_gap022_regions_20261204
ROOT=/home/wzhang20/Documents/protocol-emulator-flex-physical
EXP="$ROOT/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204"
mkdir -p "$DEST_RUN"
if [ ! -f "$DEST_RUN/src/project.v" ]; then cp -a "$BASE_RUN/." "$DEST_RUN/"; fi
rsync -a --exclude='runs/' "$SOURCE_RUN/src/" "$DEST_RUN/src/"
cp "$EXP/config_bist_m3_ant3_overlapcheck.json" "$DEST_RUN/src/config.json"
python3 - "$DEST_RUN/src/config.json" <<'PY'
import json, sys
p = sys.argv[1]
with open(p, encoding="utf-8") as f:
    config = json.load(f)
config.update({
    "MESH_REGION_GUIDANCE": True,
    "MESH_REGION_GEOMETRY_SEARCH": True,
    "MESH_REGION_ROW_FLEX_GEOMETRY": True,
    "MESH_REGIONS_GPL_ONLY": True,
    "SRAM_PDN_OBS_CLEARANCE_UM": 0.22,
})
with open(p, "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)
    f.write("\n")
PY
cp "$CONTROL_RUN"/librelane_plugin_*.py "$CONTROL_RUN"/odb_*.py "$DEST_RUN/"
cp "$ROOT/librelane_plugin_sram_pdn.py" "$ROOT/odb_sram_stripes.py" "$DEST_RUN/"
cd "$DEST_RUN"
sha256sum src/config.json src/mesh.v src/mesh_soc.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py librelane_plugin_sram_pdn.py \
  librelane_plugin_postant_fanout.py odb_mesh_regions.py odb_restore_obstructions.py \
  odb_firm_placements.py odb_sram_stripes.py odb_gpl_blockages.py | tee source.sha256
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST_RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag current3x5_bist_m3_ant3_gap022_regions \
  --overwrite src/config.json
