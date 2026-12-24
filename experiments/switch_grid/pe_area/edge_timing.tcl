# Ideal clock, no parasitics. Compare register paths before physical design.
read_liberty $::env(SLOW_CELLS)
read_liberty $::env(SLOW_SRAM)
read_verilog $::env(CHIP_NETLIST)
link_design tt_um_protocol_emulator
create_clock -period 20 [get_ports clk]
report_checks -from [all_registers -clock clk] -to [all_registers -clock clk] -path_delay max -digits 3
# Recover register groups from Q nets because synthesis renumbers instances.
set fp [open $::env(CHIP_NETLIST) r]
set crc {}
set shifters {}
set cell ""
while {[gets $fp line] >= 0} {
  if {[regexp {^  [^ ]+ (_[0-9]+_) \(} $line -> inst]} {set cell $inst}
  if {[regexp {^    \.Q\(.*(\.crc\.tile\.core\.|\.shared_crc\.)} $line]} {lappend crc $cell}
  if {[regexp {^    \.Q\(.*\.shifter\.tile\.core\.} $line]} {lappend shifters $cell}
}
close $fp
if {![llength $crc] || ![llength $shifters]} {error "Missing register group"}
puts "Shifter to CRC"
report_checks -from [get_cells $shifters] -to [get_cells $crc] -path_delay max -digits 3
puts "CRC to shifter"
report_checks -from [get_cells $crc] -to [get_cells $shifters] -path_delay max -digits 3
exit
