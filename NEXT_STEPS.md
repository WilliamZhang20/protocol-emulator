# Fabric convergence: current next steps

**Status (2026-12-04 20:56 EST):** active; no candidate is tapeout-ready or selected. The current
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
   tests the same clearance with P10 PE-region guidance; `3023168` routes FLEX
   with row-flex region guidance; and `3023242` is the corrected no-region FLEX
   run using the same 0.22 µm clearance as `3022853`. `3021919` is terminally
   failed on Magic DRC with the old splitter. Compare final
   DRC/LVS/timing/area/congestion and the identified long setup paths. The P10
   no-region clearance run `3022853` reached zero detailed-route violations
   after five router iterations. Its antenna repair found 39 net/pin
   violations, inserted 44 diodes, and restarted routing; that reroute again
   reached zero DRT violations, but left 3 antenna net/pin violations, so 3
   more diodes were inserted and routing restarted. Fanout repair `3022764`
   also reached zero DRT violations, then found 64 antenna net violations and
   inserted 64 diodes before rerouting. `3022853` has since reached Magic DRC;
   `3022889` remains in GRT iteration 27/50; `3023168` in GRT iteration 17/50;
   and `3023242` is at 60% DRT with 19,774 interim violations. `3022764` has
   zero DRT and antenna violations but is still in Magic DRC. Its post-route
   STA report has 16 clock-tree max-fanout violations and two slow-corner slew
   violations on the `uio_out[6]` cone, so it is not a passing result. Exact
   details and checker limitations are in the convergence record. No final
   candidate result is available.
   control `3021918` is terminally failed and is not a candidate.
2. **Repair every physical blocker from the exact reports.** `3021918` has
   96 Magic M4.b markers, 2 slow-corner setup violations, 2 max-fanout
   violations, and 23 GRT overflow units. Fanout trial `3022764` shows all 16
   max-fanout violations are CTS branches (fanout 16, library limit 8), while
   two slew violations are on `uio_out[6]` with roughly 280 µm placed
   separation. Test CTS branching and pin-cone locality repairs against the
   exact reports. Qualify IR with actual package/source locations; no source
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
