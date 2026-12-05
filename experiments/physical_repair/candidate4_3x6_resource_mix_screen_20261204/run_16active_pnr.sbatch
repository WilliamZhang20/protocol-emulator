#!/bin/bash
# Matched physical evaluation of the generic 16-active 3x6 resource map.
# Run only after the current P10 post-antenna/fanout repair completes.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=mesh3x6-16pnr
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_16active_pnr_retry1/physical.log
set -euo pipefail

SOURCE=/scratch/wzhang20/eda/candidate4_3x6_16active_none
DEST=/scratch/wzhang20/eda/candidate4_3x6_16active_pnr_retry1
P10=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
mkdir -p "$DEST"
if [ ! -f "$DEST/src/project.v" ] || [ ! -f "$DEST/src/config.json" ]; then
  cp -a "$SOURCE/." "$DEST/"
  rm -rf "$DEST/pincheck" "$DEST/synth_area.log"
fi
test -f "$DEST/src/project.v"
test -f "$DEST/src/config.json"

# Reuse the P10 repair flow and constraints while retaining this candidate's
# 3x6 RTL source list. Use the project-canonical Magic LEF/DEF SRAM integration check and KLayout GDS DRC;
# keep overlap findings report-only so timing/LVS artifacts are also produced.
cp "$P10/src/config.json" "$DEST/src/config.json"
cp "$SOURCE/src/config.json" "$DEST/src/config_3x6_source.json"
cp "$P10/librelane_plugin_sram_pdn.py" "$DEST/librelane_plugin_sram_pdn.py"
cp "$P10/librelane_plugin_mesh_regions.py" "$DEST/librelane_plugin_mesh_regions.py"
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
run_path.write_text(json.dumps(run, indent=2) + '\n')
PY

cd "$DEST"
unset VERILATOR_ROOT
sha256sum src/config.json src/project.v src/mesh_soc.v src/mesh.v \
  src/config_3x6_source.json src/mesh_3x6_interconnect.v \
  librelane_plugin_sram_pdn.py \
  librelane_plugin_mesh_regions.py librelane_plugin_postant_fanout.py
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag resource16_pnr --overwrite src/config.json
