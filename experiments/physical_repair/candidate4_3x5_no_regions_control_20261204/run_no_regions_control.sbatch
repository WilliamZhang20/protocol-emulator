#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=mesh3x5-noregions
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_no_regions_control_20261204/slurm.log
set -euo pipefail
BASE_RUN=/scratch/wzhang20/eda/p10_postant_fanout_repair_20261203
SOURCE_RUN=/scratch/wzhang20/eda/candidate4_3x5_current_preflight3
DEST_RUN=/scratch/wzhang20/eda/candidate4_3x5_no_regions_control_20261204
ROOT=/home/wzhang20/Documents/protocol-emulator
mkdir -p "$DEST_RUN"
if [ ! -f "$DEST_RUN/src/project.v" ]; then cp -a "$BASE_RUN/." "$DEST_RUN/"; fi
rsync -a --exclude='runs/' "$SOURCE_RUN/src/" "$DEST_RUN/src/"
cp "$SOURCE_RUN/src/config_full_pnr.json" "$DEST_RUN/src/config.json"
cp "$ROOT/librelane_plugin_mesh_regions.py" "$DEST_RUN/librelane_plugin_mesh_regions.py"
cp "$ROOT/odb_mesh_regions.py" "$DEST_RUN/odb_mesh_regions.py"
cp "$ROOT/odb_restore_obstructions.py" "$DEST_RUN/odb_restore_obstructions.py"
python3 - "$DEST_RUN/src/config.json" "$DEST_RUN/src/config_region_on_reference.json" <<'PY'
import hashlib
import json, sys
from pathlib import Path
p, reference = map(Path, sys.argv[1:])
expected_config = "95967dbce435708036f16e1bae23e1b06a1d89d640e5021e50db7d81a99851b7"
assert hashlib.sha256(p.read_bytes()).hexdigest() == expected_config
original = json.loads(p.read_text())
reference.write_text(json.dumps(original, indent=2) + "\n")
control = dict(original)
control["MESH_REGIONS"] = True
control["MESH_REGION_GUIDANCE"] = False
changed = [k for k in set(original) | set(control)
           if original.get(k, True if k == "MESH_REGION_GUIDANCE" else None) != control.get(k, None)]
assert changed == ["MESH_REGION_GUIDANCE"], changed
p.write_text(json.dumps(control, indent=2) + "\n")
Path(str(p).replace("config.json", "config_no_regions.json")).write_text(json.dumps(control, indent=2) + "\n")
manifest = {
    "control": "same 3x5 source and physical config as job 3016463; MESH_REGION_GUIDANCE false suppresses PE boxes while preserving obstruction lifecycle",
    "parent_run": "3016463",
    "run_tag": "current3x5_no_regions_control",
    "changed_config_keys": changed,
    "signoff_scope": "controlled PNR comparison only; inherits ERROR_ON_ILLEGAL_OVERLAPS=0 and is not zero-exception signoff",
}
Path("/scratch/wzhang20/eda/candidate4_3x5_no_regions_control_20261204/control_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
PY
python3 - "$DEST_RUN/src" <<'PY'
import hashlib, sys
from pathlib import Path
root = Path(sys.argv[1])
expected = {
    "mesh.v": "9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063",
    "mesh_soc.v": "ef469229d9a8111cbe22cadbeb1b2133d1c89fa30ebf7536755e26bff76e0b7f",
    "word_network.v": "2a203562a8289c34d7cbda55c813df738f494a85420ceadd5f00ffaec294f685",
    "tile_shifter.v": "66d023a9bca0e6e2a0137309e3f4ab4ef21c6d2f3022944fd94581c408a5a02e",
    "../librelane_plugin_mesh_regions.py": "36ace267fe90b9759c99f41bb3d88700c61e7bcdf156dfaa581c788cd13d086f",
    "../odb_mesh_regions.py": "4e4417d871ffbbd706d06b4da81571bdc922a8bd83603417c5a14bff2875ffe5",
    "../odb_restore_obstructions.py": "9d03f16bb3f75004dcdb541fe9f66dfa20478f028dafa2950c65345e624fde5e",
}
for name, digest in expected.items():
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
PY
cd "$DEST_RUN"
sha256sum src/config.json src/mesh.v src/mesh_soc.v src/word_network.v src/tile_shifter.v \
  librelane_plugin_mesh_regions.py odb_mesh_regions.py odb_restore_obstructions.py
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DEST_RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag current3x5_no_regions_control \
  --overwrite src/config.json
