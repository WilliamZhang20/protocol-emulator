# Run the actual signoff selectors on flattened timer and serial cell names.
foreach cmd {get_ports get_clocks current_design create_clock create_generated_clock
             set_clock_transition set_clock_uncertainty set_driving_cell set_input_delay
             set_load set_max_fanout set_multicycle_path set_output_delay
             set_propagated_clock set_timing_derate} {
    proc $cmd args {}
}
proc get_cells args {
    if {[lindex $args end] eq "*strobe_ff"} {return {0 1 2 3 4 5 6}}
    return $::cells
}
proc get_full_name cell {return $cell}
proc get_pins args {return [lindex $args 1]}
proc set_false_path args {
    if {[lsearch -exact $args -hold] >= 0 && [lsearch -exact $args -through] >= 0} {
        lappend ::exceptions [lindex $args [expr {[lsearch -exact $args -through] + 1}]]
    }
}
proc check {path names expected} {
    set ::cells $names
    set ::exceptions {}
    source $path
    if {$::exceptions ne [list $expected]} {error "Unexpected paging hold exceptions: $::exceptions"}
}
set path [lindex $argv 0]
set names {}
set modes {}
foreach pe {1 3 4 6 7 8 9 11} {
    set width [expr {$pe in {4 7 8 11} ? 8 : 1}]
    for {set bit 0} {$bit < $width} {incr bit} {
        set name [format {fabric.array.cell_block[%d].programmable.tile.paging.byte_q[0].stored.bit_[%d].latch_.latch.u} $pe $bit]
        lappend names $name
        if {$bit == 0} {lappend modes $name}
    }
}
check $path $names $modes
proc escape_indices name {return [string map [list {[} {\[} {]} {\]}] $name]}
check $path [lmap n $names {escape_indices $n}] [lmap n $modes {escape_indices $n}]
# Preserve the count while replacing site 1 with a duplicate of site 3.
set ::cells [lreplace $names 0 0 [lindex $names 1]]
if {![catch {source $path} msg] || ![string match {*paging mode latch*} $msg]} {
    error "Expected signoff to reject duplicated paging sites"
}
puts "PASS paging hold exception covers bit zero at each of eight programmable sites"
