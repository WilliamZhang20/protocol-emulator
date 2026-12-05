# Fabric convergence baseline

Status: active convergence plan; no tapeout candidate has passed all gates.

This document is the working decision record for converging to one fabric. The
candidate-4 decision matrix and compiler architecture study remain the detailed
measurement archives; this file sets the order for using that evidence.

## Goal

Select one protocol-agnostic fabric that implements the frozen product workload
and protocol contract, fits the available die area, meets timing and routing
limits, has a regular physical arrangement with local communication regions,
and passes all applicable manufacturing and electrical signoff checks with no
unresolved violations or exceptions. Preserve measured Pareto tradeoffs rather
than hiding them in an arbitrary weighted score.

**Implementation boundary:** do not add I3C-specific or I3C-hardened RTL.
Any RTL changes must improve reusable fabric primitives or resource composition
independently of a named protocol. I3C may remain a compiler/pin-level workload
used to expose gaps in those generic capabilities; its failure alone does not
authorize protocol-specific hardware.

## Candidate decision rule

Use two stages; do not collapse them into one weighted score.

1. **Feasibility gates (non-negotiable):** exact frozen required workload and
   pin behavior pass; the candidate fits the approved die/core area and timing
   budgets; matched detailed route and power delivery complete; applicable
   foundry/PDK DRC, LVS, antenna, electrical, IR/EM and manufacturing checks
   report zero unwaived violations; no checker is disabled or omitted from the
   declared signoff set. A missing approved limit, unqualified macro/deck,
   incomplete report, or unresolved exception is a failed gate, not a Pareto
   tradeoff. The production PDK/signoff authority must define the exact checks
   and numeric limits before a tapeout claim.
2. **Pareto selection among feasible candidates:** compare required and
   optional workload coverage, area headroom, setup/hold margin, route overflow
   and wire/via demand, locality, and physical regularity. Preserve each
   metric and its exact source/report; do not hide tradeoffs in an arbitrary
   scalar. Locality must include measured placement/routed distances between
   communicating functions and SRAM/pad anchors, plus region crossings.
   Report median/p95 routed distance and wire length for connected resource
   pairs, plus cross-region net count. For uniformity, publish the floorplan
   with tile pitch/region boundaries, per-region resource counts, and the
   coefficient of variation of standard-cell density across equal-area
   regions. These are comparison metrics, not invented pass thresholds;
   visual uniformity alone is not evidence. Prefer a candidate only when its
   tradeoffs are understood against the workload contract.

The following contract inputs are intentionally unresolved and block candidate
selection: required versus optional/stress workloads and exact image hashes;
protocol modes and pin assignments; concurrency, rates, payload duration,
host polling/service and loss tolerance; maximum area and minimum area margin;
clock/IO timing corners and required slack; route/congestion and IR/EM limits;
and the qualified production PDK/deck. `PRODUCT_SCREEN_V0` and the generated
1,030-program corpus are exploratory evidence, not substitutes for these
decisions. Record the approved values and hashes before the next architecture
promotion.

## Foundry qualification and zero-exception condition

This repository's flow targets IHP SG13CMOS5L. The official
[IHP-Open-PDK status](https://github.com/IHP-GmbH/IHP-Open-PDK) currently labels
SG13CMOS5L **Preview** and says it is not intended for production use. A clean
run of this open flow therefore cannot by itself prove production tapeout
readiness; closure also requires a production-approved PDK/deck and the
foundry's applicable signoff criteria.

The supplied SRAM is not clean in the project's standalone full-rule Magic
run: its report contains 58,088 raw markers, while the full-chip scans contain
about twice that count and localize those markers to the SRAM footprints. The
project config disables Magic DRC for the abstracted SRAM integration, and the
macro README documents LEF/GDS differences. This localization is useful for
triage, but it is not zero DRC, a waiver, or macro qualification. The focused
actual-GDS Magic extraction diagnostic `3013938` completed with the overlap
checker enabled: 27 illegal overlaps (23 pwell/nwell and 4 rmetal/metal) and
six separate missing-terminal/device-to-supply extraction reports. Using the
Magic scale and exact DEF/LEF geometry, all 27 overlap marker centers map inside
SRAM bank 1; the six missing-terminal reports map geometrically to two decap
fillers (`FILLER_1_3542` / `sg13cmos5l_decap_8`, four reports, and
`FILLER_3_3575` / `sg13cmos5l_decap_4`, two reports). Qualify those exact
standard-cell extraction views and the applicable signoff deck before deciding
whether these are physical violations or extraction-view artifacts. This tests
whether the documented SRAM LEF/GDS mismatch causes the earlier 22 abstract-
path overlaps; it does not qualify the SRAM macro or replace Magic/KLayout DRC
and LVS. The extraction markers are not by themselves foundry DRC results.
For the zero-exception objective, require an authoritative foundry deck that
reports zero applicable SRAM and top-level violations, or a different memory
implementation that passes the same clean signoff gates. Do not promote a
candidate while this evidence is absent.

## Candidate status

| Status | Candidate | Decision and evidence |
|---|---|---|
| Sole physical-closure control | P10: candidate-4 3x5 + RX FIFO + CTS clustering size 6 | Original archived PNR: [`candidate4_fifo_cts6_3009363`](experiments/physical_repair/candidate4_fifo_cts6_3009363/), GDS SHA-256 `57547d03acf90b0d8671c69411275550ca820753630892be14293c0a0c883959`. Exact-source replay `3013299` completed on KLayout GDS SHA-256 `d3e9eba412a06bd332348a0e6644489c5e4816a6d6528f975d7125b5764fb269`: routed DRC 0, KLayout DRC 0, and LVS 0; but fanout 1, antenna 1, GRT overflow 28, Magic DRC disabled, 22 overlaps with the overlap gate disabled, and IR-drop lacks source locations. Actual-GDS extraction `3013938` adds 27 illegal overlaps plus six missing-terminal extraction reports. Final area is 549,899 µm² standard cells plus 98,838.5 µm² macros. Full checkpoint and reports: [`p10_final_odb_replay_3013299`](experiments/physical_repair/p10_final_odb_replay_3013299/). Exact-GDS full-rule Magic DRC `3013847` completed with 116,190 raw markers, all marker centers inside SRAM boxes (58,097 bank 0 and 58,093 bank 1; zero outside/ambiguous). The report differs from two standalone macro reports by +5 N-well-spacing and +9 contact-overlap markers; this is localization, not a clean DRC or macro qualification. Report/classification are archived under `p10_final_odb_replay_3013299/reports/magic_full/`. `MESH_REGIONS` is disabled, so neither run proves physical locality. P10 remains a control, not a tapeout candidate. |
| Rejected as currently implemented | Generic 3x6 | Crossed out for the measured implementation: approximately 11% more standard-cell area, 1.6–2.1 ns setup failure, and worse route pressure. Its measured final instance utilization (57.99–58.23% of the 1,208,170 µm² fixed core) fits the floorplan geometry; the project has not frozen an acceptable minimum area margin, so area is a Pareto cost, not a demonstrated hard-limit failure. Retain the generic-resource concept only for a materially different region-aware design if frozen product workloads prove the capacity is required. |
| Rejected: physical gates fail | Anneal0-LR, rebalance cell 2 from timer to shifter | Matched job `3013545` completed on the same resource multiset, FIFO, CTS setting, config and flow as P10. GRT overflow improves 28→22 (M2 5→3, M3 18→17, M4 5→2); estimated wirelength 2,767,629→2,760,991 µm (-0.24%), stdcell area 545,900→544,708 µm² (-0.22%), and vias rise 284,065→284,660 (+0.21%). Final routed result: zero route DRC errors, 2,059,449 µm / 288,598 vias. Final KLayout DRC and LVS checkers pass, but antenna reports 3 nets / 3 pins; slow-corner setup has 65 violations at -3.137 ns WNS / -98.531 ns TNS; one max-fanout violation remains; Magic illegal-overlap reports 20. PDN emitted PSM-0069/unconnected-shape warnings; IR-drop lacks `VSRC_LOC_FILES`; SRAM parasitics were unavailable at timing corners. Final area is 549,847 µm² standard cells + 98,838.5 µm² macros. The exact KLayout-streamout GDS hash is `f78e9d89e6ed81f661f44e5aea19a3d1be3b2ed8dc4942e5b16e318d80155330`; metrics/log and hashes are in the [Anneal0-LR archive](experiments/physical_repair/anneal0_lr_pnr_20261203/README.md). Compiler screen maps the same 30 named standalone workloads, 3/4 exploratory concurrency cases and 349/1,000 generated cases as P10. Mean PE-link distance is longer (1.297 vs 1.225 grid steps); estimated pad/stream distances are shorter (719/556 µm vs 1,229/787 µm). Physical PE locality remains unmeasured. This is a rejected intermediate Pareto point, not a promotion. |
| Rejected as implemented | P12: same-size logic→timer/counter trade | Maps 438/1,030 (+59) in the generated census; physical result reduces stdcell area 2.47% and routed wire/vias 2.15%/3.93%, but slow setup is −0.995 ns with 19 violations, fanout is 153, one antenna net/pin remains, and PDN/overlap/Magic findings remain unresolved. Timing no-go; this does not dominate P10. See the [PNR archive](experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/README.md) and [resource study](../../protocol-emulator-compiler/experiments/arch_study/RESOURCE_AND_SERVICE_STUDY.md). |
| Rejected for the provisional named-workload screen; retain as a compiler Pareto point | 3x5 same 15 PEs, 3 shifters / 7 timer-counters / 2 IO / 2 logic | Exact compiler census maps 495/1,030 generated programs (+116 vs P10's 379) for each of three legal placements that preserve CRC-to-shifter adjacency. But every placement maps only 29/34 provisional named workloads vs P10's 33/34, failing `i2c_target_rw`, `i3c_sdr_target`, `usb`, `usb_device`, and `usb_device_in` because these each require 3 logic PEs and the mix has 2. The best compiler mean-grid placement (move cell 10 shifter to timer) is 1.475 on the generated corpus vs P10 1.261; on the provisional 34 rows it is 1.485 vs 1.696. These are compiler proxies, not routed locality or PPA. No physical run was launched because the candidate fails the proposed mapping gate. See [resource-mix screen](experiments/physical_repair/candidate4_3x5_resource_mix_screen_20261204.json). |
| Not promotable: slow setup and antenna hard-gate failures; signoff incomplete | 3x6, 16 active resources: 3 shifters / 7 timer-counters / 2 IO / 3 logic / CRC + 2 switch-only cells | Exact generated corpus maps 500/1,030; the other 530 fail for resources. The provisional 34-row screen maps 34/34. Among nine tested placements, `none` cells at row-major cells 14 and 5 preserve CRC-to-shifter adjacency and give the best mapped-corpus geometry proxies: mean critical hops 0.852, mean track wires 3.242, maximum 2 hops. A matched first-feasible placement/routing proxy for the same 34 named rows gives 0.706 mean critical hops and 3.882 mean routed track wires, versus 17-active at 0.647/3.441; per-workload results and source hashes are in `named_locality_16active.json`. Source-to-placed-cell centroids from matched DEFs give 460.5 µm mean / 1,147.5 µm max logical-neighbor distance, versus 445.4/1,063.0 µm for 17-active; archived in `placed_cell_locality.json`. The physical centroid metric is not workload-weighted or routed path length and shows that logical locality has not been physically realized. Failure classification against the exact demand table shows 314 shifter-only failures, 109 shifter+IO, 58 shifter+IO+logic, and 49 IO-only; axis totals overlap (481 shifter, 216 IO, 58 logic), and timer capacity is no longer a failure axis. The full census is retained as `16active_census.json`, with its classification in [failure classification](experiments/physical_repair/candidate4_3x6_16active_failure_classification_20261204.json). The 17-active mix keeps the same 34/34 named-workload mapping and increases generated-corpus mapping to 753. Both maps use a dirty compiler worktree at HEAD `33e9e96f884d6a5767dbd2976e9decdaeb5668f7`. Candidate RTL uses the generic resource-kind/NONE implementation. Matched Yosys synthesis job `3015154` reports 425,551.2282 µm² with SRAM blackboxed (6.17% below 17-active and 0.61% below the P10 synthesis baseline); hierarchy and consistency checks passed. Matched PNR `3015171` completed detailed route with zero route DRC items, 2,144,606 µm wire and 302,450 vias. Post-route slow setup fails at WNS −1.208250 ns / TNS −13.843528 ns with 30 violating paths; fast/typ setup and all hold checks pass, with zero max-slew/fanout/cap violations. The worst path is CRC additive in cell 7 to `fabric.rd_left[0]`, with placed cell centers 948.7 µm apart. Post-repair antenna has 2 violating nets/pins. Final post-route area is 566,202 µm² stdcell + 98,838.5 µm² SRAM macros; timing-repair buffers consume 109,613 µm². IR estimates 0.02% VPWR / 0.01% VGND drop with connected shapes, but `VSRC_LOC_FILES` is unset. Exact KLayout GDS SHA-256 is `f4bdd6a3a8c7fcc6fd2a42f62047ea8d0ef02ced81a1d092139d2afeace3b4bc`. The original PNR failed its experimental full-GDS Magic gate on SRAM-interior markers; KLayout DRC is zero and LVS uniquely matches. Separate canonical Magic LEF/DEF integration check `3016070` completed with two M3.f macro-edge violations on this exact original cell-7 CRC DEF. Interim reports are in [`physical_16active_interim_3015171`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/physical_16active_interim_3015171/). Exact-map RTL top-level pin regression passed all 30 compiled-program tests. Separate I3C pin check fails ENTDAA after five bytes with `12 34 56 78 9A FF FF FF`; RTL-only trace leaves two words queued and `reading` asserted while the program-level send event stops. This remains a protocol workload/compiler-control failure, not a justification for specialized RTL. |
| Not promotable: post-route timing hard-gate failure; signoff incomplete | 3x6, 17 active resources: 4 shifters / 7 timer-counters / 2 IO / 3 logic / CRC + 1 switch-only cell | Slurm `3014185` maps 753/1,030, exactly the independent capacity upper bound; 34/34 provisional named workloads map, including the I3C SDR image. The 277 failures are all resource refusals: 61 shifter-only, 158 IO-only, 58 shifter+IO+logic (overlapping axis totals: sh 119, IO 216, logic 58). The candidate kind map relocates cell 5 IO→shifter and cell 14 shifter→switch-only. Generic resource-map/NONE RTL synthesized in `3014360`; Yosys hierarchy and consistency checks reported zero problems; mapped area is 453,548.5542 µm² (SRAM blackboxed), +10.64% versus 3x5 candidate-4 baseline and −1.60% versus the full 3x6 synthesis screen. This is pre-placement area only. All 30 proposed named workloads compiled for the exact map. The first aggregate run's two USB-host failures were due to the test helper reading high 3x6 flags from `0x18`; the correct extension register is `0x29`. The prior 29/30 pass claim is withdrawn: `test/Makefile` overrode the selected 3x6 `SRC_DIR`, so the PE parameter helper wrote the 3x5 map into the 3x6 image. The Makefile and helper are corrected; the exact-source `chip_compiled_programs` pin regression passed. The separate I3C pin testcase fails ENTDAA after five identity bytes; compiler mapping is not protocol proof. The old XMLs are retained but are not candidate evidence. Candidate PNR attempt `3014608` failed during staging before physical design because its destination lacked `src/config.json`. Corrected retry `3014922` is running with Magic GDS DRC and the PDN checker enabled. A lower-area 16-active alternative completed generic RTL synthesis and matched PNR `3015171`, but failed slow-corner setup and antenna gates; its interim reports are archived in `physical_16active_interim_3015171/`. Compiler first-feasible locality job `3014925` mapped all 34 named rows; mean critical hops 0.647 and mean routed track wires 3.441 (USB maximum 20). These are placement/routing proxies, not physical-locality proof. Matched flow Yosys synthesis area is 473,849 µm² vs P10 428,168 (+10.67%); intermediate post-CTS resized stdcell area is 598,358 µm² vs P10 545,900 (+9.61%). After global-route repair, the candidate has 49 overflow units, 3,068,316 µm wire and 329,567 vias versus P10 at 28, 2,767,629 µm and 284,065 vias; congestion remains worse. Detailed route completed with zero route DRC errors, 2,213,996 µm wire and 321,617 vias after antenna repair. Post-repair antenna checks report zero violating nets/pins after 51 diodes were inserted for 49 initial violations. Post-route STA fails slow setup: WNS −3.756826 ns, TNS −92.9313 ns, 70 violations; hold, max slew, max fanout and max capacitance counts are zero. The worst path runs from cell 7 CRC additive through a 4,935-load net and long buffer/logic chain to `fabric.rd_left[10]`, exposing a general routing/locality timing problem. Post-route stdcell area is 607,240 µm² plus 98,838.5 µm² macros, including 119,716 µm² timing-repair buffers. IR estimates 0.02% drop with connected rails, but `VSRC_LOC_FILES` is unset. Magic DRC is enabled and still running; KLayout DRC and LVS have not completed. The exact streamout GDS hash is `6c3810f17f97132017f9c4f48533953d6caa82e5c6ca6d92df66da5e490ba4a4`. Matched 16-active DRT is actively consuming CPU but has not produced a route log yet; neither PNR job is terminal. All 30 16-active exact-source compiled-program pin tests pass; its separate I3C pin test has the same five-byte failure. Final PPA and signoff remain unestablished. No I3C-specific RTL was added. I3C remains a workload-level diagnostic for general compiler/fabric capability, never a trigger for specialized RTL. See the [experiment archive](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/README.md). |

## Matched 16-active / 17-active locality and region capacity

The same 34 proposed workloads produce 452 source-to-sink PE communication
edges per resource map. Joining those edges to standard-cell-area-weighted PE
centroids from matched post-GRT DEFs gives 16-active 511.9 µm edge-weighted /
521.6 µm equal-workload mean Euclidean centroid distance, versus 17-active
535.2 / 544.3 µm. This physical-centroid lower bound favors 16-active even
though the compiler hop/track proxy favors 17-active; neither is routed wire
length or STA. The reusable artifacts are
[`named_locality_16active.json`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/named_locality_16active.json),
[`named_locality_17active.json`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/named_locality_17active.json),
and [`workload_weighted_placed_locality.json`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/workload_weighted_placed_locality.json).

An obstruction-aware nonuniform row/column coordinate search (`3015680`)
improved the best 16-active utilization to 1.14 cell / 0.57 outside and found
1.14 cell / 0.98 outside for 17-active. Both still fail the 0.85 limits, so
the current 3x6 assignment/geometry cannot yet receive hard fences. Do not
launch a fenced PNR until a stronger region/function assignment passes the
same saved-ODB capacity test.

Saved pre-GPL ODB preflights of both 3x6 mixes reject the current
row-major-inclusive fences. The first estimate overcharged outside logic for
empty boxes. Seed-source diagnostics then found high-fanout shared
configuration-data nets aliased under `cells[0]`; these incorrectly pulled
thousands of unrelated latch pins into cell 0. Excluding those high-fanout
aliases reduced cell-0 assigned area from 126,157/127,757 µm² to
86,850/73,187 µm² for 16/17-active. The corrected preflight `3015630` improves
capacity estimates but still fails: 16-active best cell/outside utilization
is 1.21/0.49; 17-active is 1.20/1.10. The later coordinate search `3015680`
improves these to 1.14/0.57 and 1.14/0.98 respectively, still over the 0.85
cell/outside limits. This is a classifier improvement and a better geometry
search, not a feasible placement. See
[`region_preflight_manifest.json`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/region_preflight_manifest.json)
and the seed-source / fanout-filtered / area-search logs in the experiment
archive. No fenced PNR is justified until region assignment or placement
guidance changes enough to pass a saved-ODB capacity screen.

Follow-up corrected another ownership error: the classifier had assigned every
top-level `store.byte_[0..35]` latch to cell 0 by treating the byte index as a
PE-configuration address. On exact saved ODBs, word-network config now follows
the CRC/word-port cell and shared window-wire config remains global. Preflight
`3015739` lowered 16-active's best sampled cell utilization from 1.14 to 1.01,
with outside utilization 0.86; 17-active is 1.05/1.05. Deterministic
multi-start geometry search `3015742` did not improve those limits (best
16-active 1.01/0.88; 17-active 1.05/1.05). Both still fail the 0.85 limits.
The classifier is more accurate, but this region geometry/function assignment
is not feasible; no hard-fenced PNR is justified by these results. Current
code, settings, ODB hashes, and run/log hashes are recorded in the region
preflight manifest and combined follow-up log.

## Candidate-4 CI evidence

## Generic resource realization gap

The compiler-only 3x6 screens do not yet correspond to a buildable candidate
in the active project RTL. The active `src/mesh.v` remains a fixed 3x5 map.
The candidate-4-native 3x6 source has a fixed kind map and did not support
switch-only cells. An isolated copy of that source now carries compile-time
resource-kind masks and a `NONE`/switch-only branch; it is archived by the
17-active experiment's `apply_candidate.py` and its generated
`resource_mix_manifest.json` under
[`candidate4_3x6_resource_mix_screen_20261204`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/).
This is generic composition only: no I3C-specific state, datapath, or pin
behavior was added. Synthesis job `3014360` is measuring the isolated variant;
until it passes hierarchy/consistency checks, configuration-store accounting,
top-level pin tests, and area review, treat it as a prototype rather than
verified RTL. The candidate-native 3x6 ABI already uses a 5-bit parameter-cell
index and 11-bit configuration-byte address, so those host widths need not be
expanded for 18 cells. Physical area, placement locality, and signoff remain
unmeasured for this mix. Do not treat the scratch prototype as verified
project RTL or promote it based on compiler coverage alone.

CI run [47071355054](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47071355054)
passed GDS build, GL test, Tiny Tapeout precheck, and viewer on commit
`af6874985e6310f33f6f528d496ac45b1e701261`. Its GDS SHA-256 is
`e9c1dc10bd602dc2585f5b211eda3be13f272fc38dc82c881d24d8696becd276`, which
differs from local P10's GDS hash above. The CI configuration does not set
`CTS_SINK_CLUSTERING_SIZE`, disables the PDN violation gate and Magic DRC, and
has illegal-overlap errors disabled; CI therefore is not the matched P10
signoff run. The gate-level result contains only the compiled-program
regression, whose `GL_PROGRAMS` exclude experimental `i3c_sdr_target`. The
precheck XML has zero KLayout DRC items and the result page marks DRC passed,
but the log says `PreCheck DRC enabled: false`; treat the report as useful
evidence, not an enforced zero-exception gate. Exact GDS, reports, metrics,
configuration, and artifact hashes are archived in
[`candidate4_ci_47071355054`](experiments/physical_repair/candidate4_ci_47071355054/).

P10's exact-source replay remains the closure control (job `3013299`). A
same-RTL physical-flow repair trial, job `3013724`, completed after P10's
Anneal0-LR comparison and actual-GDS extraction. It adds
generic `repair_design` after antenna-diode insertion to address the confirmed
post-diode fanout violation. It does not change the resource mix, placement,
or any protocol behavior; it reduced but did not close the physical issues.
The final GDS has 3 antenna nets/pins, 1 max-fanout violation, and 22 Magic
illegal overlaps; Magic DRC was skipped and IR is unqualified. See the [trial
record](experiments/physical_repair/p10_postant_fanout_repair_20261203/README.md).

The 3x6 expansion experiments are archived and crossed out as candidate
choices. Continue convergence within the 3x5 spatial architecture; do not
advance or reopen a 3x6 candidate. P10 remains the exact physical baseline
under repair, despite its current hard-gate failures. Placement-region
enforcement is a controlled physical trial on the same P10 resource map, not
a competing architecture. The previous hard-region run passed global
placement but failed detailed placement with DPL-0017; region sizing/assignment
must be repaired and measured before claiming physical locality. Keep all
historical 3x6 results as rejected tradeoff evidence.

## Hard feasibility gates

A candidate is infeasible until all of these are demonstrated on the same
source, configuration, PDK/rule deck, and final GDS hash:

1. Every required workload maps and passes its required protocol behavior at
   top-level pins; required gate-level pin tests also pass. Compiler mapping
   alone does not prove protocol support. The prior 3x5 `sh4tc5_win` image
   test was invalid for the current RTL map: its generated image predates the
   current 4-logic/4-timer RTL and was compiled for a different resource
   contract. Re-running the top-level pin test with the matched
   `mesh_3x5_sh4tc4lg4_win` image passes all four I3C cases: full ENTDAA,
   assigned-address private write/read, repeated-START read, and NACK of an
   unrelated address, at 625 kHz. This is static 4L/4T RTL pin evidence only.
   The P10 generic logic/timer flex-PE prototype passes three of those four
   I3C cases, but the unrelated-address NACK incorrectly receives an ACK; it
   is not behaviorally equivalent and is not promotable. The 4L/4T
   resource mix fails the existing named mapping screen for `spi`,
   `usb_device`, and `usb_device_in`; it is not a viable all-workload
   candidate. The fresh exact-P10 compiler screen maps 29/30 named workloads;
   I3C is its sole named resource failure (four logic blocks required versus
   three available). Gate-level I3C behavior is unverified. See the workload
   contract draft and [matched I3C pin result](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/i3c_pin_result.md)
   for exact hashes and invocation.
2. Standard-cell and macro area fit the actual project die/tile budget with
   declared margin. Do not infer area headroom from a larger tile declaration
   or a synthesis-only estimate.
3. All required timing corners meet the declared clock and IO constraints;
   routed setup/hold, slew, capacitance, and fanout checks have zero violations.
4. Detailed-route DRC, applicable KLayout/foundry DRC, LVS, antenna, PDN/IR,
   illegal overlap, and Magic/IP checks are enabled and have zero unresolved
   findings. A disabled check, macro-localized finding, or unapproved waiver
   is not a pass.
5. Required electrical, ESD, latch-up, and pad checks have reports and pass.
6. The exact GDS delivered for submission matches the GDS hash covered by the
   complete signoff package.

The project clock target is 50 MHz (20 ns). Use limits from the actual flow,
platform, and submission contract for all other thresholds; this plan does not
invent numeric acceptance limits.

The checked-in pin-test default still names `mesh_3x5_sh4tc5_win`, and the
existing generated image directory contains that older contract. The current
RTL is 4L/4T. Before using the default regression as candidate evidence, the
test invocation and compiled-image manifest must be switched together to the
exact selected contract; the matched I3C run above did this explicitly with
`CHIP_CONTRACT=mesh_3x5_sh4tc4lg4_win` and a separately hashed image.
The automatic local pre-commit regression was interrupted after 616 seconds
once Ethernet RX/TX failures confirmed the stale-image mismatch; it did not
complete and is not a full-suite result. The I3C matched-contract pin run is a
separate targeted result.

## Pareto scorecard after feasibility

For each feasible candidate, report these independently, on the same workload
manifest and physical flow:

| Axis | Measurement |
|---|---|
| Required capability | Per-workload pass/fail at compiler, RTL pin, and GL pin levels |
| Flexibility | Required workload coverage and protocol-neutral concurrency, with resource refusal reasons |
| Area | Final standard-cell area, macro area, and margin to the actual die limit |
| Timing | Setup/hold slack and violation counts at every required corner |
| Routing | GRT overflow by layer, routed wire/vias, detailed-route DRC, and congestion hot spots |
| Physical closure | Antenna, fanout, slew/cap, PDN, overlap, Magic, LVS, and external signoff findings |
| Locality | Workload-weighted PE-to-PE hop length, region-crossing traffic, critical-path distance, and routed wire |
| Uniformity | Region occupancy/capacity balance, repeated geometry/pitch, and exceptions to the regular pattern |
| Stream/SRAM service | Throughput, loss, latency, grants, waits, and conflicts under required host-service schedules |

Hard feasibility is a gate, not a compensable score. Among feasible candidates,
retain the nondominated Pareto set; select one only after stating which
tradeoffs matter for the frozen product workload. If one candidate is no worse
on every axis and better on at least one, it dominates the other.

## Region-aware architecture search

Treat physical regions as part of each architecture candidate, not as a later
floorplanning annotation. For every candidate:

1. Define a regular region grid, legal function/resource types per region,
   region capacity, memory/pad/stream anchors, and uniform block pitch.
2. Let the compiler jointly select resource functions and their positions.
   Preserve protocol-agnostic primitives; protocol behavior comes from
   composition, configuration, and compiler routing.
3. Weight communication edges from the frozen workload manifest. Record
   same-region traffic, adjacent-region traffic, long/global traffic, and
   critical-path routes. Include a locality term without allowing it to hide
   mapping, area, timing, or physical failures.
4. Compare current candidate-4 ordering with Anneal0-LR and any new placement
   using identical resources, workloads, seeds, constraints, and route flow.
   First use compiler/geometry screens to eliminate poor arrangements; only
   promote repeatable wins to RTL and full PNR.
5. Preserve regularity as a measured objective: prefer repeated region geometry
   and balanced occupancy, and count exceptions required by CRC links, pins,
   SRAM, or timing.

P10's existing unconstrained placement is the physical control. The current
hard-fence classifier/geometry is rejected: the saved-ODB preflight fails, and
`MESH_REGION_MAX_FANOUT` values 8 through 256 all retain 1.11 cell utilization
and 0.91–0.96 outside utilization against the 0.85 limits. OpenDB exposes only
inclusive and exclusive region types, so a soft-region setting is not
available through this flow API. Do not rerun these fences or call the
unconstrained control locality-aware. The next locality method must use a
compiler-derived grouping or a measured placement-attractor approach, preserve
channel access, and pass saved-ODB capacity/assignment checks before PNR.

Locality instrumentation is also required. In the P10 replay, standard-cell
and net names in OpenDB are autogenerated (for example `_26794_` and
`_00000_`) from the first floorplan checkpoint onward; probes of stages 13, 31,
41, and 46 found no `cells[n]` instance names. Therefore the retained ODB alone
cannot associate placed cells with PE/module islands, and the compiler-center
distance remains a proxy. Before claiming a physical-locality win, emit or
preserve a source-to-placed-cell map and report each PE island's bbox, occupancy,
weighted inter-island nets, and congestion. Use module boundaries as candidate
islands only after validating their connectivity, following the useful layout
reading lesson from [Jane Street's ASIC puzzle results](https://blog.janestreet.com/asic-puzzle-results/).

That Jane Street result is a method for *finding and validating* functional
islands in a layout; it does not prescribe placement-region geometry or a
jigsaw optimizer. Applied here, first derive ownership from preserved
hierarchy/source IDs and netlist connectivity, then cross-check each PE island
against its compiler resource assignment and SRAM/pad/stream interfaces. For
each valid island, measure placed standard-cell area, aspect ratio, interface
pins, and workload-weighted communication to the other islands. Set candidate
region rectangles from those measured shapes and anchors, keeping the logical
3x5 PE graph as the connectivity graph while allowing rectangles to vary in
size and position. Score the candidates jointly for region capacity,
edge-weighted distance/crossings, congestion, and geometric regularity.
Placement regions should guide placement only after a saved-ODB trial shows
capacity and channel access; they must leave room for repair, legalization, and
timing-driven movement. A visual island outline alone is not evidence that a
hard fence is feasible.

The current `odb_mesh_regions.py` implementation validates ownership through
cell/config seeds plus bounded-fanout connectivity, but its emitted regions
remain row/column bands. Its variable rectangle screen is inconclusive: 1,000
randomized greedy trials packed at most 12 of 15 islands and found no complete
layout. Therefore no new jigsaw regions are selected from that search. The
next geometry experiment must consume the validated per-island ODB census and
weighted net edges, seed a shape-aware search around macro/pad anchors, and
produce a saved-ODB GPL/DPL capacity preflight before any region-guided PNR.
Compare it against the matched no-region-guidance control; reject it if the
control is better on congestion/timing or if region capacity, channel access,
or repair/legalization fails. Do not convert the rectangles to hard placement
constraints based only on a compiler-distance proxy.

The historical region run (`46019229385`, older RTL/mix) gives a concrete
failure signature: the region step assigned 27,725 of 30,568 movable instances
to cells and selected 20-µm channels. Post-GPL repair then inserted 8,852
buffers and reported 272 slew, 1,297 fanout, and 2,598 long-wire findings;
detailed placement failed on NAND2 `_35217_`, whose inputs came from
`fabric.fabric.cl[5].l_r[0]` and `store.by[728]` (configuration cell 11 under
the old 512-bit/cell scheme). This points to cross-region connectivity and
repair-buffer/channel pressure as a likely contributor, but does not prove
that cause. P10 job `3012966` instead failed earlier at global placement. Its archived result is in [`p10_regions_3012966`](experiments/physical_repair/p10_regions_3012966/); no route or locality measurement exists. The follow-up preflight now accounts for the global `GPL_BLOCKAGES` charge and rejects the current hard-region geometry; change compiler placement demand or region geometry before another hard-region physical trial.

### Terminal controlled region trial

P10 source/config manifest hashes were checked against the archived input
before launching Slurm job `3012966`. The trial is in
[`p10_regions_3012966`](experiments/physical_repair/p10_regions_3012966/);
only `MESH_REGIONS` changed from false to true. It terminated at GPL-0301 after 00:01:29, before route. `mesh_cell_6` had 38,395.6 µm² region area, 22,716.3 µm² GPL fixed-area charge, 29,603.9 µm² movable area, and 188.809% GPL utilization. GeneratePDN also reported PSM-0069 VPWR/VGND connectivity failures, including unconnected SRAM VDD pins. The raw log and hash are recorded in the experiment manifest. The 98,838.5 µm² macro area is a separate quantity. The corrected estimator receives the configured `GPL_BLOCKAGES` and was run in OpenROAD's Python environment against the saved pre-region ODB. It reconstructed all 15 P10 cell assignments, measured 22,398 µm² core-clipped blockage charge, and rejected the current rectangular grid at preflight: best cell utilization 1.11/0.85 and outside utilization 0.95/0.85. This is a geometry screen, not a physical-flow result. Change compiler placement demand or region geometry before considering another hard-fence PNR run. The historical region
trial failed at detailed placement (DPL-0017), so successful global placement
alone is not its acceptance gate.

### PDN report interpretation to resolve

P10's archived final log records 834 PSM findings, including unconnected
Metal4 shapes and SRAM supply pins. The count is emitted inside
`OpenROAD.GeneratePDN`, before `Project.ExtendPowerStripes`. A direct
`check_power_grid` on the P10-derived saved stage-22 ODB after stripe extension
reports all VPWR and VGND shapes connected; see
[`p10_regions_3012966`](experiments/physical_repair/p10_regions_3012966/).
This confirms that the 834 pre-extension findings do not describe the
post-extension grid at that checkpoint. In replay `3013299`, the routed-stage
IR report also says all VPWR/VGND shapes are connected, but it warns that
`VSRC_LOC_FILES` was
not supplied to `OpenROAD.IRDropReport`; its IR-drop number is not reliable
signoff evidence. The log names `cfg_rn` at 2,092 terminals as a large fanout
net. In live P10 replay `3013299`, the stage-51 nominal-corner `checks.rpt`
identifies a separate post-CTS max-fanout violation: buffer `fanout4062/X`,
fanout 10 against limit 8. I queried the exact ODB used by that STA checkpoint:
`net4062` feeds two antenna-diode pins and eight staged configuration-latch D
pins (PE cells 1, 2, and 7 plus three host-store bytes), matching the reported
fanout of 10. Stage-63 post-route STA reconfirms this endpoint at all three
corners: one max-fanout violation (10 against 8); setup, hold, slew, and
capacitance violation counts are zero at every corner. It is on generic
configuration-data distribution, not an I3C-specific path. Evaluate any
repair as a generic configuration-tree or placement/locality change in a
matched physical run.
The queried terminal list and reproducible ODB Tcl are archived in
[`fanout_endpoint.md`](experiments/physical_repair/p10_final_odb_replay_3013299/fanout_endpoint.md).

The PDN plugin now runs `check_power_grid` on the ODB saved by
`Project.ExtendPowerStripes` and fails the flow on any configured rail
connectivity error. `ERROR_ON_PDN_VIOLATIONS` is enabled again; only after that
check passes does the step replace GeneratePDN's pre-extension violation
metric with zero, leaving the original warnings/reports intact. Its helper was
exercised against the retained P10 pre-extension and post-extension ODBs: the
pre-extension case failed on both VPWR and VGND; the post-extension case
passed both. Source-matched P10 full replay `3013299` has now exercised the
integrated gate: its `Project.ExtendPowerStripes` checkpoint reports
PSM-0040 for both nets, and the flow has continued past the PDN checker into
post-CTS work. The ODB and check-log hashes are archived in
[`p10_final_odb_replay_3013299`](experiments/physical_repair/p10_final_odb_replay_3013299/).
The replay completed detailed route with zero final route DRC errors and no
critical disconnected pins. It reports 2,079,744 µm routed wirelength and
290,571 vias. Global-route overflow remains 28 units (Metal2 5, Metal3 18,
Metal4 5), so congestion is still a recorded limitation even though detailed
routing completed. Post-route STA has positive setup and hold slack at all
corners (slow setup is +0.6063 ns); there is still one fanout violation at
`fanout4062/X` (10 against 8) at each corner. The post-route antenna check
also reports one violation: `net426` to the SRAM pin delay FF D pin, Metal3
cumulative ratio 422.32 against 200. These are unresolved hard-gate failures.
IR-drop values are not signoff-valid because `VSRC_LOC_FILES` is missing.
At global route, OpenROAD reports 8,951 timing-repair buffers occupying
104,896 µm², about 19.2% of the 545,900 µm² standard-cell area. This is a
measured area cost of the current repaired netlist; it does not prove that all
of those cells can be removed. It makes configuration-tree fanout and
placement locality material targets for generic optimization, alongside
resource-mix area.

Job `3013299` completed exit 0. Its enabled, full KLayout DRC step reports
zero items on KLayout-streamout GDS SHA-256
`d3e9eba412a06bd332348a0e6644489c5e4816a6d6528f975d7125b5764fb269`; the
machine-readable result and rule database are archived in the replay record.
This closes that configured KLayout check for that exact GDS only.
`Magic.DRC` was explicitly disabled (`RUN_MAGIC_DRC=false`), and the flow
reports 22 Magic illegal overlaps with the fatal gate disabled. The route
fanout, antenna, and global-route congestion findings above remain open; the
IR-drop report lacks source locations. The exact GDS hashes and checkpoint
metrics are in [`post_route_checkpoint.json`](experiments/physical_repair/p10_final_odb_replay_3013299/post_route_checkpoint.json).

The actual-GDS extraction sequence had two setup failures (`3013656` missing
the project plugin on `PYTHONPATH`; `3013804` invalid empty Tcl regex). The
corrected retry `3013938` completed extraction and reported 27 illegal-overlap findings (23 well-layer and 4 routing-layer), plus six
separate missing-terminal extraction reports; feedback is archived with the extraction experiment. A standalone full-rule Magic DRC scan on this exact KLayout-streamout GDS
completed as job `3013847`: all 116,190 marker centers classify within SRAM
boxes (58,097 bank 0, 58,093 bank 1; zero outside/ambiguous), with +5
N-well-spacing and +9 contact-overlap markers versus two standalone macro
reports. This is localization, not clean DRC. The generic post-antenna repair
trial (`3013724`) completed with zero detailed-route DRC, KLayout DRC, and LVS
errors, but 3 antenna nets/pins, 1 max-fanout violation, and 22 Magic illegal
overlaps remain. Magic DRC was skipped and the reported IR is unqualified
because `VSRC_LOC_FILES` is unset. The first matched 17-active PNR attempt
(`3014608`) failed before starting because its staging destination lacked
`src/config.json`; it produced no physical result. The staging check was
corrected and retry `3014922` is running. Compiler named-workload locality
metrics are being collected in job `3014925`. Neither candidate has a complete
zero-exception signoff result.

The existing fixed-region-center Manhattan screen is a heuristic, not physical
evidence. Promotion requires mapped placements plus routed timing, congestion,
and signoff evidence.

## Frozen engineering workload floor; product operating envelope remains open

For candidate comparisons, preserve all 30 named standalone workloads and use
the four current top-level I3C SDR pin sequences at 625 kHz as the minimum I3C
floor. This follows the project direction to retain existing workloads and
add protocol-agnostic fabric flexibility; it is not a claim of complete I3C
standard coverage. Hardware additions remain generic. The 34-row concurrent
screen and 1,000 generated programs are separate flexibility/stress evidence,
not additional required product workloads. The contract and exact I3C floor
are recorded in
[`WORKLOAD_CONTRACT_V0.md`](WORKLOAD_CONTRACT_V0.md).

The following product-level operating limits are still missing and must not
be inferred from test points: required combinations/concurrency duration and
priority/preemption behavior; line rate, clock mode, payload length, burst
duration and acceptable loss; host polling/service schedule and simultaneous
RX/TX expectations; SRAM throughput/latency requirements; acceptable area,
timing, and routing margins beyond the fixed die/core limit.

For the existing 1,030-case generated screen, candidate 4 maps 379 and leaves
**651 resource failures** (`1,030 - 379`; prior mentions of 641 are incorrect).
Failure categories overlap: timer/counter shortage appears in 601 failures,
IO-driver shortage in 216, shifter shortage in 119, and logic shortage in 58.
The exclusive combinations are 374 timer/counter-only, 158 timer/counter plus
IO, 50 shifter-only, 11 shifter plus timer/counter, and 58 exceeding all four
axes. These are compiler capacity failures, not 651 distinct protocols or
routing failures. The best coverage screen in the older 3x6 ABI-compatible
compiler study maps 911/1,030 at an estimated +14.96% standard-cell area, but
it is not a candidate-4-native physical result and cannot be promoted on that
evidence. Source and per-program details:
[`RESOURCE_AND_SERVICE_STUDY.md`](../../protocol-emulator-compiler/experiments/arch_study/RESOURCE_AND_SERVICE_STUDY.md)
and `resource_failure_classification.json` in the same compiler experiment.

The named comparison floor is frozen, but compiler coverage is not pin
behavior or physical proof. The current evidence shows zero SRAM wait/conflict
cycles; do not change SRAM bandwidth without a required workload that
demonstrates contention.

### Engineering workload contract v0 (frozen comparison floor)

The contract is [`WORKLOAD_CONTRACT_V0.md`](WORKLOAD_CONTRACT_V0.md).
It separates 30 named standalone images (required comparison baseline), four
synthetic concurrency mixes (flexibility score), and 1,000 generated cases
(held-out stress score). It keeps I3C generic-only and sets the four current
SDR sequences as the minimum I3C pin floor. Matched Verilator top-level pin
testing of the current 4-logic/4-timer RTL and compiler contract passes all four I3C
sequences at 625 kHz. The earlier 5/8-then-NACK result came from a stale
`sh4tc5` image against the different current resource map and is withdrawn.
The passing 4L/4T mix still fails the named mapping screen for SPI and two USB
device programs, and gate-level I3C behavior is not verified. I3C support is
therefore demonstrated for one RTL-only resource profile, not established for
the selected product fabric. The P10 role-switch prototype is an additional
failed behavior point: it maps I3C through the 4L/4T profile but fails the
unrelated-address NACK at the pins. A fresh matched compiler screen on the exact
physical P10 3L/5T/4-shifter kind map maps 32/34 (29/30 named workloads, 3/4
concurrency stress designs); its misses are I3C (4 logic required, 3
available) and the six-timer concurrency case. The 4L/4T alternative maps
30/34 (27/30 named workloads, 3/4 concurrency designs); it maps I3C but loses
SPI and two USB device programs to timer capacity. This is an explicit
compiler Pareto trade, not proof of a selected candidate. The old RTL-only
trace showing the generic TX start trigger deasserted with words queued was
collected on the rejected 3x6 17-active map and is unrelated. SRAM traces show
no waits/conflicts. The exact matched map census and provenance are in
[`matched_workload_screen_20261204.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/matched_workload_screen_20261204.json).
The maps differ only at PE 3 (timer in P10, logic in 4L/4T), and their
per-workload union covers all 30 named programs and 3/4 stress mixes. Treat
this only as an ideal role-switch upper bound. After the P10 physical baseline
closes, a generic per-image timer/logic PE at cell 3 can be prototyped and
measured on the matched synthesis and PNR flow. Its area, timing, routing,
pin behavior, and signoff cost are not known. RTL inspection identifies a
configuration constraint for that prototype: logic LUT fields [312:512]
overlap the timer configuration fields [368:432] in the current 512-bit cell
map ([cell_config.v](../src/cell_config.v), [tile_logic.v](../src/tile_logic.v),
[tile_timer.v](../src/tile_timer.v)). A role-switch PE therefore needs
mode-separated configuration storage or a compiler/RTL remapping, plus a
per-image mode that remains fixed while the program runs. A local-output mux
alone cannot implement the compiler union. Include the extra configuration
state and selection logic in the area/timing trial. Standalone tile synthesis
measured `tile_flex` at 51,065.6454 um2 versus 19,479.5874 um2 for one timer
tile. Matched full-chip synthesis on exact P10 sources measured 410,738.2020
um2 control versus 437,370.2676 um2 with PE 3 flexible (+6.48%); both
hierarchy and `check -assert` passed. This is pre-placement synthesis only: no
candidate area-budget fit, compiler mode-byte handling, behavior, timing,
routing, or signoff is proven. Reproduction, source hashes, and implementation
sketch are in
[`role_switch_area_proxy.md`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/role_switch_area_proxy.md).

Rates, host-service intervals, burst lengths, and loss tolerance remain open
product-level limits. The observed 2.500, 3.125, 3.571, and 4.167 Mbaud test
points are not release limits; the tested 3×5 FIFO case overruns at 4.167
Mbaud. No approved area margin beyond the fixed die/core limit exists yet.
Candidate comparisons use the frozen engineering floor; do not claim a
product maximum until the numeric operating limits are set.

## Execution order

1. Set the numeric operating limits (rates, concurrency, service, loss,
   bandwidth, and margins) and hash the input manifest; the engineering
   workload floor is already frozen.
2. Close the I3C SDR floor using only compiler/configuration use of generic
   fabric resources, and record whether broader I3C-standard behavior is
   required. Do not add I3C-specific RTL. Keep shared cocotb tests gate-level
   safe and use top-level pins for GL checks.
3. Close P10 physical findings and missing electrical/manufacturing checks on
   one exact GDS. If P10 cannot pass, document the violated hard requirement
   before opening a replacement candidate.
4. Run matched corrected-compiler resource/placement search with regions,
   locality, regularity, and the frozen workloads in the objective/scorecard.
5. Promote only a nondominated feasible candidate to full RTL/PNR/signoff;
   archive source hashes, tool versions, reports, scorecard, and rejected
   alternatives.
6. Verify final protocol pins, area, timing, congestion, locality, uniformity,
   and all signoff gates against the exact submitted GDS hash before declaring
   completion.



**Physical repair jobs:** Anneal0-LR `3013545` completed but failed final antenna (3 nets/3 pins), slow-corner setup (65 violations; WNS −3.1366217 ns), and Magic overlap (20 findings) gates; KLayout DRC/LVS passed. P10 post-antenna repair `3013724` completed with 3 antenna nets/pins, 1 fanout violation, and 22 Magic overlaps; KLayout DRC/LVS and routed DRC report zero, but Magic DRC was skipped and IR is unqualified. Candidate 17-active PNR `3014608` failed before PNR at staging; corrected retry `3014922` is in detailed routing after a final GRT checkpoint of 49 overflow units, 3,068,316 µm wire and 329,567 vias. Named-workload placement/locality proxy job `3014925` completed (34/34 mapped; mean 0.647 critical hops, 3.441 routed track wires). No candidate is tapeout-ready.


### Latest convergence checkpoint — 2026-12-04 05:20 UTC

The 17-active matched PNR is terminally failed at Magic DRC (116,192 reported
findings; 24 illegal overlaps). KLayout DRC reports zero and Netgen LVS matches
uniquely with zero mismatch counters. Slow setup is −3.756826 ns WNS /
−92.931290 ns TNS with 70 paths, so the candidate is independently rejected on
timing. The 16-active PNR still has a live Magic DRC process; its completed
route/STA evidence already fails slow setup and antenna.

The general placement/compiler experiment that swaps the CRC/word-port and IO
positions in the 16-active map (`16active_crc12`, job `3015791`) maps 32/34
provisional named workloads and fails USB and USB-device-in. Its mapped-only
compiler proxy is 0.500 mean critical hops and 2.688 mean track wires. It was
not sent to PNR. This is an exploratory placement datapoint, not a candidate.
No I3C-specific RTL was added.

The final 17-active Magic report was subsequently parsed: all 116,192 reported
coordinate records fall into seven rule-name buckets, led by 61,440 `M2.d`
minimum-area records and 51,916 generic layer-overlap records. Cross-checking every rectangle against the exact route DEF and SRAM macro LEF
shows all 116,192 are fully contained in the two SRAM macro bounding boxes
(58,096 per macro; zero outside or crossing). This strongly localizes the Magic
findings to macro interiors, but does not prove macro qualification or waive
them; obtain the PDK/foundry macro signoff basis. The separate 24 illegal
overlaps and slow-setup failure remain independent blockers. See `physical_17active_interim_3014922/`
`magic_drc_rule_inventory.json` and its raw report.


**Magic mode correction:** the 17-active PNR experiment overrode the project
setting and enabled full-GDS Magic (`MAGIC_DRC_USE_GDS=1`). The checked-in
config documents the intended mode as `0` because the IHP SRAM macro is
foundry-hardened; Magic checks its LEF integration view while KLayout checks
physical GDS. Every full-GDS Magic finding was geometrically inside the two
SRAM macro boxes, so those 116,192 records are not evidence of fabric DRC
failures by location; they remain unresolved full-GDS findings until an
authoritative macro qualification/waiver or corrected checker explanation is
recorded. Standalone correct-mode Magic integration check `3015883` is running
on the exact 17-active routed DEF. The 17-active slow-setup failure remains a
hard disqualifier regardless of that result.

A same-multiset compiler placement variant moves CRC/word-port from cell 7 to
cell 11, adjacent to shifter 10. Job `3015901` maps 34/34 named workloads.
Its first-feasible proxy has mean critical hops 0.794 (baseline 16-active
0.706), equal mean track wires 3.882, and lower max track wires 19 (baseline
22). Keep it as a compiler Pareto tradeoff only; no region-capacity or physical
measurement exists. The alternative CRC-to-cell-12 swap maps only 32/34 and is
rejected for USB and USB-device-in. See `named_locality_16active_crc11.json`.

Because the CRC11 placement proxy preserved all 34 named maps while reducing
maximum track-wire use, an exact generic RTL clone was created in scratch by
swapping only CRC cell 7 and IO cell 11. Synthesis job `3015968` is running;
this clone has no protocol-specific RTL. Pin regression and region-capacity
preflight remain prerequisites to any PNR or promotion.

CRC11 exact RTL synthesis `3015968` completed with zero hierarchy/check errors
and area 425,590.0488 µm² (only +38.82 µm² versus baseline 16-active). Its
exact-source `chip_compiled_programs` top-pin regression is running as
`3015971`. Region-capacity screening remains required before physical design.

Canonical Magic SRAM integration check `3015883` (`MAGIC_DRC_USE_GDS=0`) on the
exact 17-active routed DEF reports four real M3.f macro-edge spacing findings;
coordinates and hashes are in `physical_17active_interim_3014922/`. The earlier
116,192 full-GDS Magic count came from an experimental override that inspected
hardened SRAM interiors; it is not the configured integration check. The
17-active candidate remains disqualified on slow-corner setup. Future matched
PNR runners now use canonical LEF/DEF Magic mode. A canonical Magic run on the
16-active exact DEF is job `3016070`.

The final 16-active PNR `3015171` also failed only at the experimental
full-GDS Magic gate: 116,189 SRAM-interior records (58,099/58,090 per macro;
none outside). KLayout DRC is zero and LVS uniquely matches, but 22 extraction
overlaps, 30 slow-setup paths (WNS −1.208250 ns), and two antenna nets/pins
remain. Canonical Magic LEF/DEF check `3016070` completed with two M3.f findings on the original cell-7 CRC DEF; exact report and DEF hash are in `physical_16active_interim_3015171/canonical_magic_3016070/`.

### CRC11 relocation and canonical Magic update (2026-12-04 01:04 EST)

The generic 16-active variant that relocates CRC/word-port from cell 7 to cell
11 passed the exact 30-image `chip_compiled_programs` RTL pin regression:
job `3016066`, `TESTS=1 PASS=1 FAIL=0 SKIP=0`. This is RTL pin evidence only;
no GL regression or physical route exists yet for the relocated variant. The
log and contract are archived in
[`pincheck_crc11_3016066`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/pincheck_crc11_3016066/).

Canonical Magic LEF/DEF check `3016070` completed on the *previous* 16-active
cell-7 CRC routed DEF, not the CRC11 variant. It reports two M3.f integration
spacing violations at `[82.44,80.54,96.86,80.74]` and
`[1653.96,80.54,1686.14,80.74]` µm. The exact report and DEF hash are archived
in [`canonical_magic_3016070`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/physical_16active_interim_3015171/canonical_magic_3016070/).
The original design remains a no-go on slow-corner setup and antenna regardless
of these two added Magic findings.

Region preflight `3016183` failed before measuring region capacity. At the
`Project.MeshRegions` step, `librelane_plugin_mesh_regions.py` attempted to JSON
serialize LibreLane `Decimal` GPL blockage coordinates and raised `TypeError`.
The audited command also exposed missing explicit 3x6 dimensions: the helper's
fallback is 3x5. The plugin now converts blockage coordinates to floats and
passes configured `MESH_ROWS`/`MESH_COLS`; the corrected runner explicitly
sets 3x6. Failed-run log is retained as
[`region_preflight_crc11_invalid_3016183.log`](experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/region_preflight_crc11_invalid_3016183.log).
Two setup attempts failed before measuring geometry: `3016183` hit Decimal JSON serialization and `3016191` used a stale helper. Attempt `3016220` reached capacity analysis but exposed a second model bug: it charged the full 22,398 µm² of SRAM-edge GPL blockage to every cell region, whether or not that region overlapped the blockage. Its 0.97/0.85 result is superseded. The model now computes rectangle-union overlap locally for each region and removes actual GPL blockage area from outside capacity. Logs are archived as `region_preflight_crc11_accounting_3016220.log` and `_detail.log`. Corrected geometry-only preflight `3016233` completed successfully: 16 regions, selected 12.0 µm channels, worst cell utilization 0.67/0.85 and outside utilization 0.67/0.85. Full matched PNR `3016246` is now running with explicit 3×6 dimensions, CRC cell 11, current helper/plugin, canonical Magic mode and enabled PDN checker. The saved geometry report/config/DEF/state and hashes are archived in `region_preflight_crc11_3016233/`.

## Latest experiment correction (2026-12-04)

The CRC11 16-active candidate's initial capacity preflight (`3016233`, 0.67
utilization) is invalid. Exact matched PNR `3016246` rejected cell 0 during GPL
at 103.233%: 39,137.174 um2 movable plus 22,716.288 um2 fixed-area accounting
in a 60,627.922 um2 region. The capacity helper had not modeled GPL's fixed
area term, which includes placement blockages. The preflight and PNR scripts
now insert region estimation after `Odb.ApplyDEFTemplate`. Correctly staged
preflight `3016326` still rejects the current geometry: estimated cell-region
utilization 1.06 and outside utilization 0.89, over the 0.85 planning limits.
The ODB reports no fixed standard-cell instances, and the helper created no
regions. Change the cell assignment/geometry before another fenced PNR.
Separately, synthesized-netlist GL run `3016293`
failed because host status pins contained unknown values; CRC11 has only the
30-image RTL pin pass as positive functional evidence. No candidate has
complete signoff, and no I3C-specific or I3C-hardened RTL is authorized.

**Owner steering reaffirmed (2026-12-04):** tapeout feasibility takes priority
over flexibility. The generic 3x6 implementation remains crossed out as stated
in the candidate matrix above; the 3x6 row-flex experiments are diagnostic and
were stopped before completing PNR. Resume the search on the 3x5 spatial
architecture and maximize flexibility only among candidates that satisfy the
physical/signoff feasibility gates and area limit. Placement regions should
guide global-placement locality without blocking post-GPL repair or detailed
placement; measure resulting locality and delay from the released final DEF and
routed paths.

## 3x5 current generic-map candidate (screening; PNR in progress)

After reaffirming that 3x6 remains crossed out, the current worktree's 3x5
resource map was screened with row-flexible placement regions. The map contains
4 shifters, 5 timer/counters, 2 IO, 3 logic and the CRC/word port at cell 6.
Current generic compare-capture and two-entry receive holding are protocol
agnostic. Exact source hashes and capacity evidence are archived in
[`candidate4_3x5_current_preflight_20261204`](experiments/physical_repair/candidate4_3x5_current_preflight_20261204/).

The first jigsaw-related screen kept the current region boxes fixed and
permuted logical PE groups among them. Across 719 sampled capacity-feasible
assignments, the identity assignment gave the shortest structural mesh-edge
distance (mean/P95 315.9/402.8 um, utilization CV 0.0568). The most balanced
sampled assignment reduced utilization CV 8.8% to 0.0518, but increased mean
and P95 distance by 88% and 232% (594.7/1,337.2 um); maximum estimated region
utilization stayed at 0.789. The sampled Pareto set and assignments are in
[`jigsaw_assignment_screen.json`](experiments/physical_repair/candidate4_3x5_current_preflight_20261204/jigsaw_assignment_screen.json).
This rejects simple group-to-box permutation as a clear win; it does not
reject variable-shape packing, which this screen did not attempt.

**Variable-shape attempt:** `candidate4_3x5_current_preflight_20261204/jigsaw_shape/`
now contains a randomized rectangle-packing screen using the exact PE area
census, SRAM/placement keepouts, GPL fixed-area charges, and 26 um region
channels. Across 1,000 attempts it found zero complete layouts; the best trial
packed 12 of 15 regions. This is inconclusive, not a packing infeasibility
proof. The current row-flex boxes occupy 992,909 um2; the
estimated minimum from PE demand plus per-region GPL charge is 848,096 um2,
while the outside-logic utilization gate allows at most 1,008,458 um2 of
boxes. This leaves only about 15,550 um2 of footprint headroom above the
existing boxes, before routed congestion is considered. A stronger optimizer
is needed before deciding whether variable shapes help; this screen has no
physical-flow evidence.

**Jane Street layout lesson:** the [ASIC puzzle results](https://blog.janestreet.com/asic-puzzle-results/)
describe functional RTL modules appearing as visually distinct layout islands;
a [featured solver's writeup](https://hackmd.io/@sanrav2016/fh9_eHBIQ_upRtm6F9S4wA)
shows how the warm-up islands were identified as shift registers, an adder,
and a comparator. That supports making each PE a traceable placement island and
checking that its cell membership matches RTL hierarchy and connectivity.
The post is a reverse-engineering writeup, not a floorplanning algorithm, so
its decorative region shapes are not a geometry recipe. For this fabric, the
adaptation is an auditable 3x5 map: PE-sized regions around SRAM anchors,
with area and keepout capacity gates, structural-neighbor locality, and
regularity measured together. The current fixed-box permutation and first
variable-shape packer do not yet meet that method: no successful jigsaw
candidate exists, and the packer does not optimize PE graph locality. A
stronger area-and-adjacency optimizer followed by matched GPL/PNR is required
before making a jigsaw geometry decision.

**Geometry-search boundary:** the current row-flex regions are size-aware, but
they are not a free-form jigsaw placement. Synthesis area demand selects row
heights and row-specific PE widths, while region IDs remain in logical 3x5
order and boxes remain a row-band partition. There is no arbitrary rectangle
packing, PE-position permutation, or workload-weighted graph placement in this
run. The current area spread makes that worth testing: PE 6 is 50,282 um2 and
PE 8 is 6,031 um2 (8.34x), but their row-flex region box areas are 96,370 and
31,329 um2 (3.08x). The shared fixed/global-blockage charge and band geometry
compress the box-size ratio. A separate jigsaw candidate should keep the same
15 logical PE functions and 3x5 RTL fabric, but search PE-group-to-rectangle
placement using
synthesized area, SRAM/keepout geometry, routing channels, and frozen-workload
communication weights. Apply its regions only through GPL; then measure final
density uniformity and routed locality/delay against this row-flex baseline on
the same flow. Do not promote it unless it also passes all hard physical gates.
The current run and source map remain the baseline while that experiment is
prepared.

The exact-source row-flex screen `3016455` selects 26 um channels, estimates
0.79 worst-cell / 0.71 outside utilization under 0.85 limits, and assigns all
15 active regions. Geometry regularity proxies from those boxes: width CV 0.262,
height CV 0.057, region-area CV 0.273; row-specific interior partition lines
have mean 60.6 um and maximum 81.5 um standard deviation across rows. The
stage-41 DPL DEF centroid analysis finds all 15 cells and 22 adjacent pairs:
mean/median/P95/max/population-SD logical-neighbor distance is
294.20/288.19/451.41/552.63/91.59 um, versus
409.84/354.01/838.52/861.33/227.67 um in matched P10 DPL. P95 is nearest-rank
over the 22 adjacent pairs. This combines the current
resource map and GPL region guidance; it does not isolate region effects or
measure routed path length. A bitstream-decoding follow-up applies the actual
programmed inter-PE sink links from all 30 compiled named standalone images to
the same DPL centroids: 372 links across 29 workloads with links yield a
link-weighted mean Euclidean distance of 420.26 um for the current placement
versus 494.52 um for P10 (15.0% lower). Equal-workload averaging of each
workload's link-weighted mean gives 354.96 versus 476.04 um (25.4% lower).
These are static configured-link counts, not runtime activity; the four
exploratory concurrency images are absent, and this remains a centroid proxy,
not routed wire length or timing. The decoder and per-workload evidence are in
`weight_pe_locality.py` and `workload_weighted_pe_locality.json` in the
experiment archive. Equal-area 3x5 core-grid standard-cell density CV is
0.2840 versus P10 at 0.2232 (27.2% higher), while mean density is 0.4062
versus 0.3834. This flags a physical uniformity tradeoff: tighter PE
centroids but less-even equal-area cell density.
Following the Jane Street island-identification lesson, a source-hierarchy
parser now measures each PE group's placed standard-cell bbox on the same
DEFs. Mean bbox aspect ratio is 1.60 versus P10's 2.57, bbox-area coefficient
of variation is 0.655 versus 1.139, and mean PE-area/bbox-area is 0.099 versus
0.059. The groups are more compact in the current GPL-guided placement, while
equal-area core density remains less uniform. These bboxes describe the span
of each source group; they are not routed-net boundaries and do not prove
traffic locality or timing. The parser, DEF/LEF hashes, and JSON results are archived in
[`candidate4_3x5_current_preflight_20261204`](experiments/physical_repair/candidate4_3x5_current_preflight_20261204/).
Matched Yosys area is 428,167.8576 um2 with SRAM blackboxed, essentially the
P10 428,168 um2 synthesis baseline. Full PNR `3016463` uses GPL-only regions,
canonical project-mode Magic, and PDN checking. Its captured config has
`ERROR_ON_ILLEGAL_OVERLAPS=0`, so it cannot establish zero-exception signoff;
an explicit overlap check or enabled rerun would be required for any candidate
that otherwise passes.
The stage-44
post-CTS checkpoint reports slow-corner setup WNS −14.761 ns with 882 setup
violations, hold WNS −4.180 ns with 2,052 hold violations, and 1,367
max-fanout violations. These slow-corner figures exactly match P10's stage-44
checkpoint, while current stdcell area is 4.6% higher, timing-repair-buffer
area 23.0% higher, and estimated wirelength 78.1% higher. This is an
intermediate result, not final routed timing; the matched P10 checkpoint is
preserved beside the current stage state in the experiment archive.
Slurm job `3016463` completed global routing and reached stage 48,
post-GRT repair, then was cancelled after the GRT evidence was captured to
release the matched no-region control. Global routing finished with
congestion after repeated clock-related NDR relaxations: 74,431 total overflow
units (Metal2 635, Metal3 73,543, Metal4 253), 5,028,948 um wirelength, and
376,346 vias. This is a severe physical failure against the zero-overflow
objective; the candidate cannot be selected. Detailed routing and final
signoff checks did not run. The captured config
has `MESH_REGIONS_GPL_ONLY=true`: the inclusive per-PE boxes guide global
placement only and are removed before repair/DPL, so they do not constrain
detailed placement or final routing. The region scheme is therefore GPL
locality guidance, not a final hard fence. Matched no-region control job
`3016831` passed synthesis, GPL, and GRT after dependency `afterany:3016463` was
satisfied; it is continuing through post-GRT repair. It reuses the exact 3x5
RTL and physical configuration.
The control plugin retains the same GPL blockage removal/restoration lifecycle
but skips creating PE boxes; its only effective config change is
`MESH_REGION_GUIDANCE: true -> false`. This isolates GPL PE-region guidance
effects on congestion and locality; it is diagnostic only and inherits the
disabled illegal-overlap gate. Script and source/config hashes are archived in
[`candidate4_3x5_no_regions_control_20261204`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/).
The matched GRT comparison is now available: no-region guidance has 28 total
overflow units (M2 5, M3 18, M4 5), 2,767,629 um wirelength, and 284,065 vias,
versus 74,431 overflow, 5,028,948 um, and 376,346 vias with PE regions. The
current regions add 74,403 overflow units, 81.7% wirelength, and 32.5% vias;
the full layer-by-layer data and log hashes are in `grt_comparison.json`.
This is strong evidence that the current GPL PE-region geometry causes a
severe routability regression. It rejects that region scheme; it does not
promote the no-region run. The no-region control completed streamout but
failed its deferred Magic DRC checker. Its exact GDS SHA-256 is
`b60ef6e735bd3dd53ac83847969c54c4eecb58dc89caf9fe5b69f3f2f30d8a22`.
It has detailed-route DRC 0, KLayout DRC 0 and LVS 0, but Magic DRC reports four
M3.f spacing errors, antenna reports three violating nets/pins, max fanout has
one violation (fanout 13 vs limit 8), GRT retains 28 overflow units, and Magic
reports 22 illegal overlaps with the overlap gate disabled. The initial
GeneratePDN snapshot reports disconnected VPWR/VGND shapes before
`Project.ExtendPowerStripes`; that step's post-extension OpenROAD check reports
all VPWR/VGND shapes connected and records zero power-grid violations with the
PDN gate enabled. Treat PDN connectivity as passing for this run, while keeping
the pre-extension warnings in its history. Slow setup slack is +0.781 ns and fast hold
slack +0.255 ns, with zero setup/hold, slew, and capacitance violations. IR
drop is unqualified because `VSRC_LOC_FILES` is unset. Exact metrics, report
hashes, and the summary are archived in
[`signoff_summary.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/signoff_summary.json).
The three antenna nets are `fabric.memory.bank1.ram.pin.in[18].ff.d`,
`net401`, and `net11299`; only the first is directly identified as a bank-1
SRAM input by its report endpoint. The fanout-13 violation is on buffer
`fanout4157/X` driving config-data net `net4157`: the final DEF lists five
config-latch D sinks across cells 2 and 14, six antenna-diode inputs, and two
buffer inputs. The diode load is part of the same net, so antenna repair and
fanout repair must be evaluated together before RTL changes. The underlying
signal feeds stored-byte configuration latches; this is not an I3C-specific
path. The four Magic M3.f markers now match exact final-DEF M3 routes from
SRAM BIST inputs to tie-low cells: bank 0 `A_BIST_EN` (net5173, 21.80 µm),
bank 0 `A_BIST_ADDR[4]` (net5150, 14.62 µm), bank 1 `A_BIST_WEN` (net5207,
21.92 µm), and bank 1 `A_BIST_ADDR[4]` (net5181, 32.38 µm). Their GDS shapes
sit at y=80.54–80.74 µm immediately below the macro edge. These are top-level
constant-low routes, so the targeted trial places only those tie cells near
the SRAM pins. Exact marker boxes, DEF endpoints, and trial positions are in
the signoff summary. Trial `3018129` stopped before physical design because
hierarchy names did not match synthesized ODB instance names. Trial `3018145`
placed the four transient ODB IDs before repair, then failed when repair
recreated the ties. Trial `3018170` exposed a flow-map bug: Classic's original
post-repair MGP was still present and ran with the vanished transient IDs; no
DPL/routing/signoff result was produced. The corrected config replaces that
original MGP with `Project.FirmManualPlacements` and keeps one MGP before
repair. LibreLane Classic flow expansion locally verifies the sequence
pre-repair MGP → post-GPL repair → custom tie relocation/firming → DPL. Retry
`3018198` passed through post-GPL repair but failed command construction in
the custom helper because LibreLane supplied `Decimal` coordinates to
`json.dumps`. No DPL, routing, or signoff result is available. The helper now
normalizes coordinates to floats. Full retry `3018213` then failed DPL: the
four near-pin tie slots overlap fixed SRAM delay gates, with four overlap and
four padding findings. A DEF/site scan found no closer legal free slots in the
SRAM pin rows without moving the delay chain. Matched job `3018290` completed
the full configured flow (exit 0, 1:44:29). The four localized M3 blockages
cleared all four Magic markers from the matched no-region control. The exact
final GDS SHA-256 is
`95d3f43026f998138db99b4bff66f2926884349fee6e26f1f54441db5e94aae9`.
Detailed-route DRC is zero, KLayout reports zero markers across 333 rules, and
Netgen uniquely matches 41,721 devices and 41,666 nets. Slow setup WNS is
+0.780632 ns and fast hold WNS is +0.254711 ns, with zero setup/hold, slew, and
capacitance violations. GRT remains at 28 overflow units and matches the
control. This trial is not clean: three antenna nets/pins remain, max fanout
has one violation (13 versus limit 8), and 22 illegal overlaps remain while
the overlap gate is disabled. IR-drop is unqualified because `VSRC_LOC_FILES`
is unset. The detailed result is in
[`bist_m3_blockage_result.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/bist_m3_blockage_result.json).
Follow-on job `3018799` changes only `DRT_ANTENNA_REPAIR_ITERS` from 1 to 3.
It is confirmed live at stage `53-openroad-detailedrouting`. Its
post-repair antenna checker reports zero violations after 42 antenna diodes.
The subsequent nominal-corner STA reports zero max-fanout violations, +9.5072
ns setup slack and +0.421258 ns hold slack. Fresh fast/slow corner checks and
final detailed-route and manufacturing reports are still pending. DRT has
completed pin access for 877 pins, initialized 10,000 groups and completed
track assignment. Detailed-route optimization iteration 0 completed.
Optimization iteration 1 completed; iteration 2 reached 90%, with 12,115
interim violations at 10% and 20%, 12,102 at 30% through 50%, 11,795 at 60%
and 70%, then 11,801 at 80% and 90%. These are intermediate optimizer counts,
not a final DRC result or signoff pass.
Its config, script, and live status are in
[`antenna_repair3_manifest.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/antenna_repair3_manifest.json).
The no-region stage-41 DPL DEF is byte-identical to
P10's DEF (SHA-256 `5b24545d37b9074399d85c04f1080b7ff29410e40f5312277354c2a19b2025d8`),
with 409.84/838.52/861.33 um mean/P95/max neighbor-centroid distance; GPL
guidance moves those to 294.20/451.41/552.63 um, while density CV worsens from
0.2232 to 0.2840. The regions do improve locality, including configured-link
weighted locality, but that gain is outweighed by their congestion and
uniformity regressions. Full DPL geometry comparison is included in
`grt_comparison.json`.
The current source map is retained for downstream diagnostics but is
disqualified against the zero-overflow requirement. P10 and Anneal0-LR remain
physical references, and 3x6 remains rejected.

## Latest P10 physical checkpoint: job 3019951

The matched no-region 3L/5T P10 run with the four SRAM BIST M3 route
blockages, three antenna-repair iterations, and the overlap gate enabled
finished in 1:49:14 but failed the deferred `Checker.IllegalOverlap` gate on
22 findings. Its final KLayout GDS SHA-256 is
`86093b2c912d1fc25b26f242b327ed6e9ac1a4bb6253443da3d324e69f9b2262`.
Detailed-route DRC, Magic DRC, KLayout DRC, and LVS each report zero findings;
antenna reports zero nets/pins after 47 diodes. Setup/hold WNS are +0.780664 /
+0.254711 ns, with zero setup, hold, slew, or capacitance violations. This
confirms the BIST blockage and antenna repair close their two earlier DRC
classes, but does not close the overlap gate.

Two routing/electrical blockers remain: global routing reports 28 overflow
units (M2 5, M3 18, M4 5), and all three STA corners report one max-fanout
violation at `fanout4157/X` (fanout 13, limit 8). IR reports an estimated
0.000325 V worst drop, but is unqualified because `VSRC_LOC_FILES` is absent.
The flow's manufacturing summary says DRC/LVS/antenna passed; it does not
override the separate 22-finding overlap failure or make IR qualified. Exact
metrics and report hashes are in the
[`3019951 manifest`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/bist_m3_ant3_manifest.json).
P10 remains a non-promoted physical control. The next closure experiment must
classify and eliminate the 22 overlap findings, repair the fanout tree without
reintroducing antenna violations, reduce GRT overflow to the approved limit,
and provide qualified IR source locations.

### SRAM PDN obstruction-split rerun: job 3021146 (failed signoff)

The matched P10/BIST-blockage/three-iteration antenna flow is being rerun with
`odb_sram_stripes.py` splitting each SRAM-column M4 supply stripe around every
intersected SRAM LEF M4 obstruction. The overlap checker remains enabled. The
runner is
[`run_bist_m3_ant3_obssplit.sbatch`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/run_bist_m3_ant3_obssplit.sbatch)
on branch `fix/p10-sram-pdn-obstruction-split` at commit `b83f618`.
Slurm job `3021146` terminated after 1:52:03 with exit 2 at deferred Magic
DRC. The change did fix an important independent gate: `Checker.IllegalOverlap`
is clear with its gate enabled, where job `3019951` had 22 findings. The exact
streamed GDS SHA-256 is
`3f80d1c83e08dd89abdba7a258a610cd4ec25e7a45a2a82b2fcdb8346e7c4d8c`.
Detailed-route DRC is zero, KLayout DRC is zero across 333 rules, Netgen LVS
uniquely matches, antenna reports zero nets/pins, disconnected pins are zero,
and setup/hold/slew/capacitance checks pass at all three corners (slow setup
WNS +0.780664 ns; fast hold WNS +0.254711 ns). Post-extension power-grid
connectivity reports zero violations.

This is not a clean candidate. Canonical Magic LEF/DEF integration DRC reports
96 `M4.b` markers near the macro-edge y coordinates; it is configured with
`MAGIC_DRC_USE_GDS=0`, so do not conflate those with the zero-marker KLayout
streamed-GDS check or silently waive them. Global-route overflow remains 28
units and final STA retains one fanout violation at all three corners. The IR
estimate is unqualified because `VSRC_LOC_FILES` is absent. The run did not
meet zero-violation signoff. Its exact GDS/DRC/LVS results and source hashes
are recorded in
[`obssplit_signoff_3021146.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/obssplit_signoff_3021146.json).
The 3×5 source map remains a physical control, not a promoted candidate.
OpenROAD defines `VSRC_LOC_FILES` as the location file for the power C4/IO
sources; its CSV supplies each source's x/y location, edge length, and voltage
([OpenROAD PSM source-file format](https://openroad.readthedocs.io/en/latest/main/openroad/psm/doc/vsrc_desciption.html)).
No such package/source map is present in this candidate branch or the archived
flow config. The reported drop is therefore an unqualified block estimate; it
cannot establish package-level IR or EM signoff. Source positions must come
from the actual integration/power-delivery model before that gate can pass.

The 96 Magic markers are localized to the SRAM's short Metal4 LEF obstruction
bar (master-frame y=39.085–45.205 µm; the placed macro starts at y=81 µm).
The stripe splitter left only a 0.005 µm end margin, while the IHP Magic rule
deck sets M4.b spacing to 0.210 µm. This gives a specific repair hypothesis,
not a waiver. The splitter/plugin now default to 0.22 µm clearance and matched
full PNR job `3022853` is testing that single change with the same RTL, resource
map, floorplan, and signoff gates. Its runner is
[`run_bist_m3_ant3_obssplit_gap022.sbatch`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/run_bist_m3_ant3_obssplit_gap022.sbatch);
zero Magic markers and intact PDN/LVS remain required for acceptance.

Dependent preflight job `3021220` failed before analysis with
`ModuleNotFoundError: reader`; it produced no placement-capacity evidence.
Retry `3022823` completed successfully after adding the pinned LibreLane
image's `odbpy` directory to `PYTHONPATH`. Its row-flex 3×5 geometry search
fits all 15 cell regions at estimated GPL utilization 0.64–0.79, with zero
fixed overlap and a selected 26 µm channel. This is a capacity estimate only;
it does not establish that GPL, detailed placement, or routing will pass. The
region boxes, per-cell areas, hashes, and result scope are recorded in
[`region_preflight_3022823.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/region_preflight_3022823.json).
Matched full PNR job `3022889` is now queued with PE-region guidance enabled,
row-flex geometry search enabled, and the tested 0.22 µm SRAM M4 obstruction
clearance. The isolated no-region clearance run is job `3022853`; comparing
these will measure the routing and locality cost of the area-aware regions.
Submission `3021124` failed before the flow because
`/tmp/protocol-emulator-obssplit` was not visible from the compute node, so it
produced no design data.

#### Live checkpoint (2026-12-04 21:05 EST; interim, not signoff)

Jobs `3022853` (P10, no regions) and `3022889` (P10, PE regions) remain active;
neither has produced final GDS or signoff. `3022853` reached zero DRT
violations after five DRT iterations. Its antenna check found 39 net/pin
violations and inserted 44 diodes; the reroute again reached zero DRT
violations, but its antenna check found 3 residual net/pin violations and
inserted 3 more diodes. It has since rerouted and advanced into Magic DRC rule
checking; the clearance correction is not yet accepted because no terminal
reports exist. `3022889` remains in global-route optimization, so there is not
yet a final locality or region-benefit measurement.
The generic FLEX no-region run `3021919` terminated with a Magic DRC failure;
its terminal result is detailed below. FLEX region-guided run `3023168` is in
global-route optimization (new cycle, extra iteration 1/50). Fanout repair `3022764`
reached zero DRT violations after five DRT iterations; its antenna check found
64 net violations, inserted 64 diodes, and its reroute reached zero DRT and
zero antenna violations. It is still running Magic DRC, with no terminal
result. FLEX clearance run `3023242` has begun its second DRT optimization
iteration after the first pass reached 90% with 14,752 violations. Those
changing router counts are not final DRC results.
Jigsaw job `3022084` timed out at two hours before writing a result;
the scratch JSON is the earlier preflight artifact, not output from this job.
That search result cannot establish infeasibility: the exact capacity input
includes a known feasible 15-box row-major layout with calculated maximum
region utilization 0.802, outside utilization 0.709, and mean
structural-edge center distance 315.86 µm. Final exact-source reports remain
pending for all five matched physical runs.

#### P10 max-fanout trial 3022764: exact post-route electrical findings

This is a no-region P10 run with `set_max_fanout 4` in the SDC, otherwise
using the obstructions-split baseline. Its KLayout-streamout GDS SHA-256 is
`6cc6e15e085c8b8ff076264d346bc55790535adbd2bec1e82704156567267bb6`. Before
Magic DRC completed, the saved post-route STA report had positive setup slack
at all corners (slow 0.906 ns, typical 6.679 ns, fast 9.810 ns), zero setup
and hold path violations, and zero max-cap violations. It still had two slow
corner max-slew violations and 16 max-fanout violations at each corner.

The max-fanout report identifies all 16 as clock-tree outputs
`clkbuf_4_*_clk_regs/X`, each with fanout 16 against a limit of 8. Thus the
SDC max-fanout change did not repair the CTS branching. The two slow-corner
slew violators are `wire790/A` and `_31340_/Y`; DEF maps their shared `net790`
to the `uio_out[6]` output cone. Their placed cells are about 280.1 µm apart,
so this is also a measurable pin-locality issue. The run uses
`CTS_SINK_CLUSTERING_SIZE=6`; test CTS topology/cluster settings against this
identified clock-tree fanout before calling the fanout repair successful.

The current configured flow is not an exception-free full signoff: `RUN_MAGIC_DRC`
uses `MAGIC_DRC_USE_GDS=0` (LEF/DEF integration), `RUN_KLAYOUT_XOR=0`, and
the post-route IR result is unqualified because `VSRC_LOC_FILES` is absent.
KLayout GDS DRC is enabled but has not produced a terminal report; no LVS
result exists for this job. The exact GDS hash above identifies the streamout
being checked; zero antenna and detailed-route counts alone do not clear the
remaining electrical, manufacturing, or signoff gates.

Supplemental full-streamout Magic DRC job `3023808` checked the exact GDS
above with `MAGIC_DRC_USE_GDS=1` and exited 0 at the tool level, with 116,188
marker fragments; all lie inside the two SRAM bounding boxes. This remains an
unresolved checker/macro-qualification issue (see the audit below). The first
launch (`3023800`) stopped before DRC because the report/output directories
were absent; the corrected runner creates them. Matched repair
job `3023831` is now running from the 0.22 µm no-region P10 baseline with
`CTS_SINK_CLUSTERING_SIZE=4` and `RUN_POST_GRT_RESIZER_TIMING=1`. It also sets
`MAGIC_DRC_USE_GDS=1` and `RUN_KLAYOUT_XOR=1`. It is a targeted test of the
clock-branch fanout, `uio_out[6]` slew, and full-streamout checks; no result is
available yet.

#### PDN gate provenance correction

Source inspection after launching `3023831` and `3023916` found that these
runners copied the enhanced PDN plugin from the control run and then overwrote
it with the older repository version. The older version performs stripe
extension but omits the post-extension `check_power_grid` verification and
stale-metric reset. The same overwrite affects matched jobs `3022889`,
`3023168`, and `3023242`. Inspection of their staging scripts also confirms
that `3022853` has the same issue. Post-hoc audit job `3024022` ran the same
direct `check_power_grid` call on the saved stage-22 ODBs from all five jobs;
each reports PSM-0040 (all shapes connected) for VPWR and VGND. The audit
manifest [`pdn_connectivity_posthoc_3024022.json`](experiments/physical_repair/candidate4_3x5_no_regions_control_20261204/pdn_connectivity_posthoc_3024022.json)
records each ODB and checker-log SHA-256. This confirms connectivity at the
post-extension stage for those exact ODBs; it does not rewrite their original
flow metric, qualify IR/EM, or establish final routed signoff. Job `3023916`
was stopped before stage 22 and has no ODB to audit. I restored the integrated
connectivity checker and metric handling in the repository plugin while
retaining configurable obstruction clearance.
Initial 0.50 µm job `3023916` was stopped before physical placement and replaced
by corrected run `3023947`. Its stage-22 `post-extend-pdn-check.log` reports
`PSM-0040` for both VPWR and VGND, and the flow passed its power-grid
violations checker. Its global-route run completed with 26 overflow units
(M2 4, M3 18, M4 4), 2,773,756 µm estimated wire, and 285,590 vias. The
config-matched 0.22 µm CTS4/resizer run `3023831` has identical GRT metrics;
at this stage the larger clearance adds no measured area or congestion cost.
After GRT's 60 antenna net/pin findings, antenna repair inserted 32 diodes.
The subsequent antenna check reports zero violating nets and zero pins. The
flow advanced through post-antenna design repair and into stage 52, the
post-GRT resizer. Its saved input state (before this repair) has slow-corner
setup WNS −14.761 ns / TNS −7,495.707 ns with 882 setup violations; hold WNS
is −4.180 ns / TNS −2,943.931 ns. It also records 9,259 max-slew and 1,367
max-fanout violations. Stage 52 reported no setup violations in its repair
view and found two hold endpoints, inserting two hold buffers. Stage 53's
nominal typical-corner report has setup WNS +9.172 ns, hold WNS +0.506 ns,
zero setup/hold violations, and zero max-slew, max-fanout, or max-cap
violations. Its typical-corner WNS is not the final multi-corner result. The
flow has entered detailed routing. No run without the post-extension checker
can qualify the power-grid gate.

Live router status (2026-12-04 21:56 EST): P10-region `3022889` and
FLEX-region `3023168` each completed a 50-iteration global-route congestion
pass, disabled NDR on a congested clock net, and restarted global routing.
The latest logs show the new passes at 24/50 and 25/50, respectively. This
fallback is an interim routing action, not a signoff result. FLEX no-region
`3023242` is in another detailed-route pass at 40% with 42 interim violations
(the preceding pass ended with 32). P10 CTS4/resizer `3023831` is at 90% of a
detailed-route pass with 15,331 interim violations. Corrected-clearance P10
`3023947` completed an initial route pass with 17,180 violations and began
another pass, at 10% with 21,997. None of these iteration counts is a final
DRC count; all five Slurm jobs remain active.

Supplemental full-GDS Magic run `3023808` completed successfully at the tool
level (Slurm exit 0) on the exact streamout GDS from fanout run `3022764` and
reported 116,188 marker fragments. A coordinate audit placed all markers
inside the two SRAM macro bounding boxes. The same GDS's configured KLayout
DRC report is zero. This disagreement is still an open signoff item: spatial
localization and a passing second checker do not constitute an approved SRAM
waiver or prove zero applicable violations. The PDK KLayout deck defaults to
deep mode (`setup_run_mode` in `ihp-sg13cmos5l.drc`), so do not attribute its
zero count to an assumed macro exclusion. The Magic deck defines explicit
SRAMID exceptions for selected rules, but no project/foundry qualification
record covering these full-GDS findings has been found. See the archived raw
report and parsed rule inventory under
`/scratch/wzhang20/eda/p10_fanout4_20261204/magic_gds_drc_supplemental/`.

Fanout run `3022764` did stage the enhanced plugin from the preserved
obstruction-split source. Its stage-22 log independently reports `PSM-0040`
for both VPWR and VGND. This proves connectivity for that saved post-extension
ODB only; it does not qualify IR/EM or resolve the run's other signoff blockers.

#### FLEX 0.22 µm no-region checkpoint: job 3023242

Job `3023242` completed with exit 2 after all configured checks. Its route
checker reports zero detailed-route errors after five repair iterations;
antenna repair inserted 45 diodes and post-repair antenna is zero. Routed
wirelength is 2,141,342 µm with 301,412 vias. Post-route standard-cell area is
580,044 µm² plus 98,838.5 µm² macros. The exact KLayout-streamout GDS SHA-256
is `7824368447a3f72e134ce814c0268e4fc36f6d7e18b4ec445e0ab4b0c8f8df1c`.
Magic full-GDS DRC reports 32 `M4.e` markers, all at SRAM power-stripe edges
(coordinate boxes are in the run's `71-magic-drc/reports/drc.magic.rpt`).
KLayout DRC reports zero; Netgen LVS has zero device, net, property, and
unmatched differences. The configured flow fails on Magic and its retained
834 PSM connectivity findings.

The PSM count is stale pre-extension evidence: this run staged plugin SHA
`a266ab767fbd7f9dcb2a7ed102a90a80acacc6da074c6fff6e410c05d3ce99d2`, which
lacks the integrated post-extension check. Independent audit job `3024022`
checked this exact stage-22 ODB SHA
`ef04b3f6c4783c05b41910d77e1dca033058abd5bcd89abd267411151fb6f49a` and found
VPWR/VGND connected; final IR analysis also reports PSM-0040 on both rails.
This identifies a flow-accounting defect, not a signoff waiver. The corrected
source plugin performs the check before clearing stale metrics; a matched
0.50 µm FLEX run is being staged to pair with P10 job `3023947` and test the
M4.e SRAM-edge cause.

The route is not timing-feasible: slow-corner setup WNS is −1.057254 ns with
15 violations (TNS −8.773865 ns). Hold is +0.879380 ns with zero violations;
slew and capacitance counts are zero; fanout has two violations at each
corner. The worst path is the generic FLEX logic output
`fabric.fabric.cells[3].flex.tile.logic_tile.core.pool[9]` at
`(1490.88, 223.02) µm` to `fabric.fabric.words.learned_cmp_value[3]` at
`(352.80, 185.22) µm`, separated by 1,175.88 µm Manhattan distance. This is
the measured locality/timing target. IR reports connected VPWR/VGND and small
modeled drop, but remains unqualified because `VSRC_LOC_FILES` is unset.

FLEX region job `3023168` uses `MESH_REGIONS_GPL_ONLY=true`; its stage-32 log
removes the 15 inclusive mesh-cell regions after global placement. It tests
global-placement guidance but does not keep the region arrangement through
detailed placement. Follow-up job `3024153` set
`MESH_REGIONS_GPL_ONLY=false` on the same generic FLEX source, 0.22 µm PDN
setup, and area-aware row-flex region search. It failed at post-GPL design
repair with OpenROAD `DPL-0017`: detailed placement could not place instance
`_31611_` with the 15 fences retained. This rejects the exact fenced
geometry/flow at this stage, but does not prove every region geometry
infeasible. Future region trials must pass DPL before locality benefits can be
claimed. No endpoint-distance comparison exists for this failed job.

#### Matched P10 control result: job 3021918 (failed, 2026-12-04)

Job `3021918` terminated with exit 2 after all configured physical checkers
ran. The exact KLayout-streamout GDS SHA-256 is
`15e7194136ca994f1a0068e96ed38543cfd0cd9715a94ed37e7f1fb3894a73a5`.
Detailed-route DRC is 0; KLayout GDS DRC is 0; antenna is 0 nets / 0 pins;
disconnected pins are 0; Magic illegal-overlap findings are 0; and Netgen LVS
reports a unique match. Magic LEF/DEF integration DRC reports 96 M4.b markers,
and the final slow corner has 2 setup violations (WNS −0.050834 ns). The flow
failed on those two hard gates. STA also reports 2 max-fanout violations at
each corner, despite no separate max-fanout checker in this flow. Hold, slew,
and capacitance violation counts are 0. Global-route overflow is 23 units
(M2 4, M3 15, M4 4). Standard-cell area is 545,699 µm² plus 98,838.5 µm² SRAM
macros. IR estimates 0.000173 V worst drop, but is unqualified because
`VSRC_LOC_FILES` is null. `MAGIC_DRC_USE_GDS=0` (Magic checks LEF/DEF
integration), and the KLayout-vs-Magic XOR check is disabled, so neither is
evidence of an exception-free full-GDS signoff. This is a failed control, not a
promotable candidate.

The slow-corner paths are `fabric.rd_active` →
`fabric.fabric.words.learned_cmp_value[5]` (−0.050834 ns) and
`fabric.rd_active` → `fabric.fabric.words.learned_cmp_value[0]` (−0.027178 ns).
Their placed endpoint-cell Manhattan distances are 234.42 µm and 274.68 µm,
respectively, in this no-region control; these are locality targets for the
PE-region comparison. All 96 Magic marker rectangles span y=119.845–126.445
µm, matching the placed SRAM M4 obstruction edge previously identified in job
`3021146`; the 0.22 µm obstruction-clearance jobs `3022853` (no PE regions) and
`3022889` (PE regions) directly test that DRC cause and its locality tradeoff.
The initial matched P10/FLEX no-region pair (`3021918`/`3021919`) instead used
the earlier stripe-splitter SHA `0f356f12…`; do not treat its Magic result as a
test of the 0.22 µm clearance repair. The corrected FLEX no-region comparison
is job `3023242` (`flex-gap022`), submitted with the same 0.22 µm clearance as
P10 no-region job `3022853`; it is in post-CTS timing repair.

#### Generic FLEX no-region result: job 3021919 (failed Magic DRC)

The generic timer/logic FLEX-at-PE3 run completed its configured flow and
failed on 96 Magic M4.b markers at the SRAM obstruction edge; its old splitter
means this does not test the 0.22 µm repair. KLayout GDS DRC reports zero,
antenna reports zero nets/pins, and Netgen LVS passes. Detailed-route DRC is
zero and disconnected pins are zero. The exact streamout GDS SHA-256 is
`55e7a8c764b31a618de80486752d9592eec8657b3742ba906bbf498e5b77153d`.

Slow-corner setup WNS is −1.057254 ns with 15 violations; fast/typical slack is
positive. STA reports two max-fanout violations at each corner; hold, slew, and
capacitance counts are zero. Standard-cell area is 580,044 µm² plus 98,838.5
µm² SRAM macros. Detailed-route wirelength is 2,141,342 µm and vias are
301,412; GRT overflow is 39 units (M2 5, M3 32, M4 2). The worst path starts
at `fabric.cells[3].flex.tile.logic_tile.core.pool[9]` and ends at
`fabric.words.learned_cmp_value[3]`; the placed endpoint-cell Manhattan
distance is 1,175.88 µm. IR drop reports 0.02% VPWR / 0.01% VGND, but
`VSRC_LOC_FILES` is unset, so this is unqualified. Initial GeneratePDN logged
unconnected power shapes and SRAM supply pins before the SRAM stripe
extension; the custom post-extension `check_power_grid` then reported all
VPWR/VGND shapes connected and the flow reset the stale pre-extension count.
This connectivity check passes, but does not qualify IR drop. This candidate
still fails physical gates and is not promoted. FLEX region job `3023168`
and corrected-clearance job `3023242` continue to test locality and the SRAM
obstruction repair.
