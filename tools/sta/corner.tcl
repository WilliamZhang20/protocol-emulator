# Sign-off static timing of a finished GDS run, one corner per invocation,
# the same inputs CI's 59-openroad-stapostpnr reads: the final netlist, the
# OpenRCX parasitics, src/mesh_chip.sdc, and the PDK's libraries.
#   env: CORNER, LIBS (space-separated), NETLIST, SPEF, SDC, OUT,
#        EXTRA_TCL (optional: sourced after the SDC, e.g. per-program
#        set_case_analysis from tools/sta/config_case.py)
set_cmd_units -time ns -capacitance pF -current mA -voltage V -resistance kOhm -distance um
set sta_report_default_digits 4
foreach lib $::env(LIBS) { read_liberty $lib }
read_verilog $::env(NETLIST)
link_design tt_um_protocol_emulator
if { [file exists $::env(SPEF)] } { read_spef $::env(SPEF) } else { puts "corner.tcl: no parasitics ($::env(SPEF)): wire load free" }
read_sdc $::env(SDC)
if { [info exists ::env(EXTRA_TCL)] && $::env(EXTRA_TCL) ne "" } { source $::env(EXTRA_TCL) }

set out $::env(OUT)
file mkdir $out
sta::redirect_file_begin "$out/summary.txt"
puts "corner $::env(CORNER)"
puts "setup_ws [sta::format_time [sta::worst_slack_cmd max] 4]"
puts "hold_ws [sta::format_time [sta::worst_slack_cmd min] 4]"
puts "setup_tns [sta::format_time [sta::total_negative_slack_cmd max] 4]"
puts "hold_tns [sta::format_time [sta::total_negative_slack_cmd min] 4]"
sta::redirect_file_end
sta::redirect_file_begin "$out/max.rpt"
report_checks -path_delay max -group_path_count 20 -fields {slew cap fanout} -format full_clock_expanded
sta::redirect_file_end
sta::redirect_file_begin "$out/min.rpt"
report_checks -path_delay min -group_path_count 20 -fields {slew cap fanout} -format full_clock_expanded
sta::redirect_file_end
sta::redirect_file_begin "$out/checks.rpt"
report_check_types -max_slew -max_capacitance -violators
check_setup -verbose -unconstrained_endpoints -multiple_clock -no_clock -no_input_delay -loops -generated_clocks
sta::redirect_file_end
