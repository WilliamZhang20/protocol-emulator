# Current 3x5 generic resource-map capacity screen

The user reaffirmed that the generic 3x6 implementation is crossed out and
prioritized physical feasibility before flexibility. This job screens the
current worktree's 3x5 spatial map and generic fabric changes against the same
P10 physical-flow baseline. It measures row-flexible 3x5 region capacity after
power/IO preparation and stops before placement. It is a capacity gate only,
not a physical-closure or tapeout claim.

The runner overlays current `src/` onto P10's matched flow/config, then restores
P10's verified flow controls while applying the current `VERILOG_FILES` list,
3x5 dimensions, CRC/word port at cell 6, row-flex geometry and strict PDN/Magic
settings. Exact run inputs and hashes are printed to the Slurm log and retained
in scratch. The full-run config and submission-time source hashes are also
preserved in `config_full_pnr.json` and `run_manifest.json`.

## Current screen result

Corrected preflight job `3016455` completed on the exact worktree source
(`src/mesh.v` SHA-256 `9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063`).
It selected 26 um channels and estimated worst cell utilization 0.79 and
outside utilization 0.71, below the unchanged 0.85 planning limits. Fifteen
active regions were created. This only passes the capacity gate; it does not
prove post-repair placement, timing, routing, or signoff. Matched full PNR
`3016463` completed global routing and reached stage 48 post-GRT repair. GRT
finished with congestion: 74,431 total overflow units (Metal2 635, Metal3
73,543, Metal4 253), 5,028,948 um wirelength, and 376,346 vias. Clock-related
NDR was relaxed repeatedly. This fails the zero-overflow objective;
job `3016463` was cancelled during repeated post-GRT repair iterations after
capturing the GRT result, to release the matched no-region control. It has no
detailed-route or final signoff result. The cancelled run's configuration
enabled canonical LEF/DEF Magic and PDN checking, but those checks did not
complete. Regions were retained through GPL and floorplan keepouts were
restored before downstream repair.
The captured config has `ERROR_ON_ILLEGAL_OVERLAPS=0`; therefore this run
cannot by itself establish zero unresolved physical exceptions even if all
enabled checks pass. That gate needs an explicit final check or an enabled
rerun on the selected candidate.

## Captured post-CTS checkpoint (intermediate)

The completed stage-44 `OpenROAD.ResizerTimingPostCTS` metrics and state are
preserved in `postcts_44_metrics.json` and `postcts_44_state_out.json` so the
live scratch run is not the only copy. The raw metrics file SHA-256 is
`f8d4c72279be2c41a165608aebeae5c22328d8fdb562799aadc660311acd9509`.

At this checkpoint, slow-corner setup WNS is −14.761 ns (882 violations) and
hold WNS is −4.180 ns (2,052 violations); max-fanout violations are 1,367.
Fast-corner setup WNS is +3.708 ns, while hold WNS is −0.912 ns (2,053
violations). Resized standard-cell area is 570,979 µm² with 98,838.5 µm² of
SRAM macros; timing-repair buffers occupy 129,020 µm². These are post-CTS
intermediate measurements before global/detailed routing and subsequent
repair. They establish serious timing, hold, and fanout risk, but terminal PNR
reports determine the candidate's final physical disposition.

The same stage from the matched P10 control has exactly the same slow-corner
WNS and violation counts. The 3x5 run is not worse on these timing metrics at
this checkpoint, but it costs 4.6% more resized stdcell area, 23.0% more
timing-repair-buffer area, and has 78.1% more estimated wirelength.
`p10_postcts_44_state_out.json` preserves the comparator state.

## Detailed-placement locality comparison (intermediate)

The reusable `measure_placed_locality.py` parser computes area-weighted
standard-cell centroids for each source PE group from a detailed-placement DEF.
The two raw JSON results retain DEF and LEF hashes. It finds all 15 active PEs
and all 22 horizontal/vertical logical-neighbor pairs in both files.

| DPL snapshot | Mean | Median | P95* | Maximum | Population SD |
|---|---:|---:|---:|---:|---:|
| P10 control, `p10_final_odb/41-openroad-detailedplacement` | 409.84 µm | 354.01 µm | 838.52 µm | 861.33 µm | 227.67 µm |
| Current 3x5, `current3x5_generic_region_pnr/41-openroad-detailedplacement` | 294.20 µm | 288.19 µm | 451.41 µm | 552.63 µm | 91.59 µm |

\* P95 uses nearest-rank over the 22 adjacent PE pairs; it is unweighted by
workload and is not a routed-net percentile.

The current snapshot is 28.2% lower in mean distance, 18.6% lower in median,
46.2% lower at P95, 35.8% lower in maximum, and 59.8% lower in population
spread than P10. This is evidence that the
current resource map plus GPL region guidance yields tighter PE centroids after
DPL. It does not isolate the region effect from the map change, include routed
path lengths, or prove predictable delay. A separate bitstream-decoding
analysis weights these centroids by programmed inter-PE sink links for the 30
named standalone images. It recovers 372 links across 29 workloads with links.
Link-weighted mean Euclidean distance is 420.26 um for the current placement
versus 494.52 um for P10 (15.0% lower); the equal-workload mean of each
workload's link-distance average is 354.96 um versus 476.04 um (25.4% lower).
These weights count configured links, not runtime activity, and the four
proposed concurrency mixes have no compiled images in this archive. The
decoding script and per-workload links/results are in `weight_pe_locality.py`
and `workload_weighted_pe_locality.json`. The centroid-only results are in
`placed_locality_dpl.json` and `placed_locality_p10_dpl.json`.

Applying the functional-island reading method to those same DEFs, the updated
parser also measures the bounding box of each PE's placed standard cells. The
mean PE-box aspect ratio is 1.60 for the current run versus 2.57 for P10, and
the coefficient of variation of box area is 0.655 versus 1.139. Mean
box-area utilization (PE standard-cell area divided by its own bbox area) is
0.099 versus 0.059. These values show more compact and less elongated PE
islands in the current DPL snapshot. They are geometric descriptors, not
floorplan utilization or routed connectivity; P10's unconstrained placement
can make an island bbox span unrelated regions of the core. Exact boxes and
the parser/DEF/LEF hashes are in `placed_islands_dpl.json` and
`p10_placed_islands_dpl.json`.

The same DEFs were also binned into equal-area 3x5 core grids. The current
candidate's standard-cell density CV is 0.2840 versus 0.2232 for P10 (27.2%
higher); mean density is 0.4062 versus 0.3834. This flags a real uniformity
tradeoff: logical PE centroids are closer, and per-PE boxes are more compact,
while equal-area standard-cell density is less even. The grid assignment uses
each standard-cell instance center; SRAM macros are excluded from the numerator
but remain within the core area denominator. Full per-bin values are in the
JSON outputs.

## Jigsaw assignment screen (geometry-only)

`jigsaw_assignment_screen.py` keeps the 15 existing row-flex boxes fixed and
searches permutations of logical PE groups among them. Each assignment must
keep every estimated region at or below the preflight limit of 0.85. A
simulated-annealing sweep sampled 719 unique feasible assignments and retained
the nondominated set for unweighted 3x5 mesh-edge Manhattan distance versus
region-utilization CV. The sampled baseline identity map is best for locality:
mean/P95 edge distance 315.9/402.8 um and utilization CV 0.0568. The best
sampled utilization balance lowers CV to 0.0518 (8.8%), but raises mean/P95
distance to 594.7/1,337.2 um (+88% / +232%); max estimated region utilization
remains 0.789. Thus, simply moving PE groups among the current boxes does not
give a clear win. The candidate list, assignments, capacity source hash, RTL
source hash, and method are in `jigsaw_assignment_screen.json`.

This fixed-box screen does not test a true jigsaw floorplan: region shapes and
centers are fixed, traffic is unweighted, and there is no GPL/routing/timing
evidence. The separate variable-shape attempt follows below; it has not
produced a packable candidate.

## Variable-shape jigsaw feasibility attempt

`jigsaw_shape/jigsaw_shape_screen.py` attempts variable-rectangle packing from
the archived per-PE areas. It reserves the 22,398 um² GPL fixed-area charge in
every region, models the SRAM macros and placement keepouts, and requires
26 um between region boxes. In 1,000 randomized greedy trials it found zero
complete packings; the best trial placed 12 of 15 regions. This is **not** proof
that jigsaw packing is infeasible: the search is not exhaustive and may fail
because its placement order or aspect-ratio candidates are weak. The area
bounds leave only about 15,550 um²
of footprint above the current row-flex boxes before the outside-logic
utilization limit is exceeded. A bounded edge-aligned backtracking search
reached 14 of 15 regions in 10,000 nodes and 14 of 15 in 50,000 nodes; neither
pass found a complete packing. This remains a heuristic bound, not an
infeasibility proof. It is geometry-only; no shape candidate was sent to GPL
or PNR. Inputs, limits, outcomes and source hashes are in
`jigsaw_shape/jigsaw_shape_screen.json`.
