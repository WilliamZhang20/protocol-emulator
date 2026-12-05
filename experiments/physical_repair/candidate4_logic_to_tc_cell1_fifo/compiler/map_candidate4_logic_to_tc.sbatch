#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=02:00:00
#SBATCH --job-name=c4-map-lg1tc
#SBATCH --output=/scratch/wzhang20/eda/candidate4_logic_to_tc_map.log
set -euo pipefail
export SPATIAL_FRONTEND=/home/wzhang20/Documents/protocol-emulator-compiler/target/debug/spatial
export SPATIAL_CIRCT_LIB=/scratch/wzhang20/eda/locality_20261202/libspatial_frontend.so
export PYTHONPATH=/home/wzhang20/Documents/protocol-emulator-compiler/backend:/home/wzhang20/Documents/protocol-emulator-compiler/experiments/arch_study
cd /home/wzhang20/Documents/protocol-emulator-compiler/experiments/arch_study
python3 map_candidate4_logic_to_tc.py
