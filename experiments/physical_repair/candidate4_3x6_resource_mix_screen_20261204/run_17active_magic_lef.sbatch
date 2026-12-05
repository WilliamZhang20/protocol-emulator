#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=4
#SBATCH --time=03:00:00
#SBATCH --job-name=mesh17-magic-lef
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_17active_magic_lef_check/slurm.log
set -euo pipefail
JOBDIR=/scratch/wzhang20/eda/candidate4_3x6_17active_magic_lef_check
DESIGN=/scratch/wzhang20/eda/candidate4_3x6_17active_pnr_retry1
mkdir -p "$JOBDIR/out"
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$DESIGN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  python3 -m librelane.steps run \
  --config "$JOBDIR/config.json" \
  --state-in "$JOBDIR/state_in.json" \
  --output "$JOBDIR/out" \
  --pdk-root /home/runner/pdk
