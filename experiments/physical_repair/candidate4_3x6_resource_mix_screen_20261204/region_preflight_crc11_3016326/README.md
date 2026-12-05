# CRC11 16-active region-capacity preflight 3016326

The run reached `Project.MeshRegions` after `Odb.ApplyDEFTemplate` (after
IO/custom-IO placement) and exited with its capacity gate. It found 16 active
cell regions among the configured 3x6 grid; the ODB reported zero fixed
standard-cell instances. The best deterministic geometry-search result was
1.06 estimated utilization for the worst cell and 0.89 for outside logic,
both above the 0.85 planning limit. No regions were emitted and no PNR ran.

This supersedes the invalid 0.67 estimate from 3016233. The helper applies
1.16 demand inflation and subtracts the full 22,398 um2 GPL blockage area from
each cell, matching GPL's fixed-area accounting. Full flow log and stage
configuration are retained beside this note; source inputs are in the Slurm
scratch candidate and launch script.
