#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=4
#SBATCH --time=01:00:00
#SBATCH --job-name=c4-3x5-ovlp
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_blockage_20261204/actual_gds_overlap.log
set -euo pipefail

repo=/home/wzhang20/Documents/protocol-emulator
root=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_blockage_20261204
container_root=/home/runner/work/protocol-emulator/protocol-emulator
state="$root/src/runs/current3x5_bist_m3_blockage/83-misc-reportmanufacturability/state_out.json"
config="$root/src/config_actual_gds_overlap.json"

python3 - "$repo/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/config_bist_m3_blockage.json" "$state" "$config" <<'PY'
import hashlib, json, sys
from pathlib import Path

source, state_path, output = map(Path, sys.argv[1:])
root = Path('/scratch/wzhang20/eda/candidate4_3x5_bist_m3_blockage_20261204')
container_root = '/home/runner/work/protocol-emulator/protocol-emulator'
state = json.loads(state_path.read_text())
if not state.get('gds') or not state.get('def'):
    raise SystemExit('input state does not contain both GDS and DEF')
gds = Path(state['gds'].replace(container_root, str(root), 1))
if not gds.is_file():
    raise SystemExit(f'input GDS is missing: {gds}')
digest = hashlib.sha256(gds.read_bytes()).hexdigest()
expected = '95d3f43026f998138db99b4bff66f2926884349fee6e26f1f54441db5e94aae9'
if digest != expected:
    raise SystemExit(f'GDS hash mismatch: expected {expected}; got {digest}')
config = json.loads(source.read_text())
config['ERROR_ON_ILLEGAL_OVERLAPS'] = 1
config['RUN_MAGIC_DRC'] = 0
config['MAGIC_EXT_USE_GDS'] = 1
config['MAGIC_EXT_ABSTRACT_CELLS'] = ['^$']
output.write_text(json.dumps(config, indent=2) + '\n')
print(f'input_gds={gds}')
print(f'input_gds_sha256={digest}')
print(f'input_def={state["def"]}')
print('changed_keys=ERROR_ON_ILLEGAL_OVERLAPS,RUN_MAGIC_DRC,MAGIC_EXT_USE_GDS,MAGIC_EXT_ABSTRACT_CELLS')
PY

unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$root:$container_root" \
  --pwd "$container_root" \
  --env PYTHONPATH="$container_root" \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag candidate4_3x5_actual_gds_overlap \
  --from Magic.SpiceExtraction --to Checker.IllegalOverlap \
  --with-initial-state "$state" \
  src/config_actual_gds_overlap.json
