# Correct-order row-flex capacity preflight 3016408

This run uses the normal flow order: `Project.MeshRegions` follows
`Odb.AddRoutingObstructions` and precedes `Project.AddGplBlockages`. It
therefore clears floorplan placement obstructions before the GPL-specific
blockages are inserted, and does not delete those later GPL blockages.

The exact CRC11 16-active source produced 16 active regions in a 3x6 grid, with
row-flexible column partitions, 24 um channels, estimated worst cell
utilization 0.82 and outside utilization 0.81 (both below the unchanged 0.85
planning limit). The report uses the global GPL blockage charge and demand
inflation. This is a capacity pass only; matched PNR job 3016411 is the next
physical evidence gate.
