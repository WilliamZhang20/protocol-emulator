# Fabric convergence: current next steps

**Status (2026-12-04 22:14 EST):** active; no candidate is tapeout-ready or selected. The current
physical control is P10, the 3×5 fabric with 3 logic, 5 timer/counter, 4
shifter, 2 IO, and CRC resources. The rejected 3×6 implementation stays crossed
out unless a materially different design is justified by a ratified workload
and passes the same physical feasibility gates.

The decision record, measured candidate comparisons, open signoff findings,
workload-contract draft, and source links live in
[`docs/FABRIC_CONVERGENCE.md`](docs/FABRIC_CONVERGENCE.md). Treat it as the
source of truth; this file is only the short execution queue.

## Active work

1. **Finish matched placement experiments.** Current active jobs:
   `3022889` P10 region has advanced from GRT into antenna repair; FLEX-region
   `3023168` remains in GRT congestion fallback. FLEX no-region `3023242`
   completed its physical checks and failed: full-GDS Magic reports 32 M4.e
   markers at SRAM edges, slow setup WNS is −1.057254 ns (15 paths), and
   max-fanout has 2 violations. Detailed-route DRC, antenna, KLayout DRC, and
   LVS pass. P10 CTS4/resizer `3023831`
   and corrected-clearance P10 `3023947` remain in detailed route with interim
   violations. Region-fenced FLEX follow-up `3024153` failed at post-GPL repair:
   DPL could not place instance `_31611_` with all 15 PE regions retained
   (`DPL-0017`) after inserting 8,167 buffers. The region-guided `3023168`
   removes fences after GPL and is still the active soft-guidance experiment.
   These are interim or failing checkpoints, not a promotable result.
   P10 clearance job `3022853` terminated with 32 M4.e markers after reducing
   the earlier 96 M4.b markers. Runs `3022853`, `3022889`, `3023168`,
   `3023242`, `3023831`, and initial clearance run `3023916` were
   staged with a stale PDN plugin that omitted the integrated post-extension
   connectivity check. Post-hoc audit job `3024022` ran the same direct
   `check_power_grid` against their five saved stage-22 ODBs; all five pass for
   VPWR and VGND. The exact ODB/checker hashes are in
   [`pdn_connectivity_posthoc_3024022.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/pdn_connectivity_posthoc_3024022.json).
   `3023916` had no stage-22 ODB. FLEX `3023242` itself staged the old PDN
   plugin: its final metrics retain 834 pre-extension PSM connectivity
   findings, even though the exact stage-22 ODB passed the post-hoc audit and
   final IR analysis reports all VPWR/VGND shapes connected. Treat the flow's
   deferred PSM error as unresolved stale-flow evidence, not as a waiver.
   Corrected integrated post-extension
   connectivity checking is back in the source plugin; job `3023947` reruns the 0.50 µm
   clearance with that gate enabled and has passed the stage-22 connectivity
   check (all VPWR/VGND shapes connected). It completed global route with
   26 overflow units, 2,773,756 µm estimated wire, and 285,590 vias. The
   matched 0.22 µm repair run `3023831` has identical global-route metrics;
   the clearance change has not affected this stage's area or congestion.
   Post-GRT antenna repair inserted 32 diodes; the immediate antenna check is
   now zero nets and zero pins. Detailed route and final signoff remain
   pending. `3023916` was stopped before placement.
   Before the post-GRT resizer, saved state showed slow setup WNS −14.761 ns
   with 882 violations, hold WNS −4.180 ns, 9,259 max-slew findings, and
   1,367 max-fanout findings. Stage 52 then reported no setup violations and
   inserted two hold buffers. Stage 53 reports typical-corner setup WNS
   +9.172 ns, hold WNS +0.506 ns, and zero setup, hold, slew, fanout, and
   capacitance violations. Detailed routing has started; slow/fast final STA
   and signoff are still pending.
   Fanout run `3022764` did use the post-extension checker; its stage-22 log
   reports all VPWR/VGND shapes connected. Its other signoff blockers remain.
   Supplemental full-GDS Magic job `3023808` exited 0 but reported 116,188
   marker fragments; all are inside the two SRAM macro bounding boxes. This
   localizes the disagreement but does not establish a foundry waiver or a
   zero-violation result. The same GDS's configured KLayout DRC reports zero;
   classify this as an unresolved checker/macro-qualification issue pending
   authoritative SRAM signoff basis. The PDK KLayout deck defaults to deep
   mode, so do not assume it simply ignores macro contents.
   A matched FLEX 0.50 µm run is being prepared against P10 `3023947` to test
   the SRAM-edge M4.e findings using the integrated checker. No candidate has
   a terminal zero-exception signoff result. P10 control
   `3021918` and old-splitter FLEX `3021919` are terminal failures, not
   candidates.
2. **Repair every physical blocker from the exact reports.** `3021918` has
   96 Magic M4.b markers, 2 slow-corner setup violations, 2 max-fanout
   violations, and 23 GRT overflow units. Fanout trial `3022764` shows all 16
   max-fanout violations are CTS branches (fanout 16, library limit 8), while
   two slew violations are on `uio_out[6]` with roughly 280 µm placed
   separation. Test CTS branching and pin-cone locality repairs against the
   exact reports; matched repair job `3023831` tests both changes. Qualify IR
   with actual package/source locations; no source
   map is present, so do not invent one. Require complete applicable DRC/LVS/antenna/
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
FLEX no-region job `3021919` terminated: KLayout DRC, antenna, and LVS pass,
but Magic reports 96 M4.b markers at the SRAM obstruction edge, so the flow
fails. Slow setup is −1.057254 ns (15 violations); GRT overflow is 39 and its
critical endpoint distance is 1,175.88 µm. It used the old splitter; corrected
0.22 µm FLEX job `3023242` is the relevant clearance comparison and has
advanced through post-GRT antenna repair. FLEX region job `3023168` remains in
global routing. Jigsaw search
`3022084` timed out at two hours without producing output. The earlier
1,000-trial heuristic found no candidate, but its capacity input already
contains a feasible 15-box row-major baseline: maximum region utilization
0.802, outside utilization 0.709, and mean structural-edge center distance
315.86 µm. Seed the next geometry/function-placement search from those boxes;
do not repeat the same uncheckpointed DFS.

## Deferred work

FPGA/KV260, old compiler-path cleanup, and unrelated protocol expansion remain
deferred until the single-candidate feasibility and workload decisions above
are resolved. Do not restart the 3×6 branch of the architecture search based
on its prior compiler coverage alone.
