# Isolated combinational and register paths, with ideal clock and no wires.
read_liberty $::env(LIBERTY)
read_verilog $::env(NETLIST)
link_design phase_pe
create_clock -name clk -period 20 [get_ports clk]
set_input_delay 0 -clock clk [get_ports {events* run param_we param_data* clear din sample tx_valid tx_data* rx_ready}]
set_output_delay 0 -clock clk [all_outputs]
set_load 0.01 [all_outputs]
set_case_analysis 0 [get_ports cfg_strobe]
set_case_analysis 1 [get_ports {rst_n cfg_rn}]
report_checks -path_delay max -digits 4
report_worst_slack -max -digits 4
