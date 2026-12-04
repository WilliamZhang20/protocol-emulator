#!/bin/bash
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=flex-compile-34
#SBATCH --output=/scratch/wzhang20/eda/flex_workload_build_20261204/slurm-%j.log
set -euo pipefail
ROOT=/home/wzhang20/Documents/protocol-emulator-flex-physical
COMPILER=/home/wzhang20/Documents/protocol-emulator-compiler
OUT=/scratch/wzhang20/eda/flex_workload_build_20261204/images
mkdir -p "$OUT"
export PYTHONPATH="$COMPILER/backend:$COMPILER/experiments/arch_study"
cd "$ROOT"
apptainer exec --cleanenv \
  --bind /home --bind /scratch \
  --env PYTHONPATH="$PYTHONPATH" \
  --env COMPILER_ROOT="$COMPILER" \
  --env FLEX_BUILD_OUT="$OUT" \
  --env SPATIAL_FRONTEND=/scratch/wzhang20/eda/spatial-container \
  --env SPATIAL_CIRCT_LIB=/scratch/wzhang20/eda/locality_20261202/libspatial_frontend.so \
  --env LD_LIBRARY_PATH=/scratch/wzhang20/eda/compiler_runtime_libs:/scratch/wzhang20/eda/circt/firtool-1.164.0/lib \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  python3 "$ROOT/experiments/generic_flex_pnr_proxy/compile_flex_workloads.py"
