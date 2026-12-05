#!/bin/bash
# Full matched physical run for the current 3x5 generic resource-map source.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=mesh3x5-current-pnr
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3/pnr.log
set -euo pipefail
ROOT=/home/wzhang20/Documents/protocol-emulator
DEST=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
cd "$DEST"
cp "$ROOT/librelane_plugin_mesh_regions.py" "$DEST/librelane_plugin_mesh_regions.py"
cp "$ROOT/odb_mesh_regions.py" "$DEST/odb_mesh_regions.py"
cp "$ROOT/odb_restore_obstructions.py" "$DEST/odb_restore_obstructions.py"
cp src/config.json src/config_capacity.json
python3 - src/config.json <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
d = json.loads(p.read_text())
d['MESH_REGIONS'] = True
d['MESH_REGIONS_GPL_ONLY'] = True
d['MESH_REGION_GEOMETRY_SEARCH'] = True
d['MESH_REGION_ROW_FLEX_GEOMETRY'] = True
d['MESH_FP_OBSTRUCTIONS'] = d.get('FP_OBSTRUCTIONS', d.get('MESH_FP_OBSTRUCTIONS', []))
d['MESH_ROWS'] = 3
d['MESH_COLS'] = 5
d['MESH_WORD_PORT_CELL'] = 6
d['ERROR_ON_PDN_VIOLATIONS'] = 1
d['RUN_MAGIC_DRC'] = 1
d['MAGIC_DRC_USE_GDS'] = 0
p.write_text(json.dumps(d, indent=2) + '\n')
PY
cp src/config.json src/config_full_pnr.json
unset VERILATOR_ROOT
sha256sum src/config.json src/mesh.v src/mesh_soc.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py odb_mesh_regions.py odb_restore_obstructions.py
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag current3x5_generic_region_pnr \
  --overwrite src/config.json
