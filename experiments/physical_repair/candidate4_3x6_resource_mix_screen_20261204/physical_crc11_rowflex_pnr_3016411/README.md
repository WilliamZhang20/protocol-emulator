# Row-flex PNR attempt 3016411 (not promotable)

The correct row-flex regions and both GPL blockage rectangles were active.
Global placement completed; regional utilization ranged 19.330% to 84.477%,
with 22,716.288 um2 fixed blockage area charged per region. After GPL, the
region groups remained active (`MESH_REGIONS_GPL_ONLY=false`). Post-GPL
`repair_design` inserted 7,201 buffers in 2,336 nets and DPL failed with
`DPL-0017 cannot place instance _30574_`. The log is evidence that capacity
before repair did not account for repair-cell growth under persistent region
fences; this run did not reach detailed routing or signoff.

The next matched PNR keeps regions for global placement but enables
`MESH_REGIONS_GPL_ONLY=true`, removing region groups before post-GPL repair and
detailed placement. Locality must then be measured from post-DP/GRT placement
and routed timing, not inferred from persistent fences.
