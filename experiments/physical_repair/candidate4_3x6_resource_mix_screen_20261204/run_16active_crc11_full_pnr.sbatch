#!/bin/bash
# Full physical run for the generic 16-active CRC11 candidate. Launch only
# after exact-source pin regression and geometry-search region preflight pass.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=mesh3x6-crc11-pnr
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_pnr/physical.log
set -euo pipefail
SOURCE=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11
DEST=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_pnr
P10=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
mkdir -p "$DEST"
if [ ! -f "$DEST/src/project.v" ] || [ ! -f "$DEST/src/config.json" ]; then
  cp -a "$SOURCE/." "$DEST/"
  rm -rf "$DEST/pincheck" "$DEST/synth_area.log" "$DEST/pin_sim_build" "$DEST/pin_results.xml"
fi
test -f "$DEST/src/project.v"
test -f "$DEST/src/config.json"
cp "$P10/src/config.json" "$DEST/src/config.json"
cp "$SOURCE/src/config.json" "$DEST/src/config_3x6_source.json"
cp "$P10/librelane_plugin_sram_pdn.py" "$DEST/librelane_plugin_sram_pdn.py"
cp /home/wzhang20/Documents/protocol-emulator/librelane_plugin_mesh_regions.py "$DEST/librelane_plugin_mesh_regions.py"
cp /home/wzhang20/Documents/protocol-emulator/odb_mesh_regions.py "$DEST/odb_mesh_regions.py"
cp "$P10/librelane_plugin_postant_fanout.py" "$DEST/librelane_plugin_postant_fanout.py"
python3 - "$DEST/src/config.json" "$DEST/src/config_3x6_source.json" <<'PY'
import json, sys
from pathlib import Path
run_path, source_path = map(Path, sys.argv[1:])
run = json.loads(run_path.read_text())
source = json.loads(source_path.read_text())
run['VERILOG_FILES'] = source['VERILOG_FILES']
run['ERROR_ON_PDN_VIOLATIONS'] = 1
run['RUN_MAGIC_DRC'] = 1
run['MAGIC_DRC_USE_GDS'] = 0
run['MESH_WORD_PORT_CELL'] = 11
run['MESH_ROWS'] = 3
run['MESH_COLS'] = 6
run['MESH_REGIONS'] = True
run['MESH_REGION_GEOMETRY_SEARCH'] = True
run['MESH_REGION_ROW_FLEX_GEOMETRY'] = True
run['MESH_REGIONS_GPL_ONLY'] = True
run_path.write_text(json.dumps(run, indent=2) + '\n')
PY
cd "$DEST"
unset VERILATOR_ROOT
sha256sum src/config.json src/project.v src/mesh_soc.v src/mesh.v \
  src/config_3x6_source.json librelane_plugin_mesh_regions.py \
  librelane_plugin_sram_pdn.py librelane_plugin_postant_fanout.py
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag resource16_crc11_pnr4 --overwrite src/config.json
