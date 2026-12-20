set ::env(_TCL_ENV_IN) [lindex [glob src/runs/$::env(RUN_TAG)/*-openroad-stamidpnr-2/_env.tcl] 0]
source $::env(_TCL_ENV_IN)
set selected_db [lindex [glob src/runs/$::env(RUN_TAG)/$::env(STAGE)-*/*.odb] 0]
set ::env(_SDC_IN) $::env(PNR_SDC_FILE)
set i 0
foreach c $::env(STA_CORNERS) {
    set suffix [string range $c 4 end]
    if {$suffix eq "fast_1p32V_m40C"} {set suffix fast_1p32V_m55C}
    set lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist_${suffix}.lib
    set ::env(_LIB_CORNER_$i) [list $c {*}[dict get $::env(CELL_LIBS) $c] $lib]
    incr i
}
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
set ::env(CURRENT_ODB) $selected_db
set ::env(_PNR_EXCLUDED_CELLS) {}
read_current_odb
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
if {[grt::have_routes]} {
    puts "Estimating global route RC"
    estimate_parasitics -global_routing
} elseif {[string match "*-openroad-resizertimingpostcts" [file dirname $selected_db]]} {
    estimate_parasitics -placement
} else {error "No global routes"}
foreach c $::env(STA_CORNERS) {
    foreach type {max min} {
        puts "Timing $c $type"
        report_checks -path_delay $type -corner $c -group_path_count 1 -digits 4
    }
}
set endpoints [get_pins -hierarchical *ram.pin.in*.ff.sram_pin_cell/D]
set outputs [get_pins -hierarchical *ram.pin.out*.buf_.sram_pin_cell/X]
puts "Port groups [llength $endpoints] [llength $outputs]"
if {[llength $endpoints] != 42 || [llength $outputs] != 16} {error "Unexpected SRAM port count"}
foreach c $::env(STA_CORNERS) {
  if {![string match *slow* $c]} {continue}
  puts "Input timing $c"
  report_checks -to $endpoints -path_delay max -corner $c -group_path_count 1 -digits 4
  puts "Output timing $c"
  report_checks -through $outputs -path_delay max -corner $c -group_path_count 1 -digits 4
  puts "Register to SRAM input timing $c"
  report_checks -from [all_registers -clock_pins] -to $endpoints -path_delay max -corner $c -group_path_count 1 -digits 4
}
exit
