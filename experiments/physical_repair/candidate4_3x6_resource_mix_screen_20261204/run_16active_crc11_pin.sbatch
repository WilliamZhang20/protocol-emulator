#!/bin/bash
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --job-name=pin3x6-crc11
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_pin-%j.log
set -euo pipefail
unset VERILATOR_ROOT
export CHIP_CONTRACT=mesh_3x6_sh3tc7_io2_logic3_crc11_T2
export PATH=/home/wzhang20/Documents/protocol-emulator/.tools/oss-cad-suite/bin:/home/wzhang20/Documents/protocol-emulator/.venv/bin:$PATH
cd /home/wzhang20/Documents/protocol-emulator
make -C test SIM=verilator PYTHON_BIN=/home/wzhang20/Documents/protocol-emulator/.venv/bin/python \
  SRC_DIR=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11/src \
  CHIP_RTL_ROOT=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11 \
  CHIP_COMPILED_DIR=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11/pincheck/compiled_crc11 \
  CHIP_CONTRACT=mesh_3x6_sh3tc7_io2_logic3_crc11_T2 \
  SIM_BUILD=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11/pin_sim_build \
  COCOTB_RESULTS_FILE=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11/pin_results.xml \
  COCOTB_TESTCASE=chip_compiled_programs
