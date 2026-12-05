#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=flex3x5-matched
#SBATCH --output=/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/slurm-%j.log
set -euo pipefail
ROLE=${1:?use flex, control, flex-gap022, flex-gap050, flex-regions, or flex-regions-fenced}
case "$ROLE" in
  flex|control|flex-gap022|flex-gap050|flex-regions|flex-regions-fenced) ;;
  *) echo "invalid role: $ROLE (use flex, control, flex-gap022, flex-gap050, flex-regions, or flex-regions-fenced)" >&2; exit 2 ;;
esac
BASE_RUN=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
SOURCE_RUN=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
CONTROL_RUN=/scratch/wzhang20/eda/candidate4_3x5_no_regions_control_20261204
DEST_RUN=/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/$ROLE
ROOT=/home/wzhang20/Documents/protocol-emulator-flex-physical
EXP="$ROOT/experiments/generic_flex_pnr_proxy"
mkdir -p "$DEST_RUN"
if [ ! -f "$DEST_RUN/src/project.v" ]; then cp -a "$BASE_RUN/." "$DEST_RUN/"; fi
rsync -a --exclude='runs/' "$SOURCE_RUN/src/" "$DEST_RUN/src/"
rsync -a --exclude='config.json' "$ROOT/src/" "$DEST_RUN/src/"
if [ "$ROLE" = control ]; then cp "$EXP/mesh_p10_control.v" "$DEST_RUN/src/mesh.v"; fi
cp "$EXP/config_matched_bist_m3_ant3_overlapcheck.json" "$DEST_RUN/src/config.json"
if [ "$ROLE" = flex-gap022 ] || [ "$ROLE" = flex-gap050 ] || [ "$ROLE" = flex-regions ] || [ "$ROLE" = flex-regions-fenced ]; then
  python3 - "$DEST_RUN/src/config.json" "$ROLE" <<'PY'
import json
import sys

path, role = sys.argv[1:3]
with open(path, encoding="utf-8") as stream:
    config = json.load(stream)
config["SRAM_PDN_OBS_CLEARANCE_UM"] = 0.50 if role == "flex-gap050" else 0.22
if role in ("flex-regions", "flex-regions-fenced"):
    config["MESH_REGION_GUIDANCE"] = True
if role == "flex-regions-fenced":
    config["MESH_REGIONS_GPL_ONLY"] = False
with open(path, "w", encoding="utf-8") as stream:
    json.dump(config, stream, indent=2)
    stream.write("\n")
PY
fi
cp "$CONTROL_RUN"/librelane_plugin_*.py "$CONTROL_RUN"/odb_*.py "$DEST_RUN/"
if [ "$ROLE" = flex-gap022 ] || [ "$ROLE" = flex-gap050 ] || [ "$ROLE" = flex-regions ] || [ "$ROLE" = flex-regions-fenced ]; then
  cp "$ROOT/librelane_plugin_sram_pdn.py" "$DEST_RUN/"
fi
cp "$ROOT/odb_sram_stripes.py" "$DEST_RUN/odb_sram_stripes.py"
cd "$DEST_RUN"
sha256sum src/config.json src/mesh.v src/tile_flex.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py librelane_plugin_sram_pdn.py \
  librelane_plugin_postant_fanout.py odb_mesh_regions.py odb_restore_obstructions.py \
  odb_firm_placements.py odb_sram_stripes.py | tee source.sha256
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST_RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag generic-flex-3x5-${ROLE} \
  --overwrite src/config.json
