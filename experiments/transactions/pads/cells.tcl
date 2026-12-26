# Report the real mapped standard-cell area, excluding SRAM macro masters.
set block [ord::get_db_block]
set dbu [$block getDbUnitsPerMicron]
set total 0
set cells 0
set macros 0
foreach inst [$block getInsts] {
    set master [$inst getMaster]
    if {[$master isBlock]} {
        incr macros
    } else {
        incr cells
        set total [expr {$total+wide([$master getWidth])*[$master getHeight]}]
    }
}
puts "MAPPED $cells $macros [expr {double($total)/$dbu/$dbu}]"
