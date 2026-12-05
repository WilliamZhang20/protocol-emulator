#!/usr/bin/env bash
# IR drop of a CI GDS run fed only through the tile's power pins (ir.tcl,
# ir_sources.py). CI's IRDropReport has no VSRC_LOC_FILES, so PSM spreads
# sources over the whole grid and reports almost no drop.
#   tools/sta/ir.sh RUN_DIR OUT_DIR      (env as for run.sh)
# Prints, per source model, the worst drop of VPWR and VGND; their sum is the
# supply loss a cell sees. Drop scales linearly with current: the report's
# total power is the default-activity estimate.
set -euo pipefail
RUN=$(realpath "$1"); OUT=$(realpath -m "$2"); mkdir -p "$OUT"
SIF=${STA_SIF:?set STA_SIF to the librelane container image}
PDK=${PDK_ROOT:?set PDK_ROOT to the IHP-Open-PDK checkout}
HERE=$(cd "$(dirname "$0")" && pwd); REPO=$(cd "$HERE/../.." && pwd)
R=$PDK/ihp-sg13cmos5l/libs.ref
python3 "$HERE/ir_sources.py" "$RUN/final/def/tt_um_protocol_emulator.def" "$OUT" 1.2
export ODB="$RUN/final/odb/tt_um_protocol_emulator.odb" SDC="$REPO/src/mesh_chip.sdc" VDD=1.2 \
  SPEF="$RUN/final/spef/nom/tt_um_protocol_emulator.nom.spef" VSRC_DIR="$OUT" \
  LIBS="$R/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib $R/sg13cmos5l_io/lib/sg13cmos5l_io_typ_1p2V_3p3V_25C.lib $R/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist_typ_1p20V_25C.lib"
apptainer exec --bind /scratch,/home,/tmp "$SIF" openroad -no_splash -exit "$HERE/ir.tcl" > "$OUT/ir.log" 2>&1
awk '/^Total  /{print "total power (W, default activity):", $5} /^=== /{m=$3; n=$5} /Worstcase IR drop/{print m, n, "worst drop", $(NF-1), "V"}' "$OUT/ir.log"
