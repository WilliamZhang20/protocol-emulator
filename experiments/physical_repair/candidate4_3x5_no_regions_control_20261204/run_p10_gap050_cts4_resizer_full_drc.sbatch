#!/bin/bash
# Matched P10 follow-up: increase SRAM M4 obstruction clearance past the
# observed M4.e 0.48 um spacing threshold; retain CTS4/resizer/full-GDS checks.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=p10-gap050-repair
#SBATCH --output=/scratch/wzhang20/eda/p10_gap050_cts4_resizer_pdngate_20261204/slurm-%j.log
set -euo pipefail

BASE_RUN=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
SOURCE_RUN=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
CONTROL_RUN=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204
DEST_RUN=/scratch/wzhang20/eda/p10_gap050_cts4_resizer_pdngate_20261204
ROOT=/home/wzhang20/Documents/protocol-emulator-flex-physical
EXP="$ROOT/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204"

mkdir -p "$DEST_RUN"
if [ ! -f "$DEST_RUN/src/project.v" ]; then
  cp -a "$BASE_RUN/." "$DEST_RUN/"
fi
rsync -a --exclude='runs/' "$SOURCE_RUN/src/" "$DEST_RUN/src/"
cp "$EXP/config_bist_m3_ant3_overlapcheck.json" "$DEST_RUN/src/config.json"
python3 - "$DEST_RUN/src/config.json" <<'PY'
import json, sys
p = sys.argv[1]
with open(p, encoding="utf-8") as f:
    config = json.load(f)
config.update({
    "SRAM_PDN_OBS_CLEARANCE_UM": 0.50,
    "CTS_SINK_CLUSTERING_SIZE": 4,
    "RUN_POST_GRT_RESIZER_TIMING": 1,
    "MAGIC_DRC_USE_GDS": 1,
    "RUN_KLAYOUT_XOR": 1,
})
with open(p, "w", encoding="utf-8") as f:
    json.dump(config, f, indent=2)
    f.write("\n")
PY
cp "$CONTROL_RUN"/librelane_plugin_*.py "$CONTROL_RUN"/odb_*.py "$DEST_RUN/"
cp "$ROOT/librelane_plugin_sram_pdn.py" "$ROOT/odb_sram_stripes.py" "$DEST_RUN/"
cd "$DEST_RUN"
cat > experiment.json <<'JSON'
{
  "name": "p10_gap050_cts4_resizer_pdngate_full_drc",
  "baseline_job": 3022853,
  "purpose": "Test whether 0.50 um SRAM M4 obstruction clearance removes the residual M4.e errors (rule threshold 0.48 um), while retaining the targeted CTS, timing repair, full-GDS Magic DRC, XOR, and integrated PDN checks.",
  "changes": {
    "SRAM_PDN_OBS_CLEARANCE_UM": 0.50,
    "CTS_SINK_CLUSTERING_SIZE": 4,
    "RUN_POST_GRT_RESIZER_TIMING": 1,
    "MAGIC_DRC_USE_GDS": 1,
    "RUN_KLAYOUT_XOR": 1
  },
  "rtl_changes": false,
  "resource_map_changes": false,
  "regions": false,
  "signoff_status": "pending"
}
JSON
sha256sum src/config.json src/mesh_chip_pnr.sdc src/mesh.v src/mesh_soc.v \
  src/word_network.v src/tile_shifter.v librelane_plugin_mesh_regions.py \
  librelane_plugin_sram_pdn.py librelane_plugin_postant_fanout.py \
  odb_mesh_regions.py odb_restore_obstructions.py odb_firm_placements.py \
  odb_sram_stripes.py odb_gpl_blockages.py | tee source.sha256

unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST_RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag p10_gap050_cts4_resizer_pdngate_full_drc \
  --overwrite src/config.json
