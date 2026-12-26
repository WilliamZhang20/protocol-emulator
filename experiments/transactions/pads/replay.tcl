# Set RSZ_ENV to the resizer environment and CHECK_ODB to the routed database.
set ::env(_TCL_ENV_IN) /dev/null
source $::env(RSZ_ENV)
set ::env(_SDC_IN) $::env(PNR_SDC_FILE)
set ::env(_PNR_EXCLUDED_CELLS) {}
set ::env(CURRENT_ODB) $::env(CHECK_ODB)
set i 0
foreach corner $::env(STA_CORNERS) {
  set libs [dict get $::env(CELL_LIBS) $corner]
  set suffix [string map {nom_ {} m40C m55C} $corner]
  foreach lef $::env(MACRO_LEFS) {
    set lib [file dirname [file dirname $lef]]/lib/[file rootname [file tail $lef]]_$suffix.lib
    lappend libs $lib
  }
  set ::env(_LIB_CORNER_$i) [linsert $libs 0 $corner]
  incr i
}
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
set_propagated_clock [all_clocks]
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
estimate_parasitics -global_routing
foreach image [lsort [glob cases/*.tcl]] {
  puts "IMAGE $image"
  source $image
  foreach corner $::env(STA_CORNERS) {
    foreach delay {min max} {
      puts "CHECK $corner $delay"
      report_checks -corner $corner -path_group clk -path_delay $delay -digits 4
    }
  }
  foreach p {uio_out* uio_oe* uo_out*} {
    puts "PAD $p"
    report_checks -corner nom_slow_1p08V_125C -to [get_ports $p] -path_delay max -digits 4
  }
}
