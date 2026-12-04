#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=p10-fanout4
#SBATCH --output=/scratch/wzhang20/eda/p10_fanout4_20261204/slurm-%j.log
set -euo pipefail
SOURCE=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204
RUN=/scratch/wzhang20/eda/p10_fanout4_20261204
mkdir -p "$RUN"
rsync -a --exclude='src/runs/' "$SOURCE/" "$RUN/"
python3 - "$RUN/src/mesh_chip_pnr.sdc" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
s = p.read_text()
old = 'set_max_fanout 10.0000 [current_design]'
new = 'set_max_fanout 4.0000 [current_design]'
if s.count(old) != 1:
    raise SystemExit(f'expected exactly one {old!r} in {p}')
p.write_text(s.replace(old, new))
PY
cd "$RUN"
sha256sum src/config.json src/mesh_chip_pnr.sdc src/mesh.v src/mesh_soc.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py librelane_plugin_sram_pdn.py \
  librelane_plugin_postant_fanout.py odb_mesh_regions.py odb_restore_obstructions.py \
  odb_firm_placements.py odb_sram_stripes.py odb_gpl_blockages.py | tee "$RUN/source.sha256"
cat > "$RUN/experiment.json" <<'JSON'
{
  "purpose": "Test whether a stricter pre-antenna max-fanout target makes buffer-tree headroom for DRT antenna diodes, resolving the observed 13-load net without weakening the library fanout limit.",
  "baseline_job": 3021146,
  "change": "SDC set_max_fanout 10 to 4; RTL, physical config, resource map, PDN stripe splitting, antenna iterations, overlap checks, PDK, and floorplan copied unchanged.",
  "signoff_status": "not evaluated until this run and all reports complete"
}
JSON
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag p10_obssplit_fanout4 --overwrite src/config.json
