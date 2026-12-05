# IR drop of a finished GDS run with the tile's real feed points (see
# ir_sources.py): PSM's own default (sources over the whole top layer, what
# CI's IRDropReport uses without VSRC_LOC_FILES), sources at both ends of
# each power stripe, and at the bottom end only. Typical corner, default
# switching activity. env: ODB, LIBS, SDC, SPEF, VSRC_DIR, VDD
read_db $::env(ODB)
foreach lib $::env(LIBS) { read_liberty $lib }
read_sdc $::env(SDC)
read_spef $::env(SPEF)
report_power
foreach mode {default ends bottom} {
  foreach {net v} [list VPWR $::env(VDD) VGND 0.0] {
    puts "=== sources $mode, net $net"
    if {$mode eq "default"} {
      set_pdnsim_net_voltage -net $net -voltage $v
      analyze_power_grid -net $net
    } else {
      analyze_power_grid -net $net -vsrc $::env(VSRC_DIR)/vsrc_${mode}_$net.loc
    }
  }
}
