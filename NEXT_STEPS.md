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

1. **Close the P10 SRAM power-grid overlap.** Job `3021146` reruns the matched
   P10 BIST-blockage / three-iteration antenna configuration with the M4 SRAM
   supply stripes split around every M4 obstruction in the SRAM LEF. The
   overlap checker remains enabled. Its post-PDN connectivity check passed;
   its first GRT checkpoint still showed 28 overflow units. Require the final
   overlap check and exact-GDS reports before accepting the fix.
2. **Close the remaining physical gates on that same source/GDS.** Repair the
   fanout-13 net without bringing antenna violations back; reduce the 28 GRT
   overflow units to the approved limit; qualify IR-drop with source locations;
   and obtain a complete applicable DRC/LVS/antenna/electrical/manufacturing
   report. Do not call the open IHP Preview flow production tapeout signoff.
3. **Ratify the workload and operating contract.** Review
   `docs/WORKLOAD_CONTRACT_DRAFT_V0.md`: required protocols/modes, concurrency,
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

The last matched P10 run (`3019951`) had zero detailed-route, Magic, KLayout,
and LVS findings; zero antenna nets/pins; positive setup/hold slack; and no
setup, hold, slew, or capacitance violations. It still failed the enabled
overlap gate with 22 findings, had one max-fanout violation, 28 GRT overflow
units, and unqualified IR-drop. Job `3021146` is testing the obstruction-aware
PDN repair. Dependent job `3021220` will run the 3×5 saved-ODB region-capacity
preflight after it finishes. The previous `3021124` submission failed before
the flow because its `/tmp` working directory was not visible on the compute
node; it produced no design result.

## Deferred work

FPGA/KV260, old compiler-path cleanup, and unrelated protocol expansion remain
deferred until the single-candidate feasibility and workload decisions above
are resolved. Do not restart the 3×6 branch of the architecture search based
on its prior compiler coverage alone.
