# 3x6 17-active resource-mix compiler screen

Slurm job `3014185` completed exit 0. The candidate keeps the compiler's exact
3x6 overlapping-window routing contract and uses row-major resources
`4 shifters / 7 timer-counters / 2 IO / 3 logic / CRC`, with cell 14 as a
switch-only cell. The exact row-major kind map, every per-workload result,
compiler source hashes, and runner hash are in `compiled_census.json` and
`summary.json`.

The mapper routed **753/1,030** workloads, exactly matching the independent
capacity-only upper bound. All **34/34** proposed named workloads passed the
compiler map, including `i3c_sdr_target`. The remaining 277 cases are all
resource refusals: 61 shifter-only, 158 IO-only, and 58 shifter+IO+logic.
Overlapping shortage totals are 119 shifter, 216 IO, and 58 logic; there are
no timer/counter shortages. These generated cases measure flexibility, not
approved product use cases.

This is a compiler Pareto point plus an isolated RTL synthesis prototype, not
a verified or physical candidate. Synthesis job `3014360` completed with
`hierarchy -check` and `check -assert` reporting zero problems. IHP typical
mapped standard-cell area is **453,548.5542 µm²**, SRAM blackboxed. This is
10.64% above the 3x5 candidate-4 mapped baseline (409,946.4054 µm²) and 1.60%
below the earlier full-resource 3x6 screen (460,919.8188 µm²); these are
synthesis-only comparisons, not placed area or proof that the candidate fits
the submission die margin. The exact Yosys log is on scratch at
`/scratch/wzhang20/eda/candidate4_3x6_17active_none/synth_area.log` (SHA-256
`4adaec87aad94baf6ecbe42ef9342919935bb78ba727f6d781b9e6da9084971e`), with
the isolated tree and its source hashes recorded in `resource_mix_manifest.json`.

The RTL realization is generic resource-kind selection plus a switch-only
cell. The exact-map candidate compiler built all 30 proposed named standalone
images. An earlier full pin run reported passes for CRC, Ethernet, I²C, JTAG,
loopback, memory-bandwidth, protocol-control, PS/2, SPI, stored-byte, SWD,
UART and USB-device workloads. That aggregate is withdrawn as exact-candidate
evidence because its PE parameter loader used the wrong 3x5 source map. The
corrected exact-source `chip_compiled_programs` pin regression has now passed.
I²C target's isolated source tests remain separate evidence, not a pin-level
result.

The first aggregate pin run appeared to fail two USB host tests at
`_logic1.q1`, but that result was a test-harness address-map error: 3x6 exposes
seen flags 64–71 at control register `0x29`, while the helper read `0x18`
(parameter-cell register). The shared pin helper now reads the extension bank
for flags above 63. The earlier XML is retained as
`pin_results_pre_flag_fix.xml`. The same USB tests pass on the 3x5 baseline.
The previously reported full 30-image result (`pin_results.xml`) is withdrawn
as candidate evidence: its invocation supplied `SRC_DIR` through the
environment, but `test/Makefile` overwrote it with the repository's 3x5 source;
the parameter helper consequently loaded 3x5 PE-held registers into the 3x6
image. Its 29/30 pass count is not valid for this exact candidate. The Makefile
now honors an externally selected `SRC_DIR`, and the helper reads the selected
RTL's `KINDS` and `COLS`. The completed exact-source run is archived in
`pin_results_corrected_helper.log` / `.xml`. Its `chip_compiled_programs`
regression passed for the compiled workload suite, including CRC link,
Ethernet RX/TX, I²C target/read-write/UART, JTAG, loopback, memory-bandwidth,
protocol-control, PS/2, SPI, stored-byte, SWD and USB-device images. The
separate `chip_i3c_sdr_target` testcase failed, so this does not establish I3C
support.

The I3C image still fails all four pin scenarios at the same point with the
fixed helper: ENTDAA returns the first five identity bytes, then `FF FF FF`, with
ACKs `[true,true,true,false]`. This is generic-fabric workload evidence, not a
reason to add protocol-specific RTL. Do not count I3C as supported. The
focused failure XML is retained as `i3c_candidate_pin_results.xml`.

The corrected RTL-only trace (`i3c_debug_corrected_helper.log`) confirms the
candidate's cell 8 TX shifter received its proper parameters (`auto_pull=1`,
`start_sel=1`). During ENTDAA, the reader holds a valid word, but the selected
start input is low (`trigger=0`, `start=0`), so no byte is consumed. The
compiler's routed netlist binds `send_private` to the TX shifter's start sink;
the program's only start condition is `scl.fall && armed && reading`. The
trace therefore localizes the current ENTDAA miss to that event not asserting
in this transaction, rather than a missing generic route. ENTDAA still
returns only the first five identity bytes and then `FF FF FF`. Treat this as
an unresolved workload/compiler-control behavior failure; it is not evidence
for adding protocol-specific RTL. Full private-transfer coverage and
corrected full-suite results remain open.

Matched placement/routing/timing/signoff and physical-locality measurement are
still required before promotion. Do not count any workload as supported until
its pin test passes.

P10 repair job `3013724` completed but is not a signoff pass: its final GDS
has 3 antenna nets/pins, 1 max-fanout violation, and 22 Magic illegal
overlaps. Detailed-route DRC, KLayout DRC, and LVS report zero errors, but
Magic DRC was skipped; `VSRC_LOC_FILES` is unset, so IR is unqualified.
Metrics and hashes are recorded in the P10 repair experiment manifest. The
first matched candidate PNR attempt (`3014608`) failed before flow startup
because its staging destination lacked `src/config.json`; it produced no
physical measurements. The script now stages into a fresh directory and
checks both config and RTL before launch. Corrected PNR retry `3014922` is
running. The locality job `3014925` completed: the first-feasible compiler
placement proxy covers 34/34 named workloads, averaging 0.647 critical hops
and 3.441 routed track wires; max values are 2 hops and 20 wires. USB is the
20-wire outlier. Six workloads have two-hop critical paths. These are compiler
route proxies, not physical locality measurements. Per-workload bindings,
source hashes, and the experiment definition are in
`named_locality_proxy.json` and `measure_named_locality.py`.

The matched PNR retry completed global-route repair and post-antenna design
repair and entered detailed routing. Its final global-route checkpoint has
49 total overflow units, 3,068,316 µm wire, and 329,567 vias versus P10's 28,
2,767,629 µm, and 284,065. This is worse congestion at global route; detailed
route and later repair may change the outcome, but do not erase this checkpoint.
**Superseded live snapshot (2026-12-04 04:02 UTC):** the detailed-router
checkpoint was 60% of its first optimization iteration with 9,985 intermediate
violations. Subsequent route and post-route STA results are recorded below.
In the same flow, its
Yosys synthesis area is 473,849 µm² versus 428,168 µm² for P10 (+10.67%). The
post-CTS resized stdcell area is currently 598,358 µm² versus 545,900 µm² at
the corresponding P10 stage (+9.61%); this is intermediate area that may
change during route repair. Initial global-placement timing/fanout/slew
violations were large and must be judged from final reports. Physical locality
and final area/timing are still unmeasured. The initial GRT checkpoint had 50
overflow units, 3,005,344 µm wire, and 316,547 vias. The final GRT checkpoint
above is the authoritative post-repair comparison and remains worse than P10.

Matched PNR attempt `3014608` failed during staging before physical design;
retry `3014922` uses a fresh scratch destination, reuses P10 constraints,
enables Magic GDS DRC and the PDN checker, and retains overlap findings so
timing/LVS can complete. Detailed route and post-route STA have completed.
Route DRC is zero, and the post-diode antenna checker reports zero nets/pins;
however, slow-corner setup fails at −3.7568 ns WNS with 70 violations
(−92.9313 ns TNS). The worst path is from the CRC additive output in cell 7 to
the SRAM-reader `rd_left[10]` counter, through a 4,935-load net and long
buffer/logic chain. Total standard-cell area is 607,240 µm² plus 98,838.5 µm²
macros; timing-repair buffers alone account for 119,716 µm². The IR report
shows about 0.02% drop and connected VPWR/VGND shapes, but `VSRC_LOC_FILES` is
unset, so this is not qualified IR signoff. Exact interim reports, route
metrics, critical-path excerpt, and the KLayout GDS hash are archived in
[`physical_17active_interim_3014922`](physical_17active_interim_3014922/).
Magic DRC is enabled and still running; its report was empty at the recorded
observation. KLayout DRC and LVS are not available yet. This candidate already
fails timing and cannot be promoted.
The previously measured full-resource 3x6 PNR result
does not establish this resource mix's PPA or physical locality. No
I3C-specific RTL was used or added.


## 16-active area/flexibility Pareto point

The 16-active row-major map uses `logic/timer/timer/timer/timer/none/timer/crc/shifter/timer/shifter/io/io/shifter/none/logic/timer/logic`. It retains 3 shifters, 7 timer-counters, 2 IO, 3 logic and CRC, with switch-only cells 5 and 14. Compiler census `16active_census.json` maps 500/1,030 generated cases and all 34 proposed named rows; its 530 generated failures are resource refusals. This is less corpus flexibility than 17-active (753/1,030), while retaining the same named suite.

The generic resource-kind/NONE RTL is derived from the 17-active source by expanding `NONE_MASK` to cells 5 and 14. No protocol-specific logic was introduced. Matched Yosys job `3015154` completed with hierarchy and consistency checks clean and reports 425,551.2282 µm² standard-cell area with SRAM blackboxed: 6.17% below 17-active (453,548.5542 µm²) and 0.61% below the P10 synthesis baseline (428,168 µm²). This is synthesis area only. The exact candidate source hashes and synthesis log hash are in `/scratch/wzhang20/eda/candidate4_3x6_16active_none/resource_mix_manifest.json` and this log SHA-256: `879ac6e90a2d2167fc93c886aba943286be28edf41061ff8980f7417322386f1`.

Matched PNR `3015171` used the same P10 repair constraints, source-list treatment, Magic GDS DRC, and PDN checker as 17-active. Its post-repair GRT checkpoint had 42 overflow units, 2,882,412 µm wire and 298,780 vias, compared with matched P10 at 28/2,768,364/286,013 and 17-active at 49/3,068,316/329,567. Detailed route completed with zero route DRC items, 2,144,606 µm wire, and 302,450 vias. Slow setup fails at −1.208250 ns WNS / −13.843528 ns TNS with 30 violating paths; post-repair antenna has 2 nets / 2 pins. The exact KLayout GDS hash is `f4bdd6a3a8c7fcc6fd2a42f62047ea8d0ef02ced81a1d092139d2afeace3b4bc`. Magic DRC is active; KLayout DRC/LVS remain pending and IR is unqualified. This candidate is not promotable. Interim reports and source hashes are archived in `physical_16active_interim_3015171/`. The exact 30-image build report, source/image hashes, resource manifest, and Yosys script are archived in `named_build_report_16active.json`, `resource_mix_manifest_16active.json`, and `synth_16active.ys`. The exact-map RTL top-level pin regression completed: all 30 compiled-program tests passed. The separate I3C pin test fails after five identity bytes, returning `12 34 56 78 9A FF FF FF` instead of eight bytes. RTL-only trace shows the stream still has two queued bytes and `reading` remains asserted when the generic program-level `send_private` event stops; this is unresolved workload/compiler-control behavior, not proof of a fabric resource or SRAM bottleneck. No protocol-specific RTL is warranted. Retain 16-active as a measured area/flexibility/compiler/physical Pareto point, not a selected candidate: its slow-corner setup and antenna checks fail. Its remaining signoff findings are pending in `physical_16active_interim_3015171/`.

At the latest check (2026-12-04 04:02 UTC), the 17-active matched PNR job `3014922` is in detailed-route optimization iteration 2 at 40%, reporting 15,463 intermediate violations, down from 15,843 at iteration start. The 16-active matched PNR job `3015171` is in its initial detailed-route optimization pass at 40%, with 4,484 intermediate violations. These are repair counts, not final DRC results.

**Route progress (2026-12-04 04:15 UTC):** Slurm still reports both jobs active. The 17-active flow has entered DRT optimization iteration 3 at 30%, with 11,247 intermediate violations (down from 15,843 at the prior iteration-2 start). The 16-active flow has entered DRT optimization iteration 1 at 10%, with 24,603 intermediate violations. These counts are changing repair diagnostics, not final design-rule results.

**Route progress (2026-12-04 04:27 UTC):** the 17-active initial DRT route reached zero violations, then antenna analysis reported 49 violating nets and pins and inserted 51 diodes. Its required post-antenna reroute is in DRT iteration 0 at 30%, with 471 intermediate violations. The 16-active run is in DRT iteration 1 at 70%, with 19,597 intermediate violations. Both Slurm jobs remain active; neither has completed physical reports.

## Matched named-workload placement/locality proxy

To make the 16-active and 17-active compiler geometry evidence comparable, the same 34 proposed named rows and first-feasible placement/routing-proxy algorithm were run against both resource maps. The 16-active map places all 34, with mean critical PE-link hops 0.706 (maximum 2) and mean routed track wires 3.882 (maximum 22). The 17-active map also places 34/34 and reports 0.647 hops (maximum 2) and 3.441 track wires (maximum 20). Thus, in this compiler proxy, 17-active is modestly better on both locality metrics, while 16-active uses one fewer shifter and has lower synthesis area and lower GRT congestion than 17-active. The result JSONs preserve per-workload bindings and source-to-sink communication endpoints: each has 452 named-workload edges. The 16-active result is `named_locality_16active.json` (SHA-256 `ae250e8b615c108b3f8c85be62572391a6c1d34ca21b018c279afe756606bf31`), generated by job `3015532`; the 17-active result is `named_locality_17active.json` (SHA-256 `b01b98c9034829b9ef6469b61d13a104bb44d463549b121101a379cf64a86365`), generated by job `3015507`. Both used runner SHA-256 `9636cfc37f7a72068607e5036c3aa7da101a1a6e06e2858cfc208a462b861c02` and identical compiler source hashes.

Static grid occupancy and CRC-to-shifter Manhattan distances are captured without weighting them into one score in `resource_map_geometry_summary.json` (SHA-256 `125af0455d6388eb8f6ed7de5cd1934b2ea2a094aabff64b0a157edf4245b344`), generated by `summarize_resource_map_geometry.py` (SHA-256 `ec9fe46732e72a71aef119c16376c7b3511e8acb5c52d93b81e8f45992e94f8b`). Both maps have row active counts 5/6/5 (16-active) or 6/6/5 (17-active), and all overlapping 2x2 regions contain 3–4 active cells. Column active-count spread is lower for 17-active (population SD 0.373 vs 0.471), while the 16-active shifters are closer to the CRC (mean Manhattan distance 1.667 vs 2.5). This gives 17-active a more uniform column population and 16-active better CRC/shifter adjacency; both are static map descriptors, not physical placement measurements.

Physical source-to-placement centroids are measured from stages 41 (detailed placement) and 48 (post-GRT repair) for both matched jobs. DEF instance names retain `fabric.fabric.cells[N]`; each PE centroid is weighted by standard-cell area from the exact SG13G2 standard-cell LEF. Logical adjacent active PE centroids average 460.5 µm (maximum 1,147.5 µm across 22 edges) for 16-active and 445.4 µm (maximum 1,063.0 µm across 24 edges) for 17-active. Stage 41 and 48 coordinates are identical. Combining those centroids with each workload's mapped communication edges gives edge-weighted mean Euclidean centroid distances of 511.9 µm (16-active) and 535.2 µm (17-active), or equal-workload means of 521.6 µm and 544.3 µm. Thus 16-active has better workload-weighted physical centroid locality despite the 17-active compiler hop/track proxy. These are centroid lower bounds, not routed wire lengths, timing, or signoff. Results and input hashes are in `placed_cell_locality.json` (SHA-256 `61d07e534b48f9ac34a73b411d4b083a3a146e9b8e4f28e44da4b782ec67438e`), `named_locality_16active.json`, `named_locality_17active.json`, and `workload_weighted_placed_locality.json` (SHA-256 `7405a0221f001eea7f6bd6b45ea67d5d06c26bc8d06bed505621e73807363e7`). `measure_placed_cell_locality.py` and `weight_placed_locality_by_workload.py` make this analysis reproducible.

Hard-region capacity was checked against the exact saved pre-GPL ODBs for both maps using 3x6 cell geometry, 512 config bits per PE, 4 µm minimum channel half-width, and 0.85 utilization limits. The first preflight (`3015535`) incorrectly charged empty PE boxes against outside logic. Seed diagnostics found shared high-fanout configuration-data nets inherited `cells[0]` aliases, assigning unrelated latch pins to cell 0. Filtering those aliases reduced cell-0 area from 126,157/127,757 µm² to 86,850/73,187 µm² for 16/17-active. The area-aware row/column search (`3015680`) improved the best 16-active cell utilization from 1.21 to 1.14, with outside utilization 0.57; for 17-active it found 1.14 cell / 0.98 outside utilization. Both remain above the 0.85 hard limits. This is a better lower bound from the tested nonuniform geometry search, not proof no feasible mapping exists. Logs `region_preflight_seed_nets_3015625.log`, `region_preflight_fanout_filtered_3015630.log`, and `region_preflight_area_search_3015680.log` preserve the diagnosis and search. These are saved-ODB screens, not routed PNR results; do not launch a fenced PNR until a capacity screen passes.

Inputs: compiler HEAD `33e9e96f884d6a5767dbd2976e9decdaeb5668f7` (dirty worktree),
1000 generated cases from seed 13, no resource prefilter, 400 placement trials
per map. The dirty compiler tree limits independent reproducibility; retain
its exact source hashes with this archive and rerun after cleaning/reviewing
the compiler worktree.

**Magic mode correction (2026-12-04):** The 17-active PNR script initially
forced full-GDS Magic and counted hardened SRAM interior rules. The canonical
project-mode Magic LEF/DEF integration check (`MAGIC_DRC_USE_GDS=0`) completed
on the exact routed DEF and found four real M3.f macro-edge spacing violations.
These coordinates and hashes are archived in
`physical_17active_interim_3014922/magic_lef_integration_summary.json`. The
full-GDS 116,192 count is not the relevant integration result. The 17-active
candidate remains disqualified on slow setup; future PNR scripts use canonical
Magic mode. A matching 16-active integration check is running.
