#!/bin/bash
# Current worktree's 3x5 generic resource map: exact-source region-capacity screen.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=mesh3x5-current-region
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3/slurm.log
set -euo pipefail
ROOT=/home/wzhang20/Documents/protocol-emulator
BASE=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
DEST=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
P10=$BASE
mkdir -p "$DEST"
if [ ! -f "$DEST/src/project.v" ]; then cp -a "$BASE/." "$DEST/"; fi
cp -a "$ROOT/src/." "$DEST/src/"
cp "$BASE/src/config.json" "$DEST/src/config_p10.json"
cp "$BASE/src/config.json" "$DEST/src/config.json"
cp "$BASE/librelane_plugin_sram_pdn.py" "$DEST/librelane_plugin_sram_pdn.py"
cp "$BASE/librelane_plugin_postant_fanout.py" "$DEST/librelane_plugin_postant_fanout.py"
cp "$ROOT/librelane_plugin_mesh_regions.py" "$DEST/librelane_plugin_mesh_regions.py"
cp "$ROOT/odb_mesh_regions.py" "$DEST/odb_mesh_regions.py"
cp "$ROOT/odb_restore_obstructions.py" "$DEST/odb_restore_obstructions.py"
python3 - "$DEST/src/config.json" <<'PY'
import json, sys
from pathlib import Path
run_path = Path(sys.argv[1])
run = json.loads(run_path.read_text())
run['MESH_ROWS'] = 3
run['MESH_COLS'] = 5
run['MESH_WORD_PORT_CELL'] = 6
run['MESH_REGIONS'] = True
run['MESH_REGIONS_GPL_ONLY'] = True
run['MESH_REGION_GEOMETRY_SEARCH'] = True
run['MESH_REGION_ROW_FLEX_GEOMETRY'] = True
run['MESH_FP_OBSTRUCTIONS'] = run.get('FP_OBSTRUCTIONS', [])
run['ERROR_ON_PDN_VIOLATIONS'] = 1
run['RUN_MAGIC_DRC'] = 1
run['MAGIC_DRC_USE_GDS'] = 0
run_path.write_text(json.dumps(run, indent=2) + '\n')
PY
cd "$DEST"
unset VERILATOR_ROOT
sha256sum src/config.json src/mesh.v src/mesh_soc.v \
  librelane_plugin_mesh_regions.py odb_mesh_regions.py odb_restore_obstructions.py
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag current3x5_rowflex_preflight \
  --overwrite src/config.json --to Project.MeshRegions
