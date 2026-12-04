#!/bin/bash
#SBATCH --partition=compute
#SBATCH --nodes=1
#SBATCH --cpus-per-task=1
#SBATCH --time=02:00:00
#SBATCH --job-name=3x5-jigsaw-search
#SBATCH --output=/scratch/wzhang20/eda/jigsaw_shape_search_20261204/slurm-%j.log
set -euo pipefail
SOURCE=/home/wzhang20/Documents/protocol-emulator
RUN=/scratch/wzhang20/eda/jigsaw_shape_search_20261204
mkdir -p "$RUN/jigsaw_shape" "$RUN/capacity_3016455"
cp "$SOURCE/experiments/physical_repair/candidate4_3x5_current_preflight_20261204/jigsaw_shape/jigsaw_shape_screen.py" "$RUN/jigsaw_shape/"
cp "$SOURCE/experiments/physical_repair/candidate4_3x5_current_preflight_20261204/jigsaw_shape/jigsaw_shape_screen.json" "$RUN/jigsaw_shape/"
cp "$SOURCE/experiments/physical_repair/candidate4_3x5_current_preflight_20261204/capacity_3016455/project-meshregions.log" "$RUN/capacity_3016455/"
cp "$SOURCE/experiments/physical_repair/candidate4_3x5_current_preflight_20261204/capacity_3016455/config.json" "$RUN/capacity_3016455/"
sed -i 's/BACKTRACK_NODE_LIMIT = 50000/BACKTRACK_NODE_LIMIT = 1000000/' "$RUN/jigsaw_shape/jigsaw_shape_screen.py"
cd "$RUN/jigsaw_shape"
python3 jigsaw_shape_screen.py --backtracking-only
