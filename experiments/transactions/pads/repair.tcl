# Diagnostic hold repair on the propagated-clock global route. Use the
# same SRAM corners as the image replay. No change to signoff margins.
global_route -start_incremental
repair_timing -hold -hold_margin 0.25 -max_buffer_percent 30
detailed_placement
global_route -end_incremental -allow_congestion
estimate_parasitics -global_routing
check_placement -verbose
write_db repaired.odb
foreach net {VPWR VGND} {
  check_power_grid -net $net
}
