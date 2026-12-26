# Source after loading the repaired global route and estimating RC.
# Work on one failing image, then replay every case in a fresh process.
source $::env(SETUP_CASE)
global_route -start_incremental
repair_timing -setup -setup_margin 0.6 -max_buffer_percent 5
detailed_placement
global_route -end_incremental -allow_congestion
estimate_parasitics -global_routing
check_placement -verbose
foreach net {VPWR VGND} { check_power_grid -net $net }
write_db setup.odb
foreach corner $::env(STA_CORNERS) {
  foreach delay {min max} {
    report_checks -corner $corner -path_group clk -path_delay $delay -digits 4
  }
}
