#!/bin/bash
#SBATCH --partition=compute
#SBATCH --cpus-per-task=4
#SBATCH --time=00:20:00
#SBATCH --job-name=p10-region-preflight
#SBATCH --output=/scratch/wzhang20/eda/p10_region_preflight_3021146_retry/slurm.log
set -euo pipefail
RUN=/scratch/wzhang20/eda/candidate4_3x5_bist_m3_ant3_obssplit_20261204
TAG=current3x5_bist_m3_ant3_obssplit
IN_ODB="$RUN/src/runs/$TAG/24-odb-addroutingobstructions/tt_um_protocol_emulator.odb"
OUT=/scratch/wzhang20/eda/p10_region_preflight_3021146_retry
mkdir -p "$OUT"
test -s "$IN_ODB"
cd "$RUN"
unset VERILATOR_ROOT
apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$RUN:/home/runner/work/protocol-emulator/protocol-emulator" \
  --pwd /home/runner/work/protocol-emulator/protocol-emulator \
  --env PYTHONPATH=/nix/store/qlrcl7hsjf68vyfakrm8qwn4w4n19jkx-python3.13-librelane-3.1.0.dev3/lib/python3.13/site-packages/librelane/scripts/odbpy \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  openroad -exit -no_splash -metrics "$OUT/metrics.json" \
  -python odb_mesh_regions.py \
  --input-lef /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_tech.lef \
  --input-lef /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef \
  --input-lef /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lef/sg13cmos5l_io.lef \
  --rows 3 --cols 5 --margin 4.0 --max-fanout 24 --word-port-cell 6 \
  --gpl-blockages '[[2.88,0.0,152.76,78.5],[1571.4,0.0,1721.28,78.5]]' \
  --enabled 1 --guidance 1 --row-flex 1 --geometry-search \
  --output-odb "$OUT/region_preflight.odb" \
  --output-def "$OUT/region_preflight.def" \
  "$IN_ODB" | tee "$OUT/region_preflight.log"
