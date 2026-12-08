#!/usr/bin/env bash
# Local sign-off STA of a CI GDS run, all three corners, in the same
# LibreLane container CI uses (OpenSTA from librelane 3.1.0.dev3).
#   tools/sta/run.sh RUN_DIR OUT_DIR [EXTRA_TCL]
# RUN_DIR: an unpacked GDS_logs artifact's runs/wokwi (gh run download -n GDS_logs).
# Setup (once): STA_SIF=<librelane .sif> and PDK_ROOT=<IHP-Open-PDK checkout at
# the revision tt-gds-action's install_sg13cmos5l.sh pins>.
# STA_SDC (optional): a constraint file in place of src/mesh_chip.sdc.
# STA_NETLIST (optional): another netlist (e.g. a synthesis check; no
# parasitics are read when RUN has none).
set -euo pipefail
RUN=$(realpath "$1"); OUT=$(realpath -m "$2"); EXTRA=${3:+$(realpath "$3")}
# STA_DOCKER (CI): a librelane docker image to run in instead of STA_SIF
# (apptainer), e.g. ghcr.io/librelane/librelane:3.1.0.dev3; every path must
# be under $HOME.
SIF=${STA_SIF:-}
[ -n "${STA_DOCKER:-}" ] || SIF=${STA_SIF:?set STA_SIF to the librelane container image (or STA_DOCKER)}
PDK=${PDK_ROOT:?set PDK_ROOT to the IHP-Open-PDK checkout}
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
SC=$PDK/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib
IO=$PDK/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib
SR=$PDK/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist
declare -A CORNER_LIBS=(
  [nom_typ_1p20V_25C]="$SC/sg13cmos5l_stdcell_typ_1p20V_25C.lib $IO/sg13cmos5l_io_typ_1p2V_3p3V_25C.lib ${SR}_typ_1p20V_25C.lib"
  [nom_fast_1p32V_m40C]="$SC/sg13cmos5l_stdcell_fast_1p32V_m40C.lib $IO/sg13cmos5l_io_fast_1p32V_3p6V_m40C.lib ${SR}_fast_1p32V_m55C.lib"
  [nom_slow_1p08V_125C]="$SC/sg13cmos5l_stdcell_slow_1p08V_125C.lib $IO/sg13cmos5l_io_slow_1p08V_3p0V_125C.lib ${SR}_slow_1p08V_125C.lib"
)
pids=()
for c in "${!CORNER_LIBS[@]}"; do
  mkdir -p "$OUT/$c"
  ( export CORNER=$c LIBS="${CORNER_LIBS[$c]}" NETLIST="${STA_NETLIST:-$RUN/final/nl/tt_um_protocol_emulator.nl.v}" \
      SPEF="$RUN/final/spef/nom/tt_um_protocol_emulator.nom.spef" SDC="${STA_SDC:-$REPO/src/mesh_chip.sdc}" \
      OUT="$OUT/$c" EXTRA_TCL="$EXTRA"
    log="$OUT/sta.log"
    for try in 1 2 3; do   # apptainer can fail to start when several start at once
      if [ -n "${STA_DOCKER:-}" ]; then
        docker run --rm --user "$(id -u):$(id -g)" -v "$HOME:$HOME" \
          -e CORNER -e LIBS -e NETLIST -e SPEF -e SDC -e OUT -e EXTRA_TCL -e STA_SWITCH_CHAINS \
          "$STA_DOCKER" sta -no_splash -exit "$HERE/corner.tcl" > "$log" 2>&1 && exit 0
      else
        apptainer exec --bind /scratch,/home,/tmp "$SIF" sta -no_splash -exit "$HERE/corner.tcl" > "$log" 2>&1 && exit 0
      fi
      grep -q "container creation failed" "$log" || exit 1
      sleep $((try * 3))
    done; exit 1 ) &
  pids+=($!)
done
st=0; for p in "${pids[@]}"; do wait "$p" || st=1; done
for c in nom_fast_1p32V_m40C nom_slow_1p08V_125C nom_typ_1p20V_25C; do
  tr '\n' ' ' < "$OUT/$c/summary.txt" 2>/dev/null || echo "$c: no summary (see $OUT/$c/sta.log)"; echo
done
exit $st
