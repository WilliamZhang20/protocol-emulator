# Sign-off audit, sourced after the SDC (tools/sta/run.sh RUN OUT tools/sta/audit.tcl):
# times what mesh_chip.sdc relaxes and reports every check type, so "clean"
# does not rest on the SDC's exceptions or OpenSTA defaults.
#  - preset/clear arcs on (async reset paths through flops and latches);
#  - the configuration write (clk -> cfg_strobe latches): mesh_chip.sdc drops
#    its hold check; tools/sta/audit.sh runs with an SDC that restores it
#    (see there).
#  - the latch-enable gates (strobe AND address decode, possibly through a
#    predecode) are gated-clock checks STA times at the same edge as the
#    strobe's fall. host_interface loads mem_addr only while not busy (staged,
#    strobe, settle), so the address changes two clocks after the strobe
#    falls at the earliest; the checks from fabric.cfg_addr are credited one
#    clock (hold multicycle 4 on a gating pin puts the strobe edge 20 ns
#    before the launch). Every other gating check keeps its default.
set sta_preset_clear_arcs_enabled 1
#  - functional mode: ena and rst_n high. Their fall clears the configuration
#    latches asynchronously (reset_n = rst_n && ena reaches latch_rn without
#    a register); a reset assertion is not a timed event, and its release
#    does not change a latch (recovery/removal are still checked from the
#    registered clear). The host's clear (store.clear_q) stays timed.
set addr_regs [get_cells -of_objects [get_pins -of_objects [get_nets {fabric.cfg_addr*}] -filter "direction == output"]]
# GRID15 drives fabric.cfg_addr with the shared memory payload register.
# The old config_store.addr_q copy can be optimized away.
if {[llength $addr_regs] != 11} { error "expected all 11 staged address registers" }
set gate_pins {}
foreach pe [find_timing_paths -path_delay min -path_group [list "gated clock"] -group_path_count 1000000 -endpoint_path_count 1 -unique_paths_to_endpoint] {
  lappend gate_pins [[$pe path] pin]
}
puts "audit: [llength $addr_regs] fabric.cfg_addr registers, [llength $gate_pins] gated-clock check pins"
if {![llength $gate_pins]} { error "missing gated-clock checks" }
# These are combinational enable inputs, not register endpoints.
set_multicycle_path -hold 4 -from $addr_regs -through $gate_pins
set_case_analysis 1 [get_ports {ena rst_n}]
#  - the host's clear (store.clear_q) empties the latches through their
#    clear arcs. host_interface applies it only in a write that leaves the
#    mesh held, as it applies configuration writes only while held, so what
#    the latches feed is quiescent either way: mesh_chip.sdc false-paths the
#    latches to clk for writes (from cfg_strobe), and this does the same for
#    the clear. clear_q's own checks (latch recovery/removal) stay timed.
set clear_reg [get_cells -of_objects [get_pins -of_objects [get_nets store.clear_q] -filter "direction == output"]]
set cfg_latch_q [get_pins -of_objects [get_cells *latch.u] -filter "direction == output"]
puts "audit: [llength $cfg_latch_q] configuration latch outputs"
set_false_path -from $clear_reg -through $cfg_latch_q

set out $::env(OUT)
file mkdir $out
sta::redirect_file_begin "$out/audit.rpt"
puts "== corner $::env(CORNER)"
puts "setup_ws [sta::format_time [sta::worst_slack_cmd max] 4] hold_ws [sta::format_time [sta::worst_slack_cmd min] 4]"
set n 0; set w 1e9
foreach pe [find_timing_paths -path_delay min -path_group [list "gated clock"] -group_path_count 1000000 -endpoint_path_count 1 -unique_paths_to_endpoint] {
  incr n; if {[$pe slack] < $w} { set w [$pe slack] }
}
puts "gated-clock hold: $n endpoints timed, worst [sta::format_time $w 4]"
puts "== violators, every check type"
report_check_types -max_delay -min_delay -recovery -removal -clock_gating_setup -clock_gating_hold \
  -max_slew -max_capacitance -max_fanout -min_pulse_width -min_period -max_skew -violators
puts "== worst config-write paths (clk -> cfg_strobe), setup and hold"
report_checks -from [get_clocks clk] -to [get_clocks cfg_strobe] -path_delay min_max -format end -group_path_count 5
report_checks -from [get_clocks clk] -to [get_clocks cfg_strobe] -path_delay min -fields {slew cap}
puts "== recovery/removal worst"
report_checks -path_delay min_max -format end -group_path_count 3 -to [all_registers -async_pins]
puts "== min pulse width worst"
report_pulse_width_checks
puts "== unconstrained endpoints"
check_setup -verbose -unconstrained_endpoints -multiple_clock -no_clock -no_input_delay -loops -generated_clocks
sta::redirect_file_end
sta::redirect_file_append_begin "$out/audit.rpt"
puts "== host clear (store.clear_q) through the latches' clear arcs, worst setup and hold"
report_checks -from [get_cells -of_objects [get_pins -of_objects [get_nets store.clear_q] -filter "direction == output"]] -path_delay min_max -format end -group_path_count 5
sta::redirect_file_end
