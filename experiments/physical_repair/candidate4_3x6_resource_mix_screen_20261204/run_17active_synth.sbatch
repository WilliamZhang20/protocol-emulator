#!/bin/bash
#SBATCH --partition=debug
#SBATCH --cpus-per-task=1
#SBATCH --time=00:20:00
#SBATCH --job-name=synth3x6-17
#SBATCH --output=/scratch/wzhang20/eda/candidate4_3x6_17active_synth-%j.log
set -euo pipefail
YOSYS=/home/wzhang20/Documents/protocol-emulator/.tools/oss-cad-suite/bin/yosys
SCRIPT=/home/wzhang20/Documents/protocol-emulator/experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/synth_17active.ys
OUT=/scratch/wzhang20/eda/candidate4_3x6_17active_none
"$YOSYS" -l "$OUT/synth_area.log" -s "$SCRIPT"
