#!/bin/bash
# Independently verify saved post-stripe-extension ODBs from runs whose
# runners did not execute the integrated post-extension PDN gate.
# This audit does not rewrite the original flow metrics or qualify IR/EM.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=1
#SBATCH --time=00:30:00
#SBATCH --job-name=pdn-odb-audit
#SBATCH --output=/scratch/wzhang20/eda/posthoc_pdn_audit_20261204/slurm-%j.log
set -euo pipefail

ROOT=/home/wzhang20/Documents/protocol-emulator-flex-physical
AUDIT=/scratch/wzhang20/eda/posthoc_pdn_audit_20261204
mkdir -p "$AUDIT"

unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$ROOT:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  python3 - "$AUDIT" <<'PY'
import sys
from pathlib import Path

from librelane_plugin_sram_pdn import verify_power_grid

audit = Path(sys.argv[1])
runs = {
    "3022853_p10_gap022_no_regions": Path(
        "/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_gap022_20261204/src/runs/"
        "current3x5_bist_m3_ant3_gap022/22-project-extendpowerstripes/tt_um_protocol_emulator.odb"
    ),
    "3022889_p10_gap022_regions": Path(
        "/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_gap022_regions_20261204/src/runs/"
        "current3x5_bist_m3_ant3_gap022_regions/22-project-extendpowerstripes/tt_um_protocol_emulator.odb"
    ),
    "3023168_flex_regions": Path(
        "/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-regions/src/runs/"
        "generic-flex-3x5-flex-regions/22-project-extendpowerstripes/tt_um_protocol_emulator.odb"
    ),
    "3023242_flex_gap022": Path(
        "/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-gap022/src/runs/"
        "generic-flex-3x5-flex-gap022/22-project-extendpowerstripes/tt_um_protocol_emulator.odb"
    ),
    "3023831_p10_gap022_cts4": Path(
        "/scratch/wzhang20/eda/p10_gap022_cts4_resizer_full_20261204/src/runs/"
        "p10_gap022_cts4_resizer_full_drc/22-project-extendpowerstripes/tt_um_protocol_emulator.odb"
    ),
}
failed = []
for name, odb in runs.items():
    if not odb.is_file():
        print(f"FAIL {name}: missing ODB {odb}", flush=True)
        failed.append(name)
        continue
    out = audit / name
    out.mkdir(parents=True, exist_ok=True)
    try:
        log = verify_power_grid(odb, ["VPWR", "VGND"], out)
    except Exception as exc:
        print(f"FAIL {name}: {exc}", flush=True)
        failed.append(name)
    else:
        print(f"PASS {name}: {log}", flush=True)
if failed:
    raise SystemExit(f"PDN connectivity audit failed for: {', '.join(failed)}")
PY
