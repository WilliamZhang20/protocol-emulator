#!/bin/bash
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --job-name=synth3x6-crc11
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11_synth-%j.log
set -euo pipefail
YOSYS=/home/wzhang20/Documents/protocol-emulator/.tools/oss-cad-suite/bin/yosys
OUT=/scratch/wzhang20/eda/candidate4_3x6_16active_crc11
"$YOSYS" -l "$OUT/synth_area.log" -s /scratch/wzhang20/eda/candidate4_3x6_16active_crc11_synth.ys
