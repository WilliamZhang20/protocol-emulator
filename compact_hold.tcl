source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set_propagated_clock [all_clocks]
set_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
estimate_parasitics -placement

# Only edit inserted delay cells. Avoid touching functional or clock buffers.
proc compact_hold {margin} {
    set original sg13cmos5l_dlygate4sd3_1
    set block [ord::get_db_block]
    set candidates {}
    foreach pin [get_pins -quiet hold*/X] {
        if {![regexp {^(hold[0-9]+)/X$} [get_full_name $pin] -> name]} continue
        set inst [$block findInst $name]
        if {[$inst isDoNotTouch] || [[$inst getMaster] getName] ne $original} continue
        set slack [get_property $pin slack_min]
        if {![string is double -strict $slack] || $slack >= 100 || $slack < $margin + 0.130} continue
        set type [expr {$slack >= $margin + 0.215 ? "buf_1" : "dlygate4sd2_1"}]
        dict set candidates $name $type
    }
    dict for {name type} $candidates {replace_cell $name sg13cmos5l_$type}

    # Two edits on one path can consume the same slack. Recompute after
    # each batch. Try an intermediate delay before full rollback.
    for {set pass 0} {$pass < 4} {incr pass} {
        estimate_parasitics -placement
        set undo {}
        dict for {name type} $candidates {
            if {[get_property [get_pins $name/X] slack_min] < $margin + 0.025} {
                lappend undo $name
            }
        }
        if {![llength $undo]} break
        if {$pass == 3} {set undo [dict keys $candidates]}
        foreach name $undo {
            if {$pass < 2 && [dict get $candidates $name] eq "buf_1"} {
                replace_cell $name sg13cmos5l_dlygate4sd2_1
                dict set candidates $name dlygate4sd2_1
            } else {
                replace_cell $name $original
                dict unset candidates $name
            }
        }
    }
    puts "Compacted [dict size $candidates] inserted delay cells"
}

set margin $::env(PL_RESIZER_HOLD_SLACK_MARGIN)
compact_hold $margin
estimate_parasitics -placement
repair_timing -hold -hold_margin $margin -setup_margin $::env(PL_RESIZER_SETUP_SLACK_MARGIN) \
    -max_buffer_percent $::env(PL_RESIZER_HOLD_MAX_BUFFER_PCT)
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
unset_dont_touch_objects
estimate_parasitics -placement
report_worst_slack -min -digits 5
report_worst_slack -max -digits 5
write_views
