#!/bin/bash
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --time=01:00:00
#SBATCH --job-name=p10-34-map
#SBATCH --output=/scratch/wzhang20/eda/p10_34_map_%j.log
set -euo pipefail

ROOT=/home/wzhang20/Documents/protocol-emulator
COMPILER=/home/wzhang20/Documents/protocol-emulator-compiler
OUT="$ROOT/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json"
export PYTHONPATH="$COMPILER/backend:$COMPILER/experiments/arch_study"
export P10_MAP_SCREEN_OUT="$OUT"

cd "$ROOT"
apptainer exec --cleanenv \
  --bind /home --bind /scratch \
  --env PYTHONPATH="$PYTHONPATH" \
  --env P10_MAP_SCREEN_OUT="$P10_MAP_SCREEN_OUT" \
  --env SPATIAL_FRONTEND=/scratch/wzhang20/eda/spatial-container \
  --env SPATIAL_CIRCT_LIB=/scratch/wzhang20/eda/locality_20261202/libspatial_frontend.so \
  --env LD_LIBRARY_PATH=/scratch/wzhang20/eda/compiler_runtime_libs:/scratch/wzhang20/eda/circt/firtool-1.164.0/lib \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  python3 "$ROOT/experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen.py"
