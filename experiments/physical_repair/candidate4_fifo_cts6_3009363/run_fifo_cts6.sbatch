#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=8
#SBATCH --time=06:00:00
#SBATCH --job-name=c4-fifoc6
#SBATCH --output=/scratch/wzhang20/eda/candidate4_fifo_cts6/physical.log
set -o pipefail
cd /scratch/wzhang20/eda/candidate4_fifo_cts6
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind /scratch/wzhang20/eda/candidate4_fifo_cts6:/home/runner/work/protocol-emulator/protocol-emulator \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/home/runner/work/protocol-emulator/protocol-emulator \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  librelane --manual-pdk --pdk-root /home/runner/pdk --pdk ihp-sg13cmos5l \
  --scl sg13cmos5l_stdcell --run-tag fifo_cts6 --overwrite src/config.json
