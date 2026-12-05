#!/bin/bash
# Supplemental full-streamout Magic DRC for job 3022764.
# The Liberty/DEF Magic gate in that job uses MAGIC_DRC_USE_GDS=0; this
# independent run checks the exact KLayout-streamout GDS instead.
#SBATCH --partition=compute
#SBATCH --cpus-per-task=1
#SBATCH --time=02:00:00
#SBATCH --job-name=p10-fanout4-gds-drc
#SBATCH --output=/scratch/wzhang20/eda/p10_fanout4_20261204/magic-gds-drc-%j.log
set -euo pipefail

RUN=/scratch/wzhang20/eda/p10_fanout4_20261204
STEP=$RUN/src/runs/p10_obssplit_fanout4/71-magic-drc
OUT=$RUN/magic_gds_drc_supplemental
CONTAINER_RUN=/home/runner/work/protocol-emulator/protocol-emulator
CONTAINER_OUT=$CONTAINER_RUN/magic_gds_drc_supplemental
MAGIC_ENV=$OUT/_env_full_gds.tcl
MAGIC_SCRIPT=/nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts/magic/drc.tcl

mkdir -p "$OUT/reports" "$OUT/views"
test -s "$RUN/src/runs/p10_obssplit_fanout4/67-klayout-streamout/tt_um_protocol_emulator.gds"
test "$(grep -c '^set ::env(MAGIC_DRC_USE_GDS) 0$' "$STEP/_env.tcl")" -eq 1
sed 's/^set ::env(MAGIC_DRC_USE_GDS) 0$/set ::env(MAGIC_DRC_USE_GDS) 1/' \
  "$STEP/_env.tcl" > "$MAGIC_ENV"
printf 'set ::env(STEP_DIR) %s\n' "$CONTAINER_OUT" >> "$MAGIC_ENV"
sha256sum "$RUN/src/runs/p10_obssplit_fanout4/67-klayout-streamout/tt_um_protocol_emulator.gds" \
  | tee "$OUT/gds.sha256"

apptainer exec --cleanenv \
  --bind /scratch \
  --bind /scratch/wzhang20/eda/pdk_overlay:/home/runner/pdk \
  --bind "$RUN:$CONTAINER_RUN" \
  --pwd "$CONTAINER_RUN" \
  --env _TCL_ENV_IN="$CONTAINER_OUT/_env_full_gds.tcl" \
  --env _MAGIC_SCRIPT="$MAGIC_SCRIPT" \
  /scratch/wzhang20/eda/librelane-3.1.0.dev3 \
  magic -dnull -noconsole \
  -rcfile /home/runner/pdk/ihp-sg13cmos5l/libs.tech/magic/ihp-sg13cmos5l.magicrc \
  /nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts/magic/wrapper.tcl

cat "$OUT/reports/drc.magic.rpt"
