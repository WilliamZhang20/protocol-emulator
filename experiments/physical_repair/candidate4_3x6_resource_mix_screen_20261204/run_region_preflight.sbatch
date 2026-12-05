#!/bin/bash
# Area-aware capacity-screen 3x6 inclusive placement regions against both matched PNR ODBs.
# This writes derived ODBs in a separate scratch directory and does not alter
# either active physical run.
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --job-name=mesh3x6-regions
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_region_preflight-%j.log
set -euo pipefail

python3 - <<'PY'
import json
import os
import subprocess
from pathlib import Path

repo = Path('/home/wzhang20/Documents/protocol-emulator')
script = '/project/odb_mesh_regions.py'
image = '/scratch/wzhang20/eda/librelane-3.1.0.dev3'
pdk = '/home/runner/pdk/ihp-sg13cmos5l'
variants = {
    '16active': ('candidate4_3x6_16active_pnr_retry1', 'resource16_pnr'),
    '17active': ('candidate4_3x6_17active_pnr_retry1', 'resource17_pnr'),
}
job_id = os.environ.get('SLURM_JOB_ID', 'local')
failed = False
for name, (tree, run) in variants.items():
    root = Path('/scratch/wzhang20/eda') / tree
    config = json.loads((root / 'src/config.json').read_text())
    odb = root / 'src/runs' / run / '24-odb-addroutingobstructions/tt_um_protocol_emulator.odb'
    out = Path('/scratch/wzhang20/eda') / f'candidate4_3x6_region_preflight_{job_id}' / name
    out.mkdir(parents=True, exist_ok=True)
    cmd = [
        'apptainer', 'exec', '--cleanenv', '--bind', '/scratch',
        '--bind', '/scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk',
        '--bind', str(repo) + ':/project', '--pwd', '/project',
        '--env', 'PYTHONPATH=/nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts/odbpy',
        image,
        'openroad', '-exit', '-no_splash', '-metrics', str(out / 'metrics.json'),
        '-python', script,
        '--input-lef', f'{pdk}/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef',
        '--input-lef', f'{pdk}/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef',
        '--input-lef', f'{pdk}/libs.ref/sg13cmos5l_io/lef/sg13cmos5l_io.lef',
        '--rows', '3', '--cols', '6', '--cell-bits', '512',
        '--word-port-cell', '7',
        '--geometry-search',
        '--margin', str(config.get('MESH_REGION_MARGIN', 4.0)),
        '--max-fanout', str(config.get('MESH_REGION_MAX_FANOUT', 24)),
        '--gpl-blockages', json.dumps(config.get('GPL_BLOCKAGES') or []),
        '--enabled', '1', '--output-def', str(out / 'regions.def'),
        '--output-odb', str(out / 'regions.odb'), str(odb),
    ]
    print('PREFLIGHT', name, 'ODB', odb, flush=True)
    completed = subprocess.run(cmd, check=False)
    print('PREFLIGHT_EXIT', name, completed.returncode, flush=True)
    failed |= completed.returncode != 0
if failed:
    raise SystemExit(1)
PY
