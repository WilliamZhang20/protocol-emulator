#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=p10-gds-ext
#SBATCH --output=/scratch/wzhang20/eda/p10_actual_gds_extract_20261203/run.log
set -euo pipefail
cd /scratch/wzhang20/eda/p10_final_odb_replay_20261203
state=$(find src/runs/p10_final_odb -mindepth 2 -maxdepth 2 -name state_out.json -type f | sort -V | tail -n 1)
if [ -z "$state" ] || [ ! -s "$state" ]; then
  echo "P10 completed without a numbered step state_out.json; cannot run exact-GDS extraction diagnostic." >&2
  exit 2
fi
python3 - "$state" <<'PY_VALIDATE'
import json, sys
from pathlib import Path
state_path = Path(sys.argv[1])
state = json.loads(state_path.read_text())
root = Path('/scratch/wzhang20/eda/p10_final_odb_replay_20261203')
container_root = '/home/runner/work/protocol-emulator/protocol-emulator'
for key in ('gds', 'def'):
    value = state.get(key)
    if not value:
        raise SystemExit(f"terminal state lacks {key}; cannot run final-GDS extraction")
    path = Path(value)
    host_path = Path(str(path).replace(container_root, str(root), 1))
    if not host_path.is_file():
        raise SystemExit(f"state {key} input is missing: {host_path}")
print(f"Using {state_path} with GDS={state['gds']} and DEF={state['def']}")
PY_VALIDATE
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind /scratch/wzhang20/eda/p10_final_odb_replay_20261203:/home/runner/work/protocol-emulator/protocol-emulator \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag p10_actual_gds_extract \
  --from Magic.SpiceExtraction --to Checker.IllegalOverlap \
  --with-initial-state "$state" \
  --override-config MAGIC_EXT_USE_GDS=true \
  --override-config MAGIC_EXT_ABSTRACT_CELLS=[] \
  --override-config ERROR_ON_ILLEGAL_OVERLAPS=true \
  src/config.json
