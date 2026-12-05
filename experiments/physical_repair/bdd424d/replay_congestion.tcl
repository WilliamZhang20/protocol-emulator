source /home/runner/work/protocol-emulator/protocol-emulator/runs/wokwi/46-openroad-globalrouting/_env.tcl
set ::env(_PNR_EXCLUDED_CELLS) ""
set ::env(_TCL_ENV_IN) /home/runner/work/protocol-emulator/protocol-emulator/runs/wokwi/46-openroad-globalrouting/_env.tcl
set ::env(_LIB_CORNER_0) [list nom_typ_1p20V_25C /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib/sg13cmos5l_io_typ_1p2V_3p3V_25C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist_typ_1p20V_25C.lib]
set ::env(_LIB_CORNER_1) [list nom_fast_1p32V_m40C /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_fast_1p32V_m40C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib/sg13cmos5l_io_fast_1p32V_3p6V_m40C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist_fast_1p32V_m55C.lib]
set ::env(_LIB_CORNER_2) [list nom_slow_1p08V_125C /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/lib/sg13cmos5l_io_slow_1p08V_3p0V_125C.lib /home/runner/pdk/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_1024x8_c2_bm_bist_slow_1p08V_125C.lib]
set ::env(SCRIPTS_DIR) /nix/store/6a08ghhhzl5a07nr0ly762yh1ah6m5bj-python3-3.13.13-env/lib/python3.13/site-packages/librelane/scripts
set ::env(STEP_DIR) /home/runner/work/protocol-emulator/protocol-emulator/map_grt
set ::env(SAVE_ODB) /home/runner/work/protocol-emulator/protocol-emulator/map_grt/map.odb
set ::env(SAVE_DEF) /home/runner/work/protocol-emulator/protocol-emulator/map_grt/map.def
source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
read_current_odb
source $::env(SCRIPTS_DIR)/openroad/common/dpl_cell_pad.tcl
set_propagated_clock [all_clocks]
if { ![info exists ::grt_preamble] } {
    set ::grt_preamble 1
    source $::env(SCRIPTS_DIR)/openroad/common/set_routing_layers.tcl
    source $::env(SCRIPTS_DIR)/openroad/common/set_layer_adjustments.tcl
    set_macro_extension $::env(GRT_MACRO_EXTENSION)
}
set arg_list [list]
lappend arg_list -congestion_iterations $::env(GRT_OVERFLOW_ITERS)
lappend arg_list -verbose
lappend arg_list -congestion_report_file /home/runner/work/protocol-emulator/protocol-emulator/congestion_report.rpt
lappend arg_list -congestion_report_iter_step 1
append_if_flag arg_list GRT_ALLOW_CONGESTION -allow_congestion
log_cmd global_route {*}$arg_list
write_guide $::env(STEP_DIR)/after_grt.guide

source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
estimate_parasitics -global_routing
