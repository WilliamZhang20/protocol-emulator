#!/bin/bash
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --job-name=mesh3x6-loc
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_named_locality-%j.log
set -euo pipefail
cd /home/wzhang20/Documents/protocol-emulator-compiler
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /cvmfs/soft.computecanada.ca/gentoo/2023/x86-64-v3/usr/lib64:/cvmfs/soft.computecanada.ca/gentoo/2023/x86-64-v3/usr/lib64 \
  --bind /home/wzhang20/Documents/protocol-emulator-compiler:/workspace \
  --bind /home/wzhang20/Documents/protocol-emulator:/project \
  --pwd /workspace \
  --env LD_LIBRARY_PATH=/nix/store/57iz36553175g3178pvxjij8z5rcsd4n-glibc-2.42-61/lib:/nix/store/chqq8mpmpyfi9kgsngya71akv5xicn03-gcc-15.2.0-lib/lib:/scratch/wzhang20/eda/locality_20261202:/scratch/wzhang20/eda/circt/firtool-1.164.0/lib \
  --env SPATIAL_CIRCT_LIB=/scratch/wzhang20/eda/locality_20261202/libspatial_frontend.so \
  --env SPATIAL_FRONTEND=/scratch/wzhang20/eda/locality_20261202/spatial-wrapper \
  --env SPATIAL_STUDY_OUTPUT=/scratch/wzhang20/eda/locality_20261202/study_out \
  --env SPATIAL_COMBO_DIR=/scratch/wzhang20/eda/locality_20261202/study_out/combos3 \
  --env LOCALITY_VARIANT=${LOCALITY_VARIANT:-17active} \
  --env LOCALITY_OUTPUT=${LOCALITY_OUTPUT:-/scratch/wzhang20/eda/candidate4_3x6_named_locality.json} \
  --env PYTHONPATH=backend:experiments/arch_study \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  python3 /project/experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/measure_named_locality.py
