# Current 3x5 row-flex capacity preflight 3016455

The exact current worktree RTL passed `Project.MeshRegions` before GPL blockage
insertion. The configured 3x5 resource map has 15 active regions. The search
selected 26 um channels and estimated 0.79 worst-cell utilization and 0.71
outside utilization, below the unchanged 0.85 planning limits. The helper uses
1.16/1.26 demand inflation and charges the full 22,398 um2 GPL blockage area to
each cell region as the GPL placer does. Exact ODB stage input, config, report,
and source hashes are retained here.

This is a capacity pass only. Matched full PNR job 3016463 is running. No
post-repair placement, timing, detailed-route, DRC/LVS, antenna, IR/EM, or
manufacturing signoff conclusion follows from this screen.
