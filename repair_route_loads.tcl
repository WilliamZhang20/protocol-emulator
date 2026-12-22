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

# GRID15 Edge DMA, characterized after detailed routing. Check the mapped
# drivers and all loads before resizing anything. Other mappings retain
# the generic repairs above. Entries are ordered as in the routed trial.
proc strengthen_grid15_dma {block} {
    set changes {}
    foreach {name pin old new loads} {
        _48445_ Y nor3_1 nor3_2 {_48447_ _48510_ _48556_ _48594_ _48635_ _48674_ _48703_ _48740_}
        _27505_ Y nor3_1 nor3_2 {fanout2679 fanout2689}
        fanout2679 X buf_1 buf_4 {_34038_ _41393_ _41410_ fanout2678 max_length2680}
        fanout2678 X buf_1 buf_4 {_49566_ _49578_ fanout2675 fanout2676 fanout2677}
        fanout2676 X buf_1 buf_2 {_27671_ _27795_ _29137_ _49573_}
        fanout5064 X buf_1 buf_2 {fanout5063 wire5065 wire5066}
        fanout3633 X buf_1 buf_2 {_40471_ _40498_ _40509_ _40524_ _40534_ _40535_ _40565_ fanout3632}
        fanout2937 X buf_1 buf_4 {_26877_ _27047_ _27281_ fanout2936}
        fanout2936 X buf_1 buf_4 {_30438_ _32634_ _32704_ _32728_ _32773_ _32840_ fanout2935}
        fanout665 X buf_1 buf_4 {_29716_ _29727_ _31163_ _31203_ _31235_ _31259_ _31306_ _31316_}
        fanout722 X buf_1 buf_2 {_29852_ _29939_ _29960_ _29982_ _30004_ _30040_ _30046_ _30052_}
        _28126_ Y nor4_1 nor4_2 {_28130_ _28143_ _28144_}
        fanout4894 X buf_1 buf_4 {_28600_ _39737_ _39807_ _39905_ fanout4893}
        fanout4893 X buf_1 buf_4 {_26109_ _39522_ _39582_ _39649_ _39703_ _39848_ _39922_ fabric.fabric.local_tap_[5].tap.fabric_tap_cell}
        fanout2791 X buf_1 buf_4 {_26873_ _30999_ _31004_ _32948_ _32978_ _33008_ _33068_ fanout2790}
        fanout2790 X buf_1 buf_4 {_30925_ _30942_ _30949_ _30964_ _30975_ _30982_ _30989_ _30994_}
        fanout2939 X buf_1 buf_4 {_26041_ _26630_ _26767_ _26877_ _26995_ _27047_ _27214_}
        fanout2739 X buf_1 buf_4 {ANTENNA_85 _26696_ _26827_ _26937_ _27109_ _27161_ _27282_ fanout2738}
        fanout1251 X buf_1 buf_4 {_30503_ _30664_ _30676_ _31914_ _31937_ _31972_ fanout1250}
        fanout1067 X buf_1 buf_4 {_31355_ fanout1066 wire1069}
        fanout2738 X buf_1 buf_2 {_30443_ _30468_ fanout2736 fanout2737}
        fanout115 X buf_1 buf_2 {_43904_ _43934_ _43968_ _43970_ _44005_ _44022_ _44143_ _44195_}
        fanout956 X buf_1 buf_2 {_30287_ _30310_ _30333_ _30356_ _30395_ _30472_ _30478_ _30484_}
        fanout879 X buf_1 buf_2 {_30159_ _30181_ _30225_ _32519_ _32540_ _32574_ fanout878}
        fanout1066 X buf_1 buf_2 {_29468_ _29528_ _31388_ _31412_ fanout1065}
        fanout51 X buf_1 buf_2 {_44851_ _44852_ _44853_ _45047_ _45469_ _45514_ _45554_ _45656_}
        fanout1255 X buf_1 buf_2 {_30501_ _30545_ _30677_ _31917_ _31933_ _31973_ fanout1254}
        _27998_ Y nor4_1 nor4_2 {_28013_ _28015_}
    } {
        set inst [$block findInst $name]
        if {$inst eq "NULL" || [[$inst getMaster] getName] ne "sg13cmos5l_$old"} {
            puts "Skipping GRID15 DMA sizing at unmatched driver $name"
            return
        }
        set net [[$inst findITerm $pin] getNet]
        if {$net eq "NULL"} {return}
        set actual {}
        foreach term [$net getITerms] {
            set sink [[$term getInst] getName]
            lappend actual [string map [list "\\" ""] $sink]
        }
        if {[lsort $actual] ne [lsort [linsert $loads 0 $name]]} {
            puts "Skipping GRID15 DMA sizing at unmatched fanout $name ($actual)"
            return
        }
        set master [[ord::get_db] findMaster sg13cmos5l_$new]
        if {$master eq "NULL"} {error "Missing IHP cell sg13cmos5l_$new"}
        lappend changes $inst $master
    }
    foreach {inst master} $changes {
        $inst swapMaster $master
    }
    puts "Applied GRID15 DMA sizing to [expr {[llength $changes] / 2}] drivers"
}
strengthen_grid15_dma $block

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
