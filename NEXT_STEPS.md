# Fabric convergence: current next steps

**Status:** active; no candidate is tapeout-ready or selected. The current
physical control is P10, the 3×5 fabric with 3 logic, 5 timer/counter, 4
shifter, 2 IO, and CRC resources. The rejected 3×6 implementation stays crossed
out unless a materially different design is justified by a ratified workload
and passes the same physical feasibility gates.

The decision record, measured candidate comparisons, open signoff findings,
workload-contract draft, and source links live in
[`docs/FABRIC_CONVERGENCE.md`](docs/FABRIC_CONVERGENCE.md). Treat it as the
source of truth; this file is only the short execution queue.

## Active work

1. **Finish matched placement experiments.** Active jobs at last check:
   `3022853` tests 0.22 µm SRAM M4 clearance without PE regions; `3022889`
   tests the same clearance with P10 PE-region guidance; `3021919` routes
   generic FLEX at PE3 using the earlier splitter; `3023168` routes FLEX with
   row-flex region guidance; and `3023242` is the corrected no-region FLEX run
   using the same 0.22 µm clearance as `3022853`. Compare final
   DRC/LVS/timing/area/congestion and the identified long setup paths. The P10
   control `3021918` is terminally failed and is not a candidate.
2. **Repair every physical blocker from the exact reports.** `3021918` has
   96 Magic M4.b markers, 2 slow-corner setup violations, 2 max-fanout
   violations, and 23 GRT overflow units. The fanout-repair experiment is
   `3022764`. Qualify IR with actual package/source locations; no source map is
   present, so do not invent one. Require complete applicable DRC/LVS/antenna/
   electrical/manufacturing evidence with no disabled gate or unexplained
   exception. Do not call the open IHP Preview flow production tapeout signoff.
3. **Ratify the workload and operating contract.** Review
   `docs/WORKLOAD_CONTRACT_V0.md`: required protocols/modes, concurrency,
   pin assignments, rates, payload/burst lengths, host service, loss behavior,
   SRAM service, area margin, and timing/routing limits. Keep the 1,030
   generated cases labeled as stress data. I3C remains a generic-fabric
   workload; do not add I3C-specific RTL. Its exact required status must be
   explicit before architecture selection.
4. **Search only feasible 3×5 resource/placement candidates.** Use the
   ratified workloads and matched compiler, RTL, synthesis, placement, routing,
   and signoff inputs. Co-optimize resource mix, adjacent function placement,
   region geometry, SRAM/pad locality, routing congestion, area, timing, and
   physical regularity. Preserve the measured Pareto table and rejected
   candidates; do not promote a compiler-only coverage win.
5. **Verify required protocol pins and gate-level behavior** on the exact
   selected image and GDS. Shared cocotb modules must remain gate-level safe;
   internal hierarchy is restricted to explicitly RTL-only debug tests.

## Current physical evidence

Matched P10 control `3021918` failed after full flow execution: Magic reports
96 M4.b markers and the slow corner has 2 setup violations (WNS −0.050834 ns).
It also reports 2 fanout violations and 23 GRT overflow units. Detailed-route
DRC, KLayout GDS DRC, antenna, disconnected-pin checks, overlap checks, and
unique LVS all pass on its exact GDS; IR remains unqualified without
`VSRC_LOC_FILES`. Magic DRC uses LEF/DEF mode and XOR checking is disabled.
The 96 marker boxes sit at the SRAM M4 obstruction edge. Earlier `3021146`
cleared the 22 overlap findings but retained 96 Magic markers; the 0.22 µm
clearance reruns and matched FLEX/region runs are in progress. No candidate is
tapeout-ready. See `docs/FABRIC_CONVERGENCE.md` for the exact GDS hash, reports,
and path-locality measurements.
The generic FLEX-at-PE3 no-region run `3021919` has reached Magic DRC after
post-route STA: slow setup WNS is −1.057254 ns (15 violations), fanout count is
2, and GRT overflow is 39. Its 1,175.88 µm critical endpoint distance is under
test with row-flex PE guidance in job `3023168`, which is currently optimizing
global routing. The copied preflight geometry-only jigsaw artifact reports
zero feasible 15-region layouts in 1,000 trials and, with its 50,000-node
bound, at most 14 regions packed. Active job `3022084` is rerunning
backtracking with a 1,000,000-node bound; its output has not been written yet.
Treat the old result as a heuristic screen, not a rejection of region
placement or every possible rearrangement.

## Deferred work

FPGA/KV260, old compiler-path cleanup, and unrelated protocol expansion remain
deferred until the single-candidate feasibility and workload decisions above
are resolved. Do not restart the 3×6 branch of the architecture search based
on its prior compiler coverage alone.
