source $::env(SCRIPTS_DIR)/openroad/common/io.tcl
source $::env(SCRIPTS_DIR)/openroad/common/resizer.tcl
read_current_odb
set block [ord::get_db_block]

# A detailed wire becomes invalid if legalization moves or rotates a pin,
# if its driver changes size, or if repair splits the fanout tree.
proc routed_terminals {net} {
    set result {}
    foreach it [$net getITerms] {
        set i [$it getInst]
        lappend result [list [$i getName] [[$it getMTerm] getName] [[$i getMaster] getName] [$i getLocation] [$i getOrient]]
    }
    return [lsort $result]
}
foreach net [$block getNets] {
    if {[$net getWire] ne "NULL"} {set original([$net getName]) [routed_terminals $net]}
}
foreach inst [$block getInsts] {
    set original_orient([$inst getName]) [$inst getOrient]
    set original_y([$inst getName]) [lindex [$inst getLocation] 1]
}
set_propagated_clock [all_clocks]
set_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/set_rc.tcl
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl
estimate_parasitics -global_routing

# The earlier repair handles long wires. Keep this pass focused on diode
# loads by using a threshold larger than the die width.
repair_design -verbose -max_wire_length 2000 \
    -slew_margin $::env(GRT_DESIGN_REPAIR_MAX_SLEW_PCT) \
    -cap_margin $::env(GRT_DESIGN_REPAIR_MAX_CAP_PCT)

# The top-edge detour around SRAM can exceed the 0.3 pF input buffer
# limit even with only one sink. Use the 0.6 pF driver on those ports.
set stronger [[ord::get_db] findMaster sg13cmos5l_buf_2]
if {$stronger eq "NULL"} {error "Missing IHP input buffer sg13cmos5l_buf_2"}
foreach port [$block getBTerms] {
    if {[$port getIoType] ne "INPUT" || [$port getNet] eq "NULL"} {continue}
    foreach pin [[$port getNet] getITerms] {
        set inst [$pin getInst]
        if {[[$inst getMaster] getName] eq "sg13cmos5l_buf_1"} {
            $inst swapMaster $stronger
        }
    }
}

# In the GRID15 edge mapping a diode adds load to this NOR4 output.
# Guard the mapped name with its fanout signature so other mappings skip it.
set weak [$block findInst _45757_]
if {$weak ne "NULL" && [[$weak getMaster] getName] eq "sg13cmos5l_nor4_1"} {
    set loads {}
    foreach term [[[$weak findITerm Y] getNet] getITerms] {
        lappend loads [[$term getInst] getName]
    }
    if {[lsort $loads] eq [lsort {ANTENNA_25 _46758_ _45821_ _45814_ _45796_ _45781_ _45776_ _45767_ _45757_}]} {
        $weak swapMaster [[ord::get_db] findMaster sg13cmos5l_nor4_2]
        puts "Strengthened GRID15 edge NOR4 driver"
    }
}

# The legalizer resets horizontal mirroring even with optimization off.
# Preserve the original orientation on unchanged rows to keep pin access
# and the existing wires. Let the legalizer orient cells that changed rows.
set ::env(PL_OPTIMIZE_MIRRORING) 0
source $::env(SCRIPTS_DIR)/openroad/common/dpl.tcl
foreach inst [$block getInsts] {
    set key [$inst getName]
    if {![info exists original_orient($key)]} {continue}
    lassign [$inst getLocation] x y
    if {$y == $original_y($key) && [$inst getOrient] ne $original_orient($key)} {
        $inst setOrient $original_orient($key)
        $inst setLocation $x $y
    }
}
check_placement -verbose
unset_dont_touch_objects
source $::env(SCRIPTS_DIR)/openroad/common/grt.tcl

# LateRoute retains the other wires. Supply stripes use special wires.
set touched 0
foreach net [$block getNets] {
    set wire [$net getWire]
    if {$wire eq "NULL"} {continue}
    if {![info exists original([$net getName])] || [routed_terminals $net] ne $original([$net getName])} {
        odb::dbWire_destroy $wire
        incr touched
    }
}
puts "Routes invalidated by repair $touched"
write_views
