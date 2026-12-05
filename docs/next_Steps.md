# Recovered work state (2026-12-02)

> This is a historical execution log. Use [`FABRIC_CONVERGENCE.md`](FABRIC_CONVERGENCE.md)
> for the active goal, candidate disposition, hard gates, and current P10
> status. New checkpoint observations are appended below; older job states
> remain historical evidence, not current status.

## Active-goal status (2026-12-04; authoritative)

This section supersedes older statements below that describe jobs as running,
candidate-4/3x6 as active, or row-flex regions as the selected floorplan. The
canonical candidate decision and detailed experiment evidence are in
[`FABRIC_CONVERGENCE.md`](FABRIC_CONVERGENCE.md).

- **No candidate is tapeout-ready and no architecture has been selected.** The
  current 3x5 full-flow reference is no-region run `3016831`; it reached
  streamout and failed deferred Magic DRC. Final checks show 4 Magic M3.f
  spacings, 3 antenna nets/pins, one fanout violation (13 against limit 8),
  28 GRT overflow units and 22 Magic
  illegal-overlap findings while the overlap gate was disabled. `VSRC_LOC_FILES`
  is unset, so IR-drop evidence is unqualified. DRT DRC, KLayout DRC, LVS,
  setup/hold, slew, and capacitance reports are clean, but do not clear those
  remaining issues or the disabled-gate exception. The fanout-13 net is
  `net4157`, with five config-latch sinks, six antenna-diode inputs and two
  buffer inputs; solve antenna and fanout together. Full net/load evidence and
  the antenna-net names are in the run's `signoff_summary.json`. PDN passes for
  this run: the initial GeneratePDN warnings precede `Project.ExtendPowerStripes`,
  whose final connectivity check passes with the PDN gate enabled.
  The four Magic markers are routed constant-low SRAM BIST nets (`net5173`,
  `net5150`, `net5207`, `net5181`), not SRAM-internal polygons; matched
  tie-cell-locality trials `3018129` and `3018145` both stopped before
  detailed placement: the first used absent hierarchy names at initial MGP;
  the second placed transient ODB IDs, but repair recreated the ties and the
  later firm step could not find those IDs. Retry `3018170` exposed a flow-map
  bug: Classic already has a post-repair MGP, so the custom helper had been
  inserted after (rather than substituted for) the built-in step. It failed
  with vanished transient IDs and produced no DPL/routing/signoff result. The
  corrected config replaces that built-in step and retains one MGP before
  repair. LibreLane `Classic.Substitute` locally confirmed exactly the intended
  order: pre-repair MGP, `RepairDesignPostGPL`, custom firm/relocation helper,
  then DPL. Retry `3018198` reached the custom helper but failed because its
  Decimal coordinates were not JSON serializable; no DPL or route result. The
  helper now converts coordinates to float. A direct OpenROAD replay on v4's
  post-repair ODB succeeded: 396 durable placements and all four tie cells
  were firmed, with the output DEF confirming target coordinates and net
  connectivity. Full retry `3018213` then failed DPL: the four target tie slots
  overlap fixed SRAM delay gates (4 overlap + 4 padding findings). A DEF/site
  scan found no legal nearer tie slots without moving pin-delay cells. Matched
  job `3018290` completed the full configured flow (exit 0, 1:44:29). Its four
  localized M3 blockages cleared the four Magic DRC markers in the no-region
  control. KLayout DRC reports zero items across 333 rules; detailed-route DRC
  is zero; Netgen uniquely matches 41,721 devices and 41,666 nets. Slow setup
  WNS is +0.780632 ns and fast hold WNS is +0.254711 ns, with zero setup, hold,
  slew, and capacitance violations. However, three antenna nets/pins remain,
  as does one fanout violation (fanout 13 against limit 8), 22 illegal overlaps
  while the overlap gate is disabled, and 28 GRT overflow units (M2=5, M3=18,
  M4=5). IR-drop is not qualified because `VSRC_LOC_FILES` is unset. The exact
  final GDS SHA-256 is
  `95d3f43026f998138db99b4bff66f2926884349fee6e26f1f54441db5e94aae9`.
  Matched antenna-repair iteration sweep `3018799` is terminal FAILED at the
  deferred Magic DRC checker (exit 2, 1:49:46). It changed only
  `DRT_ANTENNA_REPAIR_ITERS` from 1 to 3. Final route DRC is zero and antenna
  checking is zero after 47 diodes; KLayout DRC is zero and LVS is clean.
  However, the exact same four SRAM BIST M3.f markers remain at the bank-edge
  coordinates listed in the run report, so extra antenna iterations do not
  repair that independent spacing issue. The final GDS retains one max-fanout
  violation on all three corners (fanout 13 vs limit 8), and 22 illegal
  overlaps remain with that gate disabled. Final area is 552,263 um2 standard
  cells plus 98,838.5 um2 macros; GRT overflow is 28. Slow setup slack is
  +0.780675 ns and fast hold slack +0.254711 ns, with zero setup/hold/slew/cap
  violations. IR remains unqualified (`VSRC_LOC_FILES` unset). The exact final
  GDS hash and reports are in the scratch run referenced by
  `antenna_repair3_manifest.json`; this point is not signoff-clean.
- **3x6 remains crossed out.** Do not submit or describe another 3x6 candidate
  as active. The architecture search is confined to 3x5.
- **Reject the current PE-region recipe.** Matched GPL-region run `3016463`
  had 74,431 GRT overflow units against 28 in the no-region control. The
  regions improve centroid locality but their routing regression disqualifies
  them. The geometric jigsaw screen found zero complete layouts and no
  physical trial has tested a jigsaw candidate. Any new placement experiment
  needs a feasible area/keepout/channel layout first, then matched GPL/PNR;
  locality gains cannot override routing and signoff gates.
- **Product contract remains open.** The workload list and service envelope
  are draft/unratified, and required protocol/rate/throughput behaviors have
  not been frozen. Existing compiled-program pass counts are screening
  evidence, not the release coverage contract. No I3C-specific RTL is allowed;
  generic fabric/compiler behavior must be evaluated under the frozen contract.
- **Keep SRAM unchanged for now.** Current measured RX loss was host-service
  limited; SRAM traces show zero waits/conflicts. There is no evidence that
  added SRAM ports/banks solve a required workload miss. The RX holding queue
  is a separate service-elasticity change and still needs matched physical
  evaluation before selection.

Next execution order: (1) ratify the workload/rate/service contract and
release workload manifest; (2) repair the 3x5 no-region physical blockers,
including BIST-tie route spacing, antenna, fanout, GRT overflow,
overlaps, and qualified IR (PDN connectivity already passes), with every
required checker enabled; (3) only
after a clean baseline exists, compare a capacity-feasible region/jigsaw
candidate on exact matched sources and the same physical flow; (4) run compiler,
RTL and gate-level coverage against the frozen manifest; (5) select and archive
the exact candidate/GDS only after every applicable gate is clean. This is an
execution record, not a claim that any step is complete.

This note reconstructs the active work from the repository after the prior
Codex transcripts were lost during maintenance and reboot. It records
checkable repo state; it does not assume an unrecorded command or result
completed.

## Checkout

- Branch: `experiment/windows-edge`
- Committed HEAD: `12bfff8` (`NEXT_STEPS and CLAUDE.md: current status, plan and CI baselines`)
- The working tree is dirty. Physical-flow, RTL, test and I3C changes listed
  below are uncommitted; compiled I3C image artifacts are untracked.
- `NEXT_STEPS.md` contains the broader architecture roadmap. Its recorded
  CI/signoff data is from `bdd424d`, so it is historical evidence, not a
  verification result for current HEAD or the worktree.

## Active thread: physical repair (steps 1 and 2)

The concrete path is in `NEXT_STEPS.md` under “Concrete path”. The starting
point recorded there is 18 max-slew violations, 138 fanout violations and two
antenna nets, with a request to identify fanout limits and generate a
per-layer congestion map.

1. **Baseline evidence recovered; exact congestion replay still open.**
   `experiments/physical_repair/bdd424d/` now preserves the full-run metrics,
   global-route log, antenna report, fanout limit and overflow hotspot CSV
   from CI workflow 46838147219 on `bdd424d`. It confirms 18 max-slew
   violations (slow corner), 138 max-fanout violations (all corners; limit
   10), and two post-repair antenna nets. The GRT summary has 88 overflow
   units, while the old coordinate CSV accounts for 86. CPU job 3005704
   replayed GRT from the baseline pre-GRT ODB and generated a direction-aware
   map at `experiments/physical_repair/bdd424d/congestion_replay_20261202.csv`.
   Replay totals reconcile internally (Metal2 18, Metal3 73, Metal4 2; 93
   total), but the original CI run reports 88. Treat this as a replay map, not
   a location-exact reconstruction of CI's 88-unit map; the two runs diverge
   by five units and remain explicitly distinguished.
2. **Isolated repair runs are being rerun after correcting the local PDK.**
   Fresh CPU jobs 3005660 (`phys-antenna-cpu`), 3005663 (`phys-slew-cpu`) and
   3005664 (`phys-clock-cpu`) completed from the `bdd424d` post-CTS checkpoint.
   Their first signoff attempts 3005709–3005711 all failed at Magic GDS output:
   the three `libs.tech/magic` files in the locally assembled PDK overlay were
   zero bytes. Magic consequently treated `Metal1`–`Metal4` as undefined and
   emitted hundreds of thousands of LEF/DEF errors before a TclMagic crash.
   The first retry exposed two more zero-byte PDK overlay files: the standard
   cell and IO GDS libraries, causing `Unexpected EOF` and an abstract-cell
   streamout error. I restored all missing/empty `ihp-sg13cmos5l` PDK files
   from the local IHP checkout, preserving all existing nonempty overlay
   files. The next retries exposed the SRAM GDS symlink resolving to a
   zero-byte file in the dirty PDK checkout. I left that checkout untouched
   and pointed only the physical overlay's SRAM symlink to the valid saved
   macro bundle in `physical_bdd/pdk_sram`. Logs are preserved as
   `*-signoff-lef-failure.log` and `*-signoff-pdk-gds-failure.log`; the SRAM
   EOF attempt logs are `*-signoff-sram-eof-failure.log`. Third retries
   3006738–3006740 reached KLayout DRC, then failed because the overlay omitted
   symlinks for shared `ihp-sg13g2` rule decks (`layers_def.drc` was absent).
   I restored the shared rule-deck files and all ten `ihp-sg13cmos5l` symlinks
   in the overlay. Fourth retry jobs 3006760 (antenna), 3006761 (slew), and
   3006762 (clock) completed exit 0, but are invalid as independent signoff
   measurements: each used `--last-run`, all selected the same `runs/slew`
   directory, and the stages interleaved. Their apparent success cannot be
   attributed to any one repair. I preserved their logs and shared-run outputs
   under `physical_bdd/invalid_shared_signoff/`. Corrected follow-up jobs
   3006868 (antenna), 3006870 (slew), and 3006872 (clock) continued from
   explicit run tags and completed independently (exit 0). Results are
   preserved in `experiments/physical_repair/bdd424d/isolated_repairs_20261202/`.
   Antenna-only clears antenna but leaves 18 slew / 138 fanout and 88 GRT
   overflow; slew-only clears slew but leaves 136 fanout and 88 overflow;
   clock repair lowers fanout to 2, but leaves 2 antenna violations, raises
   overflow to 99, and reduces slow-corner setup slack to +0.152 ns. All have
   zero routed DRC, KLayout DRC and LVS errors, but Magic DRC is skipped and
   44–48 SRAM LEF overlaps plus PSM findings are waived. These are isolated
   bdd424d repairs, not candidate-4 or combined signoff results.

3. **Candidate-4 GDS completed; precheck/GL not clean yet.** The isolated branch
   `codex/candidate4-signoff-20261202` at `d576fa0` includes the candidate-4
   cell arrangement and generic compare-capture RTL. GDS/precheck/GL workflow
   [47009651096](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47009651096)
   completed GDS successfully after about 3 h 10 min. The physical report is
   not clean: stdcell 539,385 µm², macros 98,838.5 µm², total utilization
   52.83%, global-route overflow 81 (Metal2 16, Metal3 60, Metal4 5), 144
   max-fanout violations at every corner, one antenna violation, zero slew or
   capacitance violations, slow setup slack +0.314 ns, fast hold slack
   +0.254 ns, routed DRC 0, KLayout DRC 0 and LVS 0. Antenna repair leaves
   `net358` at the bank-1 SRAM input bit 15. The flow disables Magic DRC,
   waives 44 illegal-overlap findings, and reports 971,490 PSM power-grid
   findings while suppressing that gate. See
   `experiments/physical_repair/candidate4_ci_47009651096/` for
   archived reports.
   The gate-level job failed before pin tests because its `test_chip.py`
   assertion expected stale A3H PE-held cells `[0,5,6,7]`; candidate RTL has
   `{6:0,7:1,9:1,10:1,13:1}`. A dynamic source-table assertion is prepared in
   the isolated candidate worktree for a rerun after this workflow terminates.
   Tiny Tapeout precheck is still running at latest check. The regular test
   job has the same stale test/RTL mismatch; checks failed on a Verilator
   generated-file write; formal setup failed before proofs. None is a pass.
   The run does not include the uncommitted compiler-generated program images
   or prove I3C pin-level support.

4. **Host/SRAM service and resource experiment follow-up.** The two-byte
   generic RX FIFO passed the finite eight-byte 2-RX/1-TX test, but a 32-byte
   extension still overran under the original slow poll at poll 6. Both runs
   showed zero SRAM waits/conflicts. With `FAST_HOST_RX_POLL=1`, the 32-byte
   workload passed on the original one-byte RX register: 65 polls, RX
   high-water one, steady poll duration 108 cycles versus a 160-cycle byte
   interval, and zero SRAM waits/conflicts. This points to host service
   scheduling rather than SRAM bandwidth for this workload. The FIFO adds
   3.18% per shifter tile in isolated synthesis; complete-chip physical effect
   is unmeasured. Initial local FIFO run 3007266 failed before physical design
   because the Tiny Tapeout config lacks LibreLane `DESIGN_NAME` and
   `VERILOG_FILES`; retry 3007305 used `src/src/...` paths. Retry 3007313
   synthesized but stopped before placement because the local config lacked
   die area and Tiny Tapeout DEF/power-pin settings. Retry 3007338 then found
   the missing `tt/` DEF template tree. Corrected full-PNR retry 3007372 has
   completed its first detailed-route pass and entered optimization iteration 1;
   that first pass ended with 24,377 violations (including 20,498 Metal2
   spacing/recheck/short findings), 2.088 m total wire and 282,441 vias. The
   Slurm handle remains live. Optimization iteration 1 has reached 40%; its
   intermediate count remains 21,752. These are repair counts, not final DRC.
   A matched no-FIFO
   control 3007430 waits on it. Candidate-4 config-only clock-clustering run
   3007462 is queued after that control: it changes only
   `CTS_SINK_CLUSTERING_SIZE` to 6, the setting that reduced clock fanout in
   the earlier baseline repair but increased route overflow. Rate tests now
   cover fast-polled 32-byte streams at
   2.5, 3.125, 3.571 and 4.167 Mbaud (the first three pass on FIFO RTL; 4.167
   overruns, all with zero SRAM conflicts). Full phase/
   product service contract and physical comparison remain open. Details and
   acceptance gates are in `experiments/stream_service/README.md` and the
   compiler repo's `experiments/arch_study/EXPERIMENTS_NEXT.md`.

5. **Baseline CI is now verified on `12bfff8`.** Workflow
   [46937612383](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/46937612383)
   passed GDS, Tiny Tapeout precheck and GL tests. Its reports still contain
   18 max-slew, 138 max-fanout, 2 antenna and 88 global-route overflow
   exceptions; routed DRC, KLayout DRC and LVS are zero. A green workflow is
   therefore not evidence of zero physical exceptions.

The current shell is on `tri-login01`; CPU-only Slurm submissions now succeed.
The previous isolated repair job IDs are terminal. Their run tags
(`antenna`, `slew`, `clock`) should not be reused until their failed signoff
logs have been inspected.

## Parallel thread: I3C SDR prototype

The working tree contains an I3C peer/controller model and compiled
`i3c_sdr_target` image. The hardware path has generic compare-value capture,
enabled by config bit 127 and selected from a cell-local output in bits
122:117; the compiler models that output as a placement link to the word port.
DAA-specific shifter start/turn logic has been removed. A fresh `make sim` on
the current candidate passed the full 32-image `chip_compiled_programs` test,
then failed the separate I3C pin test: all four ENTDAA-dependent scenarios
returned only the first five identity bytes (`12 34 56 78 9A`, then `FF FF FF`)
and saw ACKs `[true,true,true,false]`. This confirms that generic capture is
not yet sufficient for I3C pin support. The test did not reach private writes
or reads successfully; turnaround/framing and the broader capability matrix
remain open.

`anneal0` remains a locality-study candidate, not the active RTL kind map.
The flat flow re-sorts by kind and region fences failed routing; the search
must be rerun with the corrected compiler and representative corpus before
changing `kind()` or compiler targets.

Recover the capability matrix from the next test run: ENTDAA identity and
assignment, turnaround and drive ownership, sample edges, word capture,
framing/private writes, and tested bus rate. Keep peer-model, RTL pin-level,
and gate-level evidence distinct. The existing AGENTS.md requires shared
`COCOTB_TEST_MODULES` to use top-level pins only under gate-level simulation.

## Remaining work, in dependency order

1. **Close the active matched physical experiment.** The only active candidate
   run is the 3x5 generic map `3016463`; do not resume or select 3x6. It has
   completed GPL, repair, DPL, CTS, and post-CTS resizing and is in global
   routing (stage 46); OpenROAD has restarted overflow iterations five times
   after disabling NDR on six clock nets to reduce congestion. Its post-CTS
   checkpoint has severe slow-corner timing findings (−14.761 ns setup WNS, 882 setup
   violations; −4.180 ns hold WNS, 2,052 hold violations) and 1,367 max-fanout
   findings, exactly matching P10's same-stage timing counts. The current run
   has 4.6% more resized stdcell area, 23.0% more timing-repair-buffer area,
   and 78.1% more estimated wirelength. These are intermediate metrics; use
   final reports to decide the candidate's physical disposition.
   DPL centroid distances improved against P10 (mean 294 vs 410 µm; p95 451
   vs 839 µm), while equal-area density CV worsened (0.284 vs 0.223). Confirm
   both locality and uniformity after routing.
   Its captured config also has `ERROR_ON_ILLEGAL_OVERLAPS=0`, so an otherwise
   clean run still cannot establish zero-exception signoff without a separate
   final overlap check or enabled rerun. No final routing or signoff evidence
   exists for this run yet.
2. **Resolve the P10/Anneal0 physical failures and exact-GDS checks.** Anneal0-LR
   `3013545`, P10 repair `3013724`, full-rule Magic `3013847`, and actual-GDS
   extraction `3013938` are terminal. Anneal0-LR failed antenna, setup timing,
   fanout, Magic overlap and PDN/IR qualification gates. P10 repair still has
   3 antenna nets/pins, 1 fanout violation and 22 Magic overlaps; its exact-GDS
   extraction reports 27 overlaps plus six missing-terminal findings. The full
   Magic scan localized its markers to SRAM geometry, but that is not an
   approved macro/deck disposition. Qualify the macro/IP views and rerun the
   applicable checks on one exact final GDS; do not waive or infer away these
   findings.
3. **Resolve memory/IP and signoff qualification.** P10 actual-GDS extraction
   reports 27 overlaps (23 pwell/nwell, 4 rmetal/metal), all geometrically
   inside SRAM bank 1, plus six missing-terminal reports mapping to two decap
   fillers (`FILLER_1_3542` and `FILLER_3_3575`). Qualify those standard-cell
   views before deciding whether the reports indicate physical violations.
   Prior
   full-rule Magic scans localize roughly 116k markers to the SRAM footprint,
   and the project PDK is Preview. Obtain an authoritative
   qualified macro/deck disposition or replace/repair the memory integration;
   then rerun all applicable DRC/LVS/electrical checks with no disabled gates or
   unapproved exceptions. Supply source locations for valid IR analysis and
   close antenna, fanout, congestion, PDN, and physical locality evidence.
4. **Freeze the product contract.** The proposed `PRODUCT_SCREEN_V0` is a
   provisional baseline only: 30 standalone workloads plus four explicitly
   synthetic flexibility combinations, with 1,000 generated programs as an
   unweighted stress score. Required protocol modes, concurrency, rate/loss,
   host service, area margin, and timing/routing margins remain unapproved.
   Do not call generated-program mapping counts product coverage. Keep I3C a
   protocol-neutral diagnostic unless the product contract makes its behavior a
   release requirement; no I3C-specific RTL is allowed.
5. **Improve generic fabric capability only against classified evidence.**
   Re-run compiler coverage and refusal classification against the frozen
   manifest. For a proposed resource change, show what workload gap it closes,
   its area/timing/routing cost, and why compiler placement can use it. The
   previously measured full-resource 3x6 and earlier 3x6 mixes failed
   timing/routing, so those exact implementations remain rejected; their
   compiler-only coverage is not proof of a viable physical candidate. New
   generic 16-active and 17-active 3x6 mixes are under matched PNR evaluation.
   A
   same-15-PE 3sh/7tc/2io/2logic screen maps 495/1,030 stress programs but only
   29/34 proposed named workloads (P10: 379/1,030 and 33/34), losing I2C,
   I3C, and three USB cases due to logic capacity. It is not promotable under
   the proposed screen; full results and placement proxies are in
   `experiments/physical_repair/candidate4_3x5_resource_mix_screen_20261204.json`.
   SRAM bandwidth changes require a workload showing measured SRAM contention;
   the current service experiment reports zero waits/conflicts.
6. **Jointly optimize regular geometry and locality.** Treat resource mix,
   function assignment, region geometry, SRAM/pad/stream anchors, and compiler
   placement as one candidate. P10 is the unconstrained control. Saved-ODB
   preflights for the current 16-active and 17-active 3x6 maps reject the
   current row/column hard-fence sizing heuristic at 0.85 cell/outside
   utilization limits; do not relaunch it as-is. Seed diagnostics found
   high-fanout configuration-data nets aliased under `cells[0]`; excluding
   those aliases reduced cell-0 assignments to 86,850/73,187 µm² for 16/17
   active. Corrected preflight still fails at 1.21 cell utilization for
   16-active and 1.20 cell / 1.10 outside for 17-active. Replace the sizing
   heuristic with an area-aware cell-to-region geometry search or another
   locality method, then compare against Anneal0-LR and P10 with
   identical workloads, flow, seeds, and source-to-placed-cell instrumentation.
   Report communication-weighted PE-centroid distance, region crossings,
   routed critical paths, congestion, region occupancy, and geometry
   regularity. Do not promote compiler-only distance estimates as physical
   locality.
7. **Select one candidate only after feasibility.** Run required RTL and
   gate-level top-pin workload checks, then the matched full physical flow and
   qualified foundry/electrical signoff on the exact final GDS. Require zero
   unresolved applicable violations and exceptions. Preserve rejected options
   and the feasible Pareto record; if no candidate meets every hard gate, report
   no selected candidate rather than relaxing the gate.

### Current checkpoint (2026-12-03 19:35 EST)

P10 exact-source replay `3013299` has zero configured detailed-route DRC,
KLayout DRC, and LVS findings on KLayout-streamout GDS SHA-256
`d3e9eba412a06bd332348a0e6644489c5e4816a6d6528f975d7125b5764fb269`. It still
has one antenna violation, one fanout violation, 28 GRT overflow units, Magic
DRC disabled, 22 abstract-extraction overlaps with the fatal gate disabled,
and IR results without source locations. Actual-GDS extraction `3013938`
failed its enabled overlap gate with 27 illegal overlaps plus six separate
missing-terminal extraction reports. Anneal0-LR `3013545` and exact-GDS Magic
DRC `3013847` are live; generic post-antenna repair `3013724`
is pending on their terminal states. This is not a tapeout-ready candidate.


The following live-check entries are historical snapshots from 2026-12-03
06:00 UTC; current P10/Anneal0 job state is recorded above. Earlier isolated-
repair jobs 3005660, 3005663 and 3005664 and their corrected signoff reruns
are complete and archived above. FIFO PNR job 3007372 has completed; the old
no-FIFO/CTS run statuses below are not current scheduler state.

### Live check (2026-12-03 06:00 UTC)

- Workflow 47009651096: GDS succeeded; GL failed before test execution on the
  stale assertion; precheck remained in progress.
- FIFO PNR 3007372 completed in 1h32m. Final metrics: 543,366 µm² stdcell,
  98,838.5 µm² SRAM, 53.155% total utilization; GRT overflow 28 (M2 5, M3 18,
  M4 5); DRT 0 after repair; 2 antenna pins/nets remain after 41 diode
  insertions; fanout 148, slew/cap 0; setup slack +1.477 ns slow and hold
  +0.253 ns fast; KLayout DRC 0; LVS 0; Magic DRC skipped; PDN findings 834;
  illegal overlaps 22. Full metrics are in
  `/scratch/wzhang20/eda/candidate4_fifo/src/runs/fifo/final/metrics.json`.
- Earlier candidate4 no-FIFO and FIFO precommit regressions failed at
  `streams_rx2` under the default poll. The mapping sends `recv0` to the SRAM
  writer and `recv1` to host-held shifter cell 9. Targeted fast polling passes
  with FIFO and overruns without it; SRAM waits/conflicts remain zero. This is
  a host-poll cadence plus finite-elasticity issue, not an injected 997-cycle
  delay or SRAM-bandwidth limitation.
- Candidate4 RTL smoke tests passed the eight images selected for GL; those
  are not gate-level results. The candidate-aware full precommit and its
  current CI rerun are recorded in the later update below.
- No candidate-4 physical result exists yet for a second SRAM endpoint,
  bank-paired endpoints, the expanded 3x6 fabric, or their combinations.

### Update (2026-12-03 06:50 UTC)

- Candidate branch commit `94bf5af` is pushed to
  `codex/candidate4-signoff-20261202`. Its host regression polls only the
  status/overrun byte(s) containing host-serviced cells; the original four
  register poll remains selectable with `SLOW_HOST_RX_POLL=1`.
- `make precommit` passed on this candidate source: lint/static checks passed
  and the pass-required compiled-image pin regression passed in 897.76 s. It
  includes `streams_rx2`, its 32-byte case, and tested rates through 3.571
  Mbaud. Two known experimental negative cases remain directly selectable
  with `CHIP_PROGRAM`: incomplete `i3c_sdr_target` and the measured
  4.167-Mbaud `streams_rx2_32_fast12` overrun. Neither is counted as product
  coverage or a passing test.
- Push-triggered CI runs for `94bf5af`: GDS run
  [47052852172](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852172)
  has started its GDS build; full test run
  [47052852186](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852186)
  and checks/docs jobs are running. CI results are pending.
- Earlier CI `47009651096` was superseded: its precheck was cancelled and its
  GL failed before test execution. The new workflow is the first with the
  corrected candidate-aware cell table and host-service regression.
- Matched no-FIFO PNR job `3007430` is in detailed-route optimization; the
  latest log reached 40% of its second optimization iteration. CTS clustering
  job `3007462` remains pending on that dependency.
- Targeted ECO antenna trial `3008033` is queued behind current whole-node
  resource allocation. It uses the completed FIFO detailed-route checkpoint,
  inserts diodes at the two reported residual sinks, and reroutes affected
  nets; its result remains unmeasured.

### Update (2026-12-03 07:00 UTC)

- Candidate CI for `94bf5af` is still in flight: GDS build
  [47052852172](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852172)
  and the pin-test workflow
  [47052852186](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852186)
  have not reached terminal status.
- The separate checks workflow failed after synthesis passed, when Verilator
  could not write `build/verilator/stream/Vstream_tb__Syms.cpp`; stream and
  memory tests did not run. Formal workflow
  [47052852193](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852193)
  failed in `setup-oss-cad-suite` (“Unable to get download URL”), before any
  proof ran. These are infrastructure/tooling failures, not passing checks or
  RTL counterexamples.
- Antenna ECO job `3008033` is terminal failure. LibreLane's
  `Odb.InsertECODiodes` rejected the config because `DIODE_CELL` is a bare cell
  name but the step expects `master/pin`; no ECO was inserted and no reroute
  was attempted. The platform LEF identifies the diode signal pin as `A`; a
  corrected `sg13cmos5l_antennanp/A` retry is running as job `3008043` on
  `tri0222`. Its route/signoff result is pending; do not count `3008033` as
  antenna repair.
- Matched no-FIFO PNR `3007430` remained running at 58m37s; CTS clustering
  `3007462` is still dependency-pending. Candidate-4 FIFO's existing physical
  result still has residual antenna, fanout, GRT overflow, PDN findings,
  waived overlaps and disabled Magic DRC, so no zero-exception signoff claim.
- Inspection of the FIFO post-route slow-corner `checks.rpt` classifies all
  148 max-fanout violations: 146 are CTS leaf clock-buffer outputs, with
  fanout 9–18 against limit 8; the other two are `wire4175/X` (fanout 12) and
  `fanout1210/X` (fanout 9). Slew and capacitance are both zero post-route.
  This makes the queued CTS-clustering comparison directly relevant, but the
  two non-clock violations also need explicit treatment. Do not treat “148” as
  148 independent datapath nets or infer that changing CTS alone will clear
  signoff.
- After correcting `DIODE_CELL` to `sg13cmos5l_antennanp/A`, ECO retry `3008043`
  passed `Odb.InsertECODiodes` and entered detailed routing of the two targeted
  nets; results are pending. No-FIFO control `3007430` is in detailed-route
  iteration 3 (70% at the latest log snapshot). CTS run `3007462` still waits
  on that control.
- Failed-only reruns of the infrastructure-stopped checks and formal
  workflows were triggered with `gh run rerun`: checks
  [47052852308](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852308)
  and formal
  [47052852193](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852193)
  ran again and failed at the same pre-test Verilator generated-file write
  and OSS CAD Suite download failures. The original GDS and test jobs remain
  in progress.

### Update (2026-12-03 07:23 UTC)

- Candidate test workflow [47052852186](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852186)
  completed successfully, including the compiled pin regression. Candidate
  GDS workflow [47052852172](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47052852172)
  remains in `Build GDS`; precheck/GL have not run yet. The failed-only
  checks/formal reruns are terminal failures again: synthesis passes before
  the same Verilator generated-file write failure, and formal setup cannot
  download OSS CAD Suite, so no formal proof executes.
- Antenna-ECO cleanup continuation `3008079` is now running from the routed
  checkpoint and skips only the `Odb.RemoveRoutingObstructions` step that
  failed after successful rerouting. Its downstream manufacturing, antenna,
  LVS and DRC checks are pending. No-FIFO `3007430` is in DRT iteration 3 at
  50% with 767 intermediate repair violations; CTS `3007462` remains queued
  behind it.
- The 3x6 stress-map count (911/1,030) is still compiler-only and has an
  ABI caveat: its selected PE map places a shifter at cell 16, but current
  4-bit word-network endpoint selectors use 15 as “none”. The selected 3x6
  arrangement cannot be assumed bitstream-encodable until endpoint fields are
  widened/repacked or shifter placement is constrained and all corpus maps
  are rerun. The existing `GROUP=2` RTL prototype also uses four-bit cell IDs;
  3x6 needs five-bit group and host parameter IDs, plus config/status map
  expansion. I started an isolated RTL implementation at
  `/tmp/protocol-emulator-fabric3x6-param` from commit `61db0c0` with those
  changes; synthesis screening is still running and no physical result exists.
- ECO retry `3008043` routed the two target nets successfully: its DRT output
  reports 0 final detailed-route DRC errors, 0 antenna nets/pins, 2,071,084
  wirelength units, and 543,377 µm² standard-cell area after inserting 79
  antenna cells. The flow then failed in `Odb.RemoveRoutingObstructions`:
  detailed routing had already removed a Metal3 obstruction that cleanup
  expected to find. Thus these are valid routed-stage metrics, not completed
  signoff. A continuation from the routed `state_out.json` that skips only
  this stale-obstruction cleanup was submitted as job `3008079`; downstream
  checks remain pending.
- Work remaining is substantive: close GDS/precheck/GL; repair and rerun ECO;
  complete the no-FIFO and CTS controls; rerun checks/formal on a functioning
  tool setup; classify product-weighted concurrent workload failures; and
  measure generic-resource and SRAM endpoint variants through synthesis and
  physical implementation. The 1,030 generated-program census is already
  classified as 379 mapped / 651 capacity failures, but it does not answer
  product coverage or physical feasibility. SRAM trace evidence currently
  shows no bank waits for the stream workload, so extra SRAM bandwidth has no
  demonstrated benefit yet.

## Status reconciliation (2026-12-03 08:35 UTC)

| Workstream | Current state | Remaining closure evidence |
|---|---|---|
| Candidate-4 CI | Fix commit `af68749` is pushed on `codex/candidate4-ci-repair`. The commit hook's full 32-image compiled-program regression passed (759 s). Fresh checks `47061419764`, docs `47061419725`, formal `47061419755`, and regular test `47061419667` all passed. The dedicated branch skips only a duplicate GDS build. Original candidate GDS `47052852172` remains in `Build GDS`. | Finish original GDS/precheck/GL and record each terminal state. |
| Candidate-4 physical | FIFO PNR `3007372`, matched no-FIFO `3007430`, CTS-6 `3007462`, and antenna ECO continuation `3008079` completed downstream flows. CTS-6 clears final max-fanout/slew/cap counts and reports positive all-corner setup/hold slack, but has +0.052 ns slow setup, 2 antenna nets/pins, 15 GRT overflow units, 834 PDN findings with the gate disabled, 22 waived Magic overlaps, and Magic DRC skipped. | Compare CTS-6 with base and retain only if the 52 ps setup margin is acceptable; repair antenna and resolve/enable PDN, overlap and Magic DRC gates. IO electrical/ESD/latch-up evidence is missing. No tapeout-ready/zero-exception claim. |
| Expanded generic fabric | Found and corrected the isolated 3x6 RTL's packed `GCELLS` constant: it decoded to invalid IDs 29 and 30 instead of ten intended windows. The corrected RTL passes both structural and standard synthesis checks. An ABI-compatible remap of the exact 1,030-program corpus maps 911, including all 30 singles, with 119 resource-only failures and zero routing failures; shifters are at cells 8, 10, 13 and 14. Its PDK-typical mapped area is 449,896.545 µm² versus 391,346.991 µm² for the matched older 3x5 `GROUP=2` RTL (+14.96%, SRAM macros excluded). This remains older RTL, not candidate-4, and has no physical result. | A candidate-4-native expansion and matched floorplan/route are still required for an apples-to-apples product result. |
| Regression-derived workload screen | New reproducible screen maps the 30 standalone programs plus four named generated concurrency cases: candidate 4 maps 33/34, generic 3x6 maps 34/34. The single candidate-4 resource refusal needs 6 timers and 7 merged timer/counters; 5 are available. All cases have zero routing failures. This suite is exploratory and unweighted; the four concurrency examples are not approved product requirements. | Replace/weight generated cases with actual product concurrency, rate, duration, and host-service requirements before making a product coverage claim. |
| Candidate-4 mapped area baseline | PDK-typical Yosys mapping of candidate-4 RTL at `af68749` reports 409,946.405 µm² standard-cell area (101,014.906 µm² sequential); SRAM is blackboxed. Exact script/log are archived at `experiments/physical_repair/candidate4_mapped_baseline_20261203/`. | This is a synthesis baseline only; compare a future candidate-4-native 3x6 under identical sources/tool/PDK, then floorplan and route. |
| Resource-failure census | The generated stress corpus is classified as 379 mapped / 651 capacity failures, with overlapping shortages. The regression-derived 34-case screen maps 33/34 on candidate 4 and 34/34 on ABI-safe 3x6; its only candidate-4 failure needs 6 timers and 7 merged timer/counters vs 5 available. | This first screen is unweighted and its four concurrency examples are generated, not product requirements. Weight named workloads using actual protocol, rate, duration, host service and concurrency assumptions before making product coverage claims. |
| SRAM and RX service | Traces show zero SRAM waits/conflicts; observed RX loss is host-service-limited. FIFO gives bounded elasticity with measured area/congestion/fanout cost. | Characterize product payload/rate/poll envelope. Keep SRAM bandwidth unchanged unless a required case shows bank contention or grant saturation. |
| Anneal0/locality | Not applied to active RTL. Historical flat/fenced attempts were inconclusive/failed; candidate 4 remains active placement. | Rerun corrected compiler placement on the same product suite, then compare locality and physical metrics before editing RTL cell order. |
| Protocol-agnostic/I3C | Generic compare/capture exists; current ENTDAA pin test returns only 5/8 identity bytes. | Diagnose capture/drive-turnaround sequence, finish ENTDAA plus private read/write, then repeat at GL using top-level pins. Mapping alone does not establish protocol support. |
| Other roadmap items | Hard-macro step 1 is complete; tile hardening/assembly remains unstarted. Qi/HDMI-CEC/SD coverage, px8/legacy cleanup, `circt/lab` retirement and KV260 Vivado/board results remain open. | These are separate scoped tasks; order them after candidate baseline and product requirements are settled. |

## Follow-up evidence (2026-12-03 09:10 UTC)

- A new candidate-4 GDS workflow was dispatched on the repaired CI branch at
  `af6874985e6310f33f6f528d496ac45b1e701261` as workflow
  [47071355054](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47071355054).
  It passed the two-bank configuration precheck and is building GDS; precheck
  and gate-level jobs depend on GDS completion. The older GDS workflow on
  `94bf5af` remains a separate, stale-source run.
- Candidate-4 CTS-clustering run `3007462` completed full downstream checks.
  Final standard-cell area is 544,768 µm², DRT and
  KLayout DRC are 0, LVS is 0, and max fanout/slew/cap counts are all 0.
  Slow-corner setup slack is +0.052 ns; fast-corner hold slack is +0.218 ns.
  Antenna remains 2 nets/pins; GRT overflow is 15 (M2 2, M3 10, M4 3), PDN
  reports 834 findings with its gate disabled, Magic reports 22 overlaps
  with that gate waived, and Magic DRC is skipped. This is not
  zero-exception signoff. The archived report is
  [`candidate4_cts6_3007462`](experiments/physical_repair/candidate4_cts6_3007462/).
- The isolated candidate-4-native 3x6 RTL now passes `make lint`,
  `make chip-synth-check`, and `make synth-check` with the route Yosys build.
  `info.yaml` and `test/Makefile` include its generated static interconnect.
  The actual Tiny Tapeout `VERILOG_FILES` list was also updated in the
  isolated physical runner; its first launch exposed that separate explicit
  source list and stopped at lint, then the corrected run `3008422` passed
  lint, Yosys synthesis and pre-placement checks and advanced through global
  placement, detailed placement, CTS and global routing into post-GRT repair.
  The run includes the two-byte RX FIFO, so it measures the combined
  fabric+FIFO variant. Its GRT reports 40 overflow units (M2 7, M3 28, M4 5),
  2,985,494 wire-length units, 318,141 vias, 599,227 µm² stdcell area, and 155
  max-fanout violations. The matched 3x5 FIFO control reports 28 overflow
  units (M2 5, M3 18, M4 5), 2,756,253 wire-length units, 282,174 vias,
  539,388 µm² stdcell area, and 146 max-fanout violations. Thus the combined
  variant adds 12 overflow units, 8.3% wire length, 12.7% vias, 11.1% GRT
  stdcell area, and 9 fanout violations. These are GRT metrics; detailed route
  and signoff are not complete. A matched 3x6 no-FIFO run `3008462` is live
  to isolate the generic fabric's physical delta.
  The compiler successfully placed the I3C image on this target (20 track
  segments, max route 2 hops), but the chip-pin regression still fails
  identically at ENTDAA: it returns `12 34 56 78 9A FF FF FF` and NACKs on
  the fourth byte. Thus the extra generic resources improve capacity but do
  not establish I3C behavior. The pin failure remains unresolved at the
  generic event/service or protocol-sequencing level; diagnose it before
  proposing any reusable fabric/compiler fix. Do not add I3C-specific RTL.
  All 30 standalone compiler regression programs also build against the new
  contract with zero build failures. The top-level-pin RTL regression passed
  all 28 nonexperimental programs in 813.06 s, including UART, SPI, I2C,
  Ethernet, JTAG, PS/2 and USB. I3C and fast12 were excluded by the existing
  test policy; I3C remains a separate failing test as recorded above. The
  result XML is archived in
  `experiments/physical_repair/candidate4_3x6_mapped_20261203/`.
- The matched PDK-typical mapped-area comparison reports 460,919.8188 µm²
  standard cells for candidate-4-native 3x6 with the two-byte RX FIFO, versus
  409,946.4054 µm² for candidate 4 with the same FIFO (+12.43%); sequential
  area is 106,942.5504 µm² versus
  101,014.9056 µm². SRAM macros are blackboxed in both. Script, log, and input
  hashes are in
  `experiments/physical_repair/candidate4_3x6_mapped_20261203/`. This is a
  pre-route area gate only; placement,
  congestion, timing, and signoff remain unknown.

The next physical decision still requires a candidate-4-native 3x6 floorplan
and full route against the candidate-4 baseline, with matching constraints and
all signoff checks enabled. In parallel, debug I3C as a pin-level behavior
problem and define the required product workload envelope; neither broader
mapping coverage nor a clean GDS build substitutes for those gates.

The compiler study now has a controlled experiment table in
`protocol-emulator-compiler/experiments/arch_study/EXPERIMENTS_NEXT.md`.
For each A/B pair, hold source, PDK, constraints, tool versions, seed and
workload fixed; vary one architecture axis; record the exact input revision
and completed flow stages. A queued job is not a measurement. Close the
candidate baseline first, screen generic fabric and RX service independently,
route each winner against the same baseline, and combine only measured
winners before full signoff. Current data is enough to reject an SRAM
bandwidth change for the traced workload, but not enough to select a larger
fabric or claim complete protocol support or tapeout readiness.

### Current experiment ledger (2026-12-03; supersedes older pending notes)

Candidate-4 CTS-cluster job 3007462 is complete. Its archived report shows 0
final fanout/slew/cap violations, +0.0517 ns slow setup, +0.2177 ns fast hold,
routed/KLayout DRC 0 and LVS 0, but 2 antenna findings, 15 GRT overflow units,
834 PDN findings with the gate disabled, 22 Magic overlaps with the overlap
gate disabled, and Magic DRC skipped. Follow-up full-rule Magic `drc(full)`
job 3008689 completed and reported 116,191 raw boxes, all localized inside the
two SRAM macro placement rectangles. The checked-in configuration explicitly
disables Magic DRC for the hardened SRAM's LEF-abstract integration and keeps
KLayout DRC enabled as physical DRC signoff; the macro README records the
known LEF OBS/GDS geometry difference. This is the project's explicit Magic
exception, not proof of external foundry qualification or zero-exception chip
signoff. Candidate-4 CI
workflow 47071355054 now has GDS and GL test green; Tiny Tapeout precheck is
still running. Older workflow 47052852172 uses stale source `94bf5af` and is
not authoritative.

The candidate-4-native 3x6 physical matrix has two independently matched rows:

| Variant | Run | State and result |
|---|---:|---|
| 3x6 fabric + 2-byte RX FIFO | 3008422 | Completed all configured stages. Final stdcell area 604,651 µm² (+11.3% vs matched 3x5+FIFO); GRT 40 overflow / 2,985,494 µm / 318,141 vias; detailed route 2,218,712 µm / 331,783 vias, DRT 0, KLayout DRC 0, LVS 0. Slow setup WNS −1.605 ns with 43 violations; fanout 157; antenna 3; PDN 834 and overlaps 22 with gates disabled; Magic DRC skipped. ECO attempt 3008893 failed at flow setup (custom step missing); retry 3008905 inserted diodes and completed reroute but stopped on stale obstruction cleanup. Continuation 3008924 is queued, skipping only that cleanup. Full report: [`candidate4_3x6_fifo_3008422`](experiments/physical_repair/candidate4_3x6_fifo_3008422/). |
| 3x6 fabric, no FIFO | 3008462 | Completed all configured stages. GRT: 22 overflow (M2 4, M3 16, M4 2), 3,032,352 µm wire, 319,512 vias, 601,786 µm² stdcell area. Matched candidate-4 no-FIFO GRT is 13 / 2,741,522 / 282,027 / 537,736 µm²: +9 overflow, +10.6% wire, +13.3% vias and +11.9% final cell area. Detailed-route DRC, KLayout DRC and LVS are 0; slow setup WNS is −2.070 ns with 51 violations, max fanout 153, slow slew 9, 4 antenna violations, 834 PDN findings and 22 Magic overlaps with their gates disabled; Magic DRC was skipped. Not clean signoff. |
| 3x6 synthesis area | archived | 460,919.8188 µm² vs candidate-4 3x5 FIFO 409,946.4054 µm² (+12.43%); SRAM macro blackboxed. Synthesis only. |

GRT comparisons and first-pass detailed-route category counts are archived in
[`route_early_metrics.md`](experiments/physical_repair/candidate4_3x6_mapped_20261203/route_early_metrics.md).

Top-level RTL pin tests pass for 28 nonexperimental 3x6+FIFO programs. The
matched no-FIFO build passes all 27 regular selections and both additional
fast functional images (29 pass); across its 34 compiled images the only
failures are the known 4.167-Mbaud receive overrun and I3C. No-FIFO I3C fails
identically to FIFO, returning only 5/8 ENTDAA identity bytes. The 32-byte
RX2/TX1 rate checks pass at 2.500, 3.125 and 3.571 Mbaud and fail at
4.167 Mbaud. At 50 MHz, the SPT `FAST` values 20/16/14/12 mean 2.500/3.125/
3.571/4.167 Mbaud respectively. Matched 3x6 no-FIFO tests have the same
pass/fail pattern, with the 4.167-Mbaud overrun occurring sooner (32.18 us vs
46.58 us with FIFO). This is a four-point deterministic RTL sweep, not a
maximum-rate or silicon-throughput claim. Logs and corrected summary are in
`experiments/physical_repair/candidate4_3x6_mapped_20261203/`. Earlier SRAM
traces show zero bank waits/conflicts, so SRAM-port/bandwidth changes remain
unsupported by evidence; host-held RX service is the observed loss mechanism.

What is closed and what remains:

1. **Closed evidence:** classify the 1,030 generated stress designs (379 map,
   651 resource-only capacity failures; not 641); isolate failure combinations;
   apply candidate 4; map 911/1,030 with corrected 3x6; pass 3x6 lint/synthesis
   and the 28-program pin suite; complete both matched candidate-4-native 3x6
   physical rows; verify zero SRAM wait/conflict cycles; run an initial host
   host-start-delay slice at 3.571 and 4.167 Mbaud.
2. **Still required for this decision:** finish CI Tiny Tapeout precheck; complete
   and assess targeted antenna ECO 3008905; close all signoff exceptions with
   required checks enabled or qualified dispositions; get an approved,
   product-weighted workload/rate/service contract; extend host RX testing
   across payload lengths, cadence, phases and GL; debug I3C ownership,
   turnaround, full ENTDAA and private transfers; decide whether FIFO elasticity
   is required despite the 3x6 area/timing/congestion cost.
3. **Separate roadmap work:** harden/assemble tile macros; close Qi, HDMI-CEC
   and SD coverage; remove px8/legacy and retire `circt/lab`; complete KV260
   Vivado/board work; revisit `anneal0` only as a corrected-compiler,
   representative-workload locality experiment. `anneal0` is not the active
   RTL arrangement; candidate 4 is.

The controlled comparison matrix and acceptance criteria remain in the
compiler repository's `experiments/arch_study/EXPERIMENTS_NEXT.md`. The matrix
must be completed before claiming physical fit or tapeout readiness.

The host-service start-delay sweep is archived at
[`experiments/stream_service/phase_sweep`](experiments/stream_service/phase_sweep/README.md):
all eight offsets pass at 3.571 Mbaud (`FAST=14`); at 4.167 Mbaud
(`FAST=12`) offsets 0–80 overrun and 100–140 pass. Rate is `50 MHz / FAST`,
where `FAST` is the peer and shifter bit period. At `FAST=12`, the 140-cycle
sample exceeds one 120-cycle 8N1 byte interval. Every SRAM trace, including
failing points, has zero waits and conflicts. This confirms start-delay
sensitivity for this test setup; it does not define a product rate limit or
justify more SRAM bandwidth. The initial one-byte polling delay is optional,
and GL/default regressions leave it unset.

### Update (2026-12-03 11:18 UTC): experiment backlog and live state

- The compiler study now has an executable P0–P9 backlog in
  `protocol-emulator-compiler/experiments/arch_study/EXPERIMENTS_NEXT.md`.
  It specifies matched controls, required measurements and stop/go gates for
  CI/signoff, 3x6 resources, product workloads, host RX service, SRAM, I3C,
  `anneal0`, and manufacturing closure. The product workload is still an
  explicit input gap: the 30 standalone regressions and four synthetic mixes
  are not a product-approved concurrency/rate contract.
- At 11:17 UTC, candidate-4 CI workflow `47071355054` remained in GDS build;
  its two-bank configuration precheck had passed. Precheck and GL were not
  yet terminal.
- Physical jobs `3008422` (3x6+FIFO) and `3008462` (3x6 no-FIFO) remained live.
  FIFO DRT optimization's latest log showed 9,068 intermediate violations;
  no-FIFO had reached GDS streamout/LEF generation. Neither had completed
  downstream signoff at this check. Intermediate route counts and partial
  streamout are not final physical results.
- SRAM bandwidth remains a no-change decision unless a required workload
  demonstrates bank waits/conflicts or grant saturation. Current measured
  traces show none. The follow-up is to characterize host-service rate,
  payload length, poll cadence and phase before attributing losses to SRAM.
- The experiment plan now separates a second generic stream endpoint from a
  macro-bandwidth change. The former may bypass host-held staging or improve
  bank placement without increasing a bank's one-request-per-cycle limit;
  the older `STREAMS2` prototype has +5% area and negative setup/hold slack
  on a different group-switch RTL, so it is only a hypothesis for candidate 4.
- Separate roadmap items remain open: tile/macro assembly, Qi/HDMI-CEC/SD,
  legacy/compiler cleanup and KV260 board work. They are not silently
  completed by the current fabric experiment.

### Update (2026-12-03 11:22 UTC): capacity-only resource trade screen

- Added a reproducible sweep in the compiler repo using the exact 1,030
  per-program demand records. With CRC reserved and an 18-PE total budget,
  the best tested generic mix is the current 3x6 allocation (4 shifters,
  7 timer/counters, 3 IO, 3 logic): 911 capacity-feasible programs.
  Same-size mixes with five shifters map 732 (reduce logic to 2), 803
  (reduce IO to 2), or 493 (reduce timers to 6). Thus taking a scarce timer,
  IO or logic slot for a fifth shifter is not supported by this stress census.
- A hypothetical 19-PE mix with one more shifter reaches a 961-program
  capacity ceiling; a 21-PE mix reaches 1,030. Both exceed the current 3x6
  slot budget and are only axis-capacity counts, with no ABI, routing, RTL,
  area or physical evidence. Reproducible inputs and output are in
  `protocol-emulator-compiler/experiments/arch_study/resource_mix_trade.py`
  and `resource_mix_trade_results.json`.
- At 11:20 UTC, CI GDS and both candidate-4-native 3x6 physical jobs remained
  live. The FIFO route was at 90% of an optimization pass with 4,990
  intermediate violations; the no-FIFO flow was still in its Magic/PDK rule
  tables. These remain in-progress evidence, not terminal results.

### Update (2026-12-03 11:26 UTC): no-FIFO 3x6 physical result

- Job `3008462` completed all 87 configured LibreLane stages, exit 0. The
  detailed-route checker, KLayout DRC and LVS are clear. The row is still a
  physical failure: slow setup WNS −2.070 ns with 51 violations; max fanout
  153; slow-corner slew 9; four antenna nets/pins remain after 31 diode
  insertions. PDN reported 834 findings with its gate disabled; 22 Magic
  overlaps have their gate disabled; Magic DRC was skipped. Flow completion
  is not a signoff pass.
- Against matched candidate-4 3x5 no-FIFO, final stdcell area is 601,786 vs
  537,736 µm² (+11.9%); GRT overflow 22 vs 13; wire 3,032,352 vs 2,741,522
  µm (+10.6%); vias 319,512 vs 282,027 (+13.3%). This is direct evidence
  that the current 3x6 implementation does not fit the same physical target
  as configured, despite zero routed DRC/KLayout DRC/LVS findings.
- Full artifacts are archived in
  `experiments/physical_repair/candidate4_3x6_nofifo_3008462/`; the route
  progress table is updated in `candidate4_3x6_mapped_20261203/route_early_metrics.md`.
- At 11:25 UTC, job `3008422` remained active in stubborn-tile DRT repair;
  its latest intermediate count was 17. CI workflow `47071355054` remained
  in GDS build. The FIFO variant and CI gate-level results remain open.

### Update (2026-12-03 11:31 UTC; corrected 11:35 UTC): matched route stages

- FIFO 3x6 job `3008422` completed its first DRT route with 0 violations
  (2,218,696 µm wire; 331,555 vias). Post-processing then found 38 antenna
  nets/pins, inserted 39 diodes, and started a second detailed-route pass.
  At 11:38 UTC that antenna-repair reroute reached 30%, with 875 intermediate
  violations. Counts fluctuate during repair. Neither final reroute nor
  downstream signoff is complete; the first-pass zero must not be treated as
  closure.
- Verified the physical FIFO/no-FIFO 3x6 pair is controlled: their 427-key
  resolved LibreLane configs are identical and the source manifests differ
  only in `tile_shifter.v` plus the job launcher script. Final row deltas can
  therefore be attributed to the FIFO RTL when both flows finish.
- No-FIFO 3x6 job `3008462` is complete and archived. Its 51 slow-corner
  reg-to-reg setup violations share the worst launch register at
  `fabric.cells[7].crc.tile.core.additive`; the worst endpoint is
  `fabric.rd_left[0]` at −2.070 ns. Matched 3x5 no-FIFO is +0.170 ns with zero
  setup violations. The path context is saved in `slow_max.rpt` and the
  mapped netlist/report bundle; placement/locality is a candidate follow-up,
  but the timing failure is not yet attributed solely to PE count.
- KLayout DRC 0 and LVS 0 on the no-FIFO row do not waive its 4 antenna
  violations, 153 max-fanout violations, 9 slew violations, 834 ungated PDN
  findings, 22 ungated Magic overlaps, or skipped Magic DRC. This row does not
  meet the physical target as configured.

### Update (2026-12-03 11:39 UTC): matched-run control and reroute progress

- Input hash manifests for the 3x6 FIFO job `3008422` and no-FIFO job
  `3008462` contain the same 37 entries. Only `src/tile_shifter.v` and
  `run_3x6.sbatch` differ. Their resolved LibreLane configs have 427 keys and
  compare identical. This validates the FIFO physical A/B control.
- The FIFO post-antenna DRT reroute has completed its second detailed-route
  pass with 0 violations; `Checker.TrDRC` passed at 11:42 UTC. Post-route
  antenna recheck and downstream checks are now running. This is not yet
  final signoff. CI workflow `47071355054` remains in GDS build.

### Antenna ECO downstream result (job 3008079)

Continuation from the corrected detailed-route checkpoint exited 0 after
skipping only the stale `Odb.RemoveRoutingObstructions` cleanup. The report
sequence completed antenna check, routed DRC checker, disconnected-pin and
wirelength checkers, RC extraction, post-PnR STA, IR-drop report, GDS/LEF
streamout, KLayout DRC, Magic SPICE extraction, illegal-overlap checker,
Netgen LVS and setup/hold/slew/cap checkers. Results: 0 antenna violating
nets/pins; 0 routed DRC errors; KLayout DRC count 0; LVS differences/errors 0;
setup/hold/slew/cap violation counts 0. Slow-corner setup slack is +1.478 ns;
fast-corner hold slack is +0.253 ns. This is a full downstream check run for
the antenna ECO layout, not the untouched candidate baseline.

Open exceptions remain: max-fanout count 148 at each reported corner; global
route overflow is inherited from the checkpoint (28 units); power-grid
checker reports 834 findings (340 VGND, 494 VPWR) with
`ERROR_ON_PDN_VIOLATIONS=false`; Magic DRC is disabled (`RUN_MAGIC_DRC=false`);
Magic reports 22 illegal overlaps and `ERROR_ON_ILLEGAL_OVERLAPS=false`.
The configured manufacturability report says antenna/LVS/DRC passed, but does
not include enabled Magic DRC or a clean PDN gate. Cell area is 543,377 µm²
(including 79 antenna cells, 430.0 µm²), macro area 98,838.5 µm² and
utilization 53.156%. Primary artifacts are under
`/scratch/wzhang20/eda/candidate4_fifo/src/runs/antenna_eco_finish/final/`
and the Slurm stdout is `antenna_eco_finish.log`.
The copied evidence bundle is archived in
[`experiments/physical_repair/candidate4_fifo_antenna_eco_3008079/`](experiments/physical_repair/candidate4_fifo_antenna_eco_3008079/).

### Matched FIFO / no-FIFO physical comparison (jobs 3007372 and 3007430)

The no-FIFO control completed successfully. Normalized resolved LibreLane
configs match exactly, and the RTL source trees differ only in
`src/tile_shifter.v`, isolating the two-byte RX FIFO change. The FIFO adds
5,630 µm² standard-cell area (+1.047%), 0.466 percentage points total
utilization, 12,912 detailed-route wire units (+0.627%), and six max-fanout
violations. Global-route overflow rises from 13 (M2 1, M3 9, M4 3) to 28
(M2 5, M3 18, M4 5). Worst slow setup slack improves by 1.307 ns, from
+0.170 ns to +1.477 ns; fast hold improves from +0.229 ns to +0.253 ns.
Both runs have zero routed DRC, KLayout DRC, LVS, slew and capacitance
violations; before the antenna ECO, residual antenna findings are one net/pin
without FIFO and two with FIFO. Both still report 834 PDN findings and 22
Magic overlaps with those gates disabled/waived.

On the matched candidate-4 3x5 physical A/B, fast-polled 32-byte traffic
overran at 4.167 Mbaud with FIFO; the separate 3x6 pin A/B also overran at
4.167 Mbaud with and without FIFO, while both 3x6 variants passed the tested
2.500-Mbaud point. The no-FIFO variant overran sooner at 4.167 Mbaud. These
are different fabric sizes and are not a controlled throughput comparison
between 3x5 and 3x6. Slow 32-byte polling still overruns with the
3x5 FIFO. The FIFO passes the finite 8-byte slow-service case and provides
two bytes of elasticity. Current evidence supports a timing-margin/burst
buffer trade, not a universal sustained-throughput claim. Keep it only if
burst elasticity is required and congestion/fanout are repaired. Full metrics
and GRT logs are archived in
[`experiments/physical_repair/candidate4_fifo_vs_nofifo_3007372_3007430/`](experiments/physical_repair/candidate4_fifo_vs_nofifo_3007372_3007430/).

### Live run check (2026-12-03 10:37 UTC)

- Slurm confirms candidate-4-native 3x6+FIFO route `3008422`, matched 3x6
  no-FIFO route `3008462`, and the full-rule Magic DRC retry `3008689` are all
  still running. The latest 3x6 route logs remain in detailed-route
  optimization; intermediate violation counts are not final DRC results.
- Magic has loaded the archived candidate-4 CTS6 GDS and entered `drc(full)`.
  It has scanned 415,000 database uses so far; the report is still empty, so
  there is no Magic DRC pass/fail result yet. Its two-hour Slurm allocation is
  active.
- CI workflow `47071355054` is still building GDS. The two-bank placement
  precheck passed; GDS, Tiny Tapeout precheck and GL outcomes are not complete.
- The previous 06:00 UTC snapshot and remaining-work list should be read with
  this live state. All current runs are measured work in progress, not
  completed physical/signoff evidence.

At 10:39 UTC, Slurm still reported all three jobs active and their batch steps
were consuming CPU. The 3x6+FIFO log shows DRT optimization pass one completed
at 18,643 violations and pass two started (10%); the no-FIFO log shows pass
one completed at 19,386 and pass two at 60% (19,230). Magic is still scanning
the GDS; its report remains empty. These counts are repair-stage congestion/
DRT violations; only completed downstream checks establish final route and
signoff status.

The 10:42 UTC check confirms the same jobs are still active and CPU-consuming.
The no-FIFO route has advanced to 70% of pass two (19,230); the FIFO log has
not yet emitted another optimization checkpoint. Magic remains at the GDS
load/use scan with no report output. CI GDS is still in progress.

At 10:44 UTC, no-FIFO DRT pass two reached 80% at 18,738 violations; FIFO
pass two reached 20% at 18,643. Magic remained active at the same GDS scan
checkpoint, with an empty report. No final route/signoff status is available.

At 10:45 UTC, FIFO DRT pass two reached 30% at 18,304 violations. Magic
advanced to loading the DRC CIF style after the GDS scan; its report remains
empty. No-FIFO remains active at 80% of pass two (18,738). CI is still
building GDS.

At 10:47 UTC, no-FIFO DRT pass two reached 90%, still at 18,738 violations.
The FIFO route and Magic DRC remained active without a later checkpoint; CI
GDS remained in progress.

At 10:49 UTC, FIFO DRT pass two reached 40% at 18,304 violations. No-FIFO
remains active at 90% (18,738); Magic remains active loading the DRC CIF style
without producing its report, and CI GDS remains in progress.

The 10:49 UTC no-FIFO log subsequently completed pass two at 18,379 violations
and started pass three; it emitted a new detailed-route wire total of
2,262,977 µm and 322,112 vias. This is a routing iteration checkpoint, not
the final detailed route or downstream signoff result. FIFO remains in pass
two at 40% (18,304).

At 10:51 UTC, no-FIFO pass three reached 10% and still showed 18,379
violations. FIFO remains in pass two at 40%; Magic DRC remains active in CIF
style loading with an empty report, and CI GDS remains in progress.

### Full-rule Magic DRC result (job 3008689)

The two-hour retry completed in 35m49s with exit 0 on the archived candidate-4
CTS6 final GDS. Magic `drc(full)` reported 116,191 raw bounding-box markers;
the report says this raw count should be divided by 3 or 4 when interpreting
violations. The leading categories are 61,440 Metal2 minimum-area markers
and 51,916 generic layer-overlap markers. Other groups: 1,156 tie-diffusion
extension, 902 SRAM N-diffusion/N-well spacing, 576 subcell layer-overlap,
147 SRAM contact-overlap and 54 contact-overlap markers. The full report and
invocation are archived in
[`experiments/physical_repair/candidate4_cts6_magic_drc_3008689/`](experiments/physical_repair/candidate4_cts6_magic_drc_3008689/).
Same-deck standalone SRAM job 3008790 reported 58,088 raw markers. A region
comparator shows all full-chip marker centers inside the two SRAM macro
rectangles; this is CTS6 evidence, not a DRC result for the active 3x6 routes
or current CI GDS. The repo explicitly disables Magic DRC for this hardened
SRAM's LEF-abstract integration and keeps KLayout DRC enabled for physical
DRC signoff. This is the documented project policy; external qualification
is a separate question, and unrelated chip-level physical findings remain.

At 11:03 UTC, the no-FIFO 3x6 DRT log had reached the seventh stubborn-tile
iteration at 60% with 38 violations; the FIFO route was at pass two, 80%,
with 17,891. Both are still in routing, not final DRC. CI GDS remains in
progress; the isolated SRAM Magic run `3008790` has started.

The no-FIFO flow subsequently completed an initial detailed route with zero
DRT violations (2,256,972 µm wire, 332,315 vias), then found 30 antenna nets
and pins in post-processing. It inserted 31 diodes and began an antenna repair
reroute; downstream physical checks are still running.

At 11:09 UTC the no-FIFO antenna-repair detailed reroute had started. The FIFO
route completed its second optimization pass at 17,336 DRT violations and
started pass three. At 11:10 UTC its third pass reached 10%; the no-FIFO
antenna reroute reached 60% with 339 repair violations. Both physical jobs
remain active; CI GDS is still running.

At 11:12 UTC FIFO pass three reached 30% with 13,455 violations. The no-FIFO
antenna reroute completed its initial route and reached 30% of its first
optimization pass with 591 violations. CI GDS remains in progress.

At 11:14 UTC no-FIFO reached 90% of antenna-reroute optimization pass one,
with 230 violations; FIFO reached 40% of pass three at 13,455. Both physical
jobs and the CI GDS build remain active.

The standalone SRAM Magic run `3008790` completed in 1m02s and reports 58,088
raw markers. A region comparison against the full-chip report finds all
116,191 full-chip marker centers inside the two SRAM footprints; rule counts
are exactly 2x the standalone macro for four categories and within +4/+11
boxes for the two SRAM-specific categories. This localizes the Magic findings
to the hard macros. The checked-in flow config explicitly disables Magic DRC
for the hardened SRAM's LEF-abstract integration and uses KLayout DRC as the
configured physical DRC signoff; the macro README documents the known OBS/GDS
geometry difference. This is the local Magic exception, not external
qualification evidence or zero-exception chip signoff. Both full and macro-
only raw reports, hashes and the reproducible comparator are archived under
`experiments/physical_repair/{candidate4_cts6_magic_drc_3008689,sram_macro_magic_drc_3008790}/`.
This remains an open signoff disposition, not a zero-exception pass.

### Update (2026-12-03 12:05 UTC): CI evidence, completed 3x6 routes, and service phases

- CI workflow `47071355054` completed its GDS build and gate-level pin suite
  successfully. Tiny Tapeout precheck is still running. The exact CI GDS
  artifact is archived at
  [`candidate4_ci_47071355054`](experiments/physical_repair/candidate4_ci_47071355054/).
  It has 89 GRT overflow units, 3 antenna pins, 150 fanout violations,
  971,490 PDN findings with the gate disabled, 44 overlaps with the gate
  disabled, and Magic DRC skipped. Setup WNS is +1.201 ns, routed DRC and
  KLayout DRC are zero, LVS is zero, but this is not zero-exception signoff.
  Full-rule Magic DRC job `3008922` is queued for this exact GDS hash.
- Candidate-4-native 3x6+FIFO job `3008422` completed all configured stages.
  Its full result and GDS are archived at
  [`candidate4_3x6_fifo_3008422`](experiments/physical_repair/candidate4_3x6_fifo_3008422/).
  It adds 11.3% stdcell area and 12 GRT overflow units versus matched 3x5+FIFO;
  slow setup is −1.605 ns with 43 violations, fanout 157, and antenna 3.
  Routed DRC, KLayout DRC, LVS and hold pass. PDN/overlap gates are disabled
  and Magic DRC is skipped. No-FIFO 3x6 job `3008462` also completed with
  −2.070 ns setup, 51 violations and the same disabled/skipped gate classes.
- The first targeted antenna ECO failed at flow setup because it omitted the
  custom step registration. Corrected run `3008905` inserted the three
  diodes and rerouted, then failed because the cleanup step could not find a
  stale obstruction. Continuation `3008924` is queued from the resulting DRT
  checkpoint and skips only that cleanup step; no ECO signoff result exists yet.
- Full-rule Magic DRC jobs `3008919` (3x6+FIFO), `3008921` (3x6 no-FIFO) and
  `3008922` (candidate-4 CI GDS) are queued/running to measure the checks
  omitted by `RUN_MAGIC_DRC=false` in the PNR configurations.
- The added host start-delay sweep covers offsets 0–140 clocks in 20-clock
  steps. For the 3x5 FIFO contract, all offsets passed at 3.571 Mbaud
  (`FAST=14`); at 4.167 Mbaud (`FAST=12`), offsets 0–80 overran and 100–140
  passed. The latest start delay is beyond one 120-cycle 8N1 byte interval.
  Every SRAM trace, including
  failures, had zero waits/conflict cycles. This is host-schedule sensitivity,
  not an SRAM-bandwidth result or supported product-rate claim. Raw inputs,
  logs and summaries are archived at
  [`phase_sweep`](experiments/stream_service/phase_sweep/README.md).
- Decision remains no-go for adopting 3x6 as implemented and no-change for
  SRAM bandwidth. The remaining required evidence is terminal Tiny Tapeout
  precheck, ECO disposition, full Magic reports, and a product-approved
  workload/service contract. `anneal0`, I3C behavior and separate roadmap
  work are still open and are not implied complete by these results.

### Live check (2026-12-03 12:13 UTC): follow-through and experiment closure

- CI workflow `47071355054` remains in progress only because Tiny Tapeout
  precheck job `144229014356` is still running. GDS, the GL job, and viewer
  succeeded. GitHub does not expose the active precheck log yet.
- Slurm confirms `3008919` is actively running full-rule Magic DRC on the
  candidate-4-native 3x6+FIFO GDS; its report has not reached the archive yet.
  Job `3008924` is also active and has reached Magic GDS streamout after its
  antenna-ECO continuation. Its downstream report set is not yet available.
  Jobs `3008921` and `3008922` remain pending behind those runs.
- These are verified live jobs, so do not restart or infer a result from an
  empty/incomplete report. The CI precheck and standalone DRC/ECO results are
  still open.
- Remaining non-signoff experiments are not optional for an architecture
  decision: (a) define a product-weighted concurrency corpus and required
  service/rate contract, then rerun resource classification on it; (b) compare
  current placement, `anneal0` locality, and candidate-4 locality with the same
  compiler and corpus; (c) prototype generic resource mixes only after mapping
  identifies the product-relevant bottleneck, and physically route the best
  viable mix; (d) test SRAM endpoint/bandwidth changes only with a workload
  that demonstrates bank wait/conflict cycles; and (e) complete I3C capability
  tests across assignment, bus ownership/turnaround, sampling, framing,
  transfers, and rate at RTL and gate level. The current generated corpus,
  phase sweep, and map-only I3C evidence do not close those requirements.

At 12:15 UTC, Slurm still reports `3008919` (3x6+FIFO full Magic DRC) and
`3008924` (3x6+FIFO ECO continuation) as running; `3008921` and `3008922` are
still dependency-pending, and CI precheck remains in progress. The ECO log has
advanced through Magic streamout into IHP DRC connectivity derivations. The
standalone Magic job has entered `drc(full)` but its report remains empty, so
neither has a reportable terminal result yet. Do not treat that empty report
as a zero-marker result.

### ECO GDS full-rule Magic coverage

The resumed ECO flow explicitly gates `Magic.DRC` off, so its otherwise
complete route/GDS result would not cover full-rule Magic. I copied its
streamout GDS into
[`candidate4_3x6_fifo_antenna_eco_3008924`](experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/)
and recorded SHA-256
`20327194c1e2706e037fd7fdfdc22d3c2527bb90c395aff1f3e8be8605858038`.
Standalone full-rule Magic job `3008952` is now running on that exact GDS;
invocation files and the GDS archive are preserved alongside the result.

At 12:18 UTC, CI precheck remains in progress. `3008924` is still running its
ECO post-route checks; its log is now in KLayout DRC after the Magic DRC gate
was skipped. ECO Magic job `3008952` has loaded the ECO GDS, entered `drc(full)`
and scanned 105,000 database uses; no report yet. Original 3x6+FIFO Magic
job `3008919` remains active in `drc(full)` after scanning 460,000 uses; the
report is still empty. `3008921` and `3008922` remain pending. These are
active measurements, not terminal DRC outcomes.

### Independent resource-failure reconciliation (2026-12-03 12:19 UTC)

I recomputed the candidate-4 failure partition from all 651 per-program rows in
`../protocol-emulator-compiler/experiments/arch_study/resource_failure_classification.json`.
The exact combinations sum to 651: TC-only 374, TC+IO 158, SH-only 50,
SH+TC 11, and SH+TC+IO+logic 58. Recomputed overlapping axes are TC 601,
IO 216, shifter 119, and logic 58. A direct capacity count on the 1,030
program-demand records independently gives 379 mapped for candidate 4 and
911 for the 3x6 4-shifter/7-TC/3-IO/3-logic mix. This confirms the earlier
651 count and corrects the historical 641 figure. These are resource
capacity classifications; the physical routing/timing failures of 3x6 are a
separate result.

At 12:20 UTC the ECO KLayout DRC is actively evaluating angle and via rules;
Slurm still reports `3008924` active. Both standalone Magic jobs also remain
active. The ECO-GDS Magic scan has read through at least 105,000 uses; the
original 3x6+FIFO scan remains after its 460,000-use load checkpoint and is
consuming CPU in full-rule DRC. CI precheck remains active. No report is
terminal yet.

### ECO interim STA/antenna checkpoint (2026-12-03 12:21 UTC)

Job `3008924` has completed its OpenROAD post-route STA and antenna stages,
although the flow remains active in KLayout DRC. Its antenna report now shows
zero net and pin antenna violations after the ECO. Timing remains materially
failing: slow setup WNS −1.6047697 ns, TNS −39.8102753 ns and 43 setup
violators; fast hold slack is +0.2137887 ns with no hold violators. Thus the
ECO fixes the antenna ratios but does not recover setup timing. Copied the
source reports into
[`candidate4_3x6_fifo_antenna_eco_3008924/interim_reports`](experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/interim_reports/);
KLayout DRC, LVS, Magic DRC, PDN/overlap and final-flow status remain open.

### Completed antenna ECO continuation (2026-12-03 12:24 UTC)

Job `3008924` completed exit 0 after Stage 89. The final reports/GDS are
archived at
[`candidate4_3x6_fifo_antenna_eco_3008924`](experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/).
The ECO clears antenna (0 violating nets/pins; 39 diodes), detailed-route DRC
(0), KLayout DRC (0), LVS (0), and fast hold (+0.21379 ns, no violations).
It does not fix timing: slow setup WNS −1.60477 ns, TNS −39.81028 ns, 43
violations. Area is 604,667 µm²; fanout violations 157, slew 0; Magic overlap
checker still reports 22. Magic DRC is gated off, and this continuation does
not report a PDN violation count. The standalone full-rule Magic job `3008952`
is still active against the ECO Magic GDS; original 3x6+FIFO Magic job
`3008919` is active; no-FIFO/CI Magic jobs `3008921`/`3008922` remain pending.
CI workflow `47071355054` precheck is still active. This ECO is not a
signoff-ready result while setup, fanout, overlap, Magic DRC and PDN remain
open.

The original 3x6+FIFO Magic job `3008919` was matched by SHA-256 to the GDS
already archived from job `3008422`:
`645574c7cafd2a337a041404187ce26ee00dbfbb7639db8bd03e5f0a7ee09006`.
The ECO Magic job `3008952` was likewise matched to archived GDS hash
`20327194c1e2706e037fd7fdfdc22d3c2527bb90c395aff1f3e8be8605858038`.
Input manifests are saved beside each GDS archive.

Consolidated fabric/throughput/SRAM conclusions and variant caveats are in
[`CANDIDATE4_DECISION_MATRIX.md`](experiments/physical_repair/CANDIDATE4_DECISION_MATRIX.md).
It compares the stress-coverage gain with measured physical costs and keeps
3x5 CI, matched native 3x5, native 3x6, ECO, and simulation evidence distinct.

### Live check (2026-12-03 12:40 UTC): status and experiment closure

- Workflow `47071355054`: GDS, GL and viewer succeeded; Tiny Tapeout precheck
  job `144229014356` remains in progress. Do not call this workflow complete.
- Slurm full-rule Magic jobs `3008952` (3x6+FIFO ECO GDS), `3008921` (3x6
  no-FIFO GDS), and `3008922` (candidate-4 CI GDS) are running. Original
  3x6+FIFO job `3008919` completed exit 0.
- Job `3008919` reports 116,195 raw markers. All 116,195 marker centers are
  inside the two placed SRAM macro boxes from its final DEF. Comparison with
  standalone SRAM Magic DRC is exact at 2x for four rules; the SRAM spacing
  and contact rules differ by 8 and 11 marker boxes. This proves localization
  to macro geometry, not a clean chip. The repo config explicitly disables
  Magic DRC for this hardened SRAM integration and uses KLayout DRC as physical
  DRC signoff; this is not external macro qualification or zero-exception
  chip evidence. Reproduction and
  copied artifacts are in
  [`candidate4_3x6_fifo_magic_drc_3008919`](experiments/physical_repair/candidate4_3x6_fifo_magic_drc_3008919/).

## Experiment definitions and closure criteria

The architecture experiments need to answer product decisions, not just
produce another map or route. Use these definitions to keep the next actions
bounded and comparable:

| Experiment | Controlled inputs and measurements | Decision / exit criterion |
|---|---|---|
| Product coverage and 651-failure disposition | Obtain a product-approved protocol/concurrency/rate matrix; include required combinations, simultaneous services and priority. Re-run the compiler on each workload and preserve per-program resource demands plus the first binding resource. | Every required workload maps, or has an explicitly accepted unsupported requirement. The generated 1,030 stress corpus remains supplemental. |
| Generic fabric resource mix | Starting from the product suite, sweep PE type counts within 18 slots, then only expand slots when measured product misses require it. Keep RTL/ABI, SRAM, constraints, PDK, flow and placement seed fixed where applicable. Record map coverage, synthesized area, setup/hold, fanout, overflow by layer, wire/vias, DRC/LVS/antenna/PDN/Magic and runtime. | Advance only a variant that covers product requirements and meets predeclared timing, physical-area and routing limits with all required checks enabled or formally waived. Map-only profiles are screening results. |
| `anneal0` locality | Use the corrected compiler, same product and stress suites, same fabric kind counts, objective function and placement seeds. Compare current ordering, anneal0 candidate and candidate-4 ordering; save placements, route demand and objective breakdown. | Select only if it improves locality/route pressure without reducing required mapping coverage; then implement and run matched full PNR. |
| SRAM service/bandwidth | Define a sustained and burst traffic trace with simultaneous readers/writers. Capture per-bank request/grant/wait/conflict histograms and achieved throughput/latency before changing RTL. Compare arbitration/endpoint-only change against actual added port/bank bandwidth, with matched area, timing and route runs. | Change SRAM only if reproducible bank saturation causes a product requirement miss and the added structure restores it within physical gates. Current traces have zero waits/conflicts, so this is a trigger-based experiment, not an assumed optimization. |
| I3C and protocol-agnostic pins | Freeze a bus capability matrix: ENTDAA identity and assignment, ownership and open-drain/push-pull transitions, turnaround, sampling edges, framing, private transfers and required rates. Check compiler mapping, RTL pin simulation, then GL pins independently. | Claim protocol support only for capabilities passing end-to-end against an independent peer/model at required rates; hardware resources remain protocol-agnostic. |
| Physical/signoff closure | Run CI and standalone signoff on exact hashed GDS. Inventory enabled checks, disabled gates, waivers, macro qualification, and each antenna, fanout/slew, congestion, PDN, DRC, LVS and timing finding. | No “tapeout ready” claim until every required check is clean or has a documented, approved exception and the exact release GDS is the tested GDS. |

The next useful work is to finish the three active Magic scans and precheck,
recover the product requirements needed for the product-weighted suite, and
inspect the existing `anneal0` compiler/RTL comments before designing its
locality comparison. Current data supports keeping SRAM unchanged and rejecting
the routed 3x6 variant as-is; it does not decide a product-optimal replacement.

### Live check (2026-12-03 12:47 UTC)

- Slurm `3008952` (ECO GDS Magic), `3008921` (no-FIFO GDS Magic) and `3008922`
  (CI GDS Magic) are still `RUNNING`; the no-FIFO report is present but remains
  zero bytes, so it is not a result. `3008952` is consuming CPU and memory per
  `sstat`; do not restart it. The completed `3008919` report remains archived.
- CI workflow `47071355054` remains `in_progress`: GDS, GL and viewer succeeded;
  precheck job `144229014356` is still active. GitHub reports that its logs
  become available only after completion.
- The SRAM Magic disposition is now grounded in repository policy: `src/config.json`
  sets `RUN_MAGIC_DRC=0`, `MAGIC_DRC_USE_GDS=0`, and `RUN_KLAYOUT_DRC=1`; the
  macro README explains the hardened SRAM LEF-abstract OBS/GDS overlap issue.
  This documents the Magic exception and designated KLayout/LVS checks; it does
  not clear the unrelated candidate timing, antenna, fanout, congestion or PDN
  findings, nor prove external foundry qualification.

### 3x6 timing-cone comparison

A source-level mapping of the slow setup report's start/end registers identifies
the 3x6+FIFO ECO path as `fabric.rd_active` to
`fabric.fabric.words.e_q[1]`. The matched candidate-4 3x5+FIFO control's
worst reported path is logic cell 2 `pool[9]` to shifter cell 7
`skip_left[2]`. The path excerpts are archived with the ECO reports. The
critical endpoint changes with the expanded configuration; this is a concrete
target for cone/placement investigation, but is not enough to attribute the
regression to logic depth, placement or routing alone.

### Live check (2026-12-03 12:50 UTC)

All three full-rule Magic jobs remain active with `AveCPU` matching elapsed
time: `3008952` 32:34 CPU / 2.55 GB max RSS, `3008921` 11:18 CPU / 1.82 GB,
and `3008922` 11:18 CPU / 1.76 GB. This confirms active computation despite
empty reports; none was restarted. Tiny Tapeout precheck remains in progress,
and its logs are unavailable until job completion.

### Live check (2026-12-03 12:59 UTC): ECO Magic complete and rate-label correction

- ECO GDS full-rule Magic job `3008952` completed exit 0. Its input hash
  matches archived ECO GDS `20327194c1e2706e037fd7fdfdc22d3c2527bb90c395aff1f3e8be8605858038`;
  the report SHA-256 is
  `1515b78370e749ed2130904d047db4b987930c4add90ee2c5ca0b176e54af3de`.
  It reports 116,195 raw markers. All centers are inside the placed SRAM
  macro boxes; rule counts match the standalone macro report at 2x except 8
  and 11 SRAM-boundary markers. Report, invocation, environment and classifier
  are archived in
  [`candidate4_3x6_fifo_antenna_eco_3008924`](experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/).
  Like original 3x6+FIFO, this is macro-localized Magic evidence, not a clean
  report or exception-free chip signoff.
- No-FIFO GDS Magic `3008921` and CI GDS Magic `3008922` were still running at
  12:59 UTC; each had consumed 19:41 CPU with reports not yet complete. CI
  workflow `47071355054` precheck was still in progress.
- Auditing the 3x6 test sources found the old rate table had reversed the
  `fast12` and `fast20` labels. The SPT sets a 50 MHz clock and passes
  `FAST` directly as the serial peer's bit period: 20/16/14/12 cycles mean
  2.500/3.125/3.571/4.167 Mbaud. The corrected 3x6 sweep passes through
  3.571 Mbaud and overruns at 4.167 Mbaud, with the no-FIFO version overrunning
  sooner. The 3x5 start-delay sweep is now accurately labeled 3.571/4.167
  Mbaud; its longest 140-cycle start delay exceeds one byte interval at FAST=12.
  Corrected reports: the 3x6 rate summary, stream-service start-delay README,
  candidate decision matrix and compiler experiment ledger. Raw simulator
  outcomes did not change; only their rate interpretation and affected
  conclusions changed.

### Live check (2026-12-03 13:09 UTC): Magic scans active; resource screen extended

- Slurm full-rule Magic jobs `3008921` (candidate-4-native 3x6 no-FIFO GDS)
  and `3008922` (candidate-4 CI GDS) are still `RUNNING` at 32:29 elapsed;
  neither was restarted. CI workflow `47071355054` GDS, GL and viewer jobs are
  successful, while Tiny Tapeout precheck job `144229014356` remains active.
- The finished original and antenna-ECO 3x6+FIFO scans were reclassified with
  `classify_magic_macro_drc.py` using the archived resolved config or final
  DEF plus SRAM LEF. Both still report 116,195 markers, with 58,100 and 58,095
  centers inside the two SRAM placements and none outside; per-rule deltas
  against two standalone SRAM reports remain +8/+11 for the same two
  boundary-sensitive rules. Hashed results are archived as
  `classification_dynamic.json` beside each scan. This improves provenance;
  it does not turn the Magic reports into clean chip DRC.
- The compiler demand sweep now includes candidate-4 one-resource additions
  and one-for-one swaps. Logic→timer/counter maps 438/1,030 (+59) and
  logic→shifter maps 424 (+45) at the same 15-PE count. One added timer/counter
  maps 443 (+64) at 16 PEs; these screens lack compiler placement/ABI and
  physical evidence. None clears the v0 concurrent case needing seven merged
  timer/counters. Exact output is in the compiler repo's
  `resource_mix_trade_results.json`; details and the conditional next gate are
  in `RESOURCE_AND_SERVICE_STUDY.md` and the decision matrix.
- Product workload approval before selecting a fabric, pin-level I3C
  ENTDAA/private-transfer completion, anneal0 locality A/B, and full
  physical/manufacturing/electrical exception closure remain open. Current
  SRAM traces still show no measured bank-contention basis for a bandwidth
  change.

### Live check (2026-12-03 13:16 UTC): candidate-4 CI Magic complete

- Slurm job `3008922` completed exit 0 in 35:18 against the exact CI GDS.
  Its input SHA-256 matches the archived GDS (`e9c1dc10...d276`). The full-rule
  report has 116,191 raw markers, SHA-256
  `26435faf1175a9b5f9f7cc21407a43b8562df3b82487ddc0dc20dffd6b096d4b`.
  Dynamic classification against CI `resolved.json` and the SRAM LEF finds
  58,097 / 58,094 centers inside the two SRAM boxes, none outside, and only
  +5/+10 deltas for two boundary-sensitive rules against 2x standalone SRAM.
  Report, invocation, environment and machine-readable classification are
  archived in `candidate4_ci_47071355054/`. These are localized macro markers,
  not a clean report or foundry waiver.
- No-FIFO 3x6 Magic job `3008921` remains `RUNNING` at 36:36 elapsed. CI GDS,
  GL and viewer are successful; Tiny Tapeout precheck `144229014356` remains
  `in_progress`, with logs unavailable until completion.
- The CI scan closes only the standalone Magic measurement for this exact GDS.
  Candidate-4 CI still has 3 antenna pins, 150 fanout violations, 89 GRT
  overflow units, 971,490 PDN findings and 44 overlaps with relevant gates
  disabled. Product workload selection, I3C pin tests, anneal0 comparison and
  required manufacturing/electrical exception closure remain open.

### Live check (2026-12-03 13:20 UTC): no-FIFO 3x6 Magic complete

- Slurm job `3008921` completed exit 0 in 37:20. Its Magic GDS input hash is
  `bc017f9f84dde4d47176027ad9acad697bbe9adb2d815e246ad39fe046dbfa5f`; report
  SHA-256 is `66a5345df78daab9019841e85ee7d0dda28ac3c8f9029da0eb3cbef232297d05`.
  The 116,190 marker centers all fall inside the two SRAM boxes (58,097 and
  58,093 per macro), with zero outside or ambiguous; two boundary-sensitive
  per-rule counts differ from 2x standalone SRAM by +5 and +9. Report,
  invocation, environment and hashed classification are archived in
  `candidate4_3x6_nofifo_3008462/`. This is localization evidence, not a clean
  Magic DRC report.
- The original 3x6+FIFO, ECO, no-FIFO and official candidate-4 CI full-rule
  scans now all have completed reports and dynamic SRAM-placement
  classifications. These scans do not clear the independently measured
  timing, antenna, fanout, congestion, PDN or disabled-overlap findings.
- Tiny Tapeout precheck job `144229014356` remains `in_progress`; GDS, GL and
  viewer succeeded. CI precheck logs are unavailable until that job completes.

### CI precheck input audit (2026-12-03 13:25 UTC)

Downloaded workflow `47071355054`'s `tt_submission` artifact because the public
precheck action consumes that artifact. Its GDS hash matches both the archived
CI GDS and standalone Magic input exactly:
`e9c1dc10bd602dc2585f5b211eda3be13f272fc38dc82c881d24d8696becd276`. A full
file-hash manifest for the artifact is archived as
`candidate4_ci_47071355054/precheck_input_manifest.sha256`; every entry
verified against the downloaded artifact. The job remains `in_progress`, so
this confirms the input identity but is not a precheck result. Inspection of
the public action source shows this tech's precheck runs the IHP KLayout deck,
zero-area, top-cell/boundary/layer/cell-name and pin checks. Its Magic DRC
check is selected only for sky130A and gf180mcuD, not IHP; the separate full
Magic scans therefore complement the CI precheck rather than duplicate its
gate.

### Matched candidate-4 CTS/FIFO run (2026-12-03 13:40 UTC)

Submitted Slurm job `3009363` for candidate-4 3x5 with the two-byte RX FIFO and
`CTS_SINK_CLUSTERING_SIZE=6`; it is running and has reached OpenROAD STA prep.
The isolated input tree is
`/scratch/wzhang20/eda/candidate4_fifo_cts6/`. Its FIFO `tile_shifter.v` hash
matches CI source commit `af68749`, and its manifest hashes 43 RTL/PNR source
files. The run compares the completed no-FIFO CTS-6 result `3007462` and
matched FIFO/default-CTS PNR `3007372` to determine whether FIFO timing margin
and CTS fanout repair combine while measuring area, routing and remaining
exceptions. It does not change the user worktree RTL. Full-rule Magic job
`3009390` is queued with `afterok:3009363` on the resulting GDS, so its DRC
classification will follow if the PNR completes successfully.

### Task-list reconciliation (2026-12-03 13:45 UTC)

The overall task list is **not clear/complete yet**. The entries below separate
closed measurements from evidence still required for architecture or tapeout
decisions. A queued or running job is not a result.

| Workstream | Closed evidence | Remaining gate |
|---|---|---|
| Candidate-4 CI/signoff | GDS, GL, checks, formal, docs and regular tests passed on repaired source. Exact-GDS standalone Magic scan is archived; all marker centers localize to SRAM regions. | Precheck `144229014356` remains active. Physical reports retain overflow, antenna/fanout, PDN/overlap findings or disabled checks. Obtain terminal precheck; freeze exact GDS and disposition every applicable exception with enabled checks or qualified IP/foundry evidence. No tapeout-ready claim yet. |
| FIFO + CTS-6 | PNR job `3009363` completed exit 0: route/KLayout DRC 0, LVS 0, slow setup +0.606 ns, fast hold +0.239 ns; Magic retry `3010414` active. Residual: one antenna and fanout violation, 834 PDN findings, 22 overlaps with gate disabled. | Finish Magic DRC/classification; keep CI precheck and unresolved electrical/manufacturing exceptions open. |
| Generic resource additions | Candidate-4 maps 379/1,030 with 651 resource failures (not 641); P12 maps 438/1,030 (+59) and all 592 refusals are resource-class. P12 GRT improves area/routing, but post-GRT setup/hold counts worsen. | Finish P12 physical route/signoff; freeze product workload before selecting a fabric. The implemented 3x6 is a physical no-go. |
| SRAM and RX service | Traces show zero SRAM waits/conflicts; observed RX loss is host-service-limited. FIFO gives bounded elasticity with measured area/congestion/fanout cost. | Characterize product payload/rate/poll envelope. Keep SRAM bandwidth unchanged unless a required case shows bank contention or grant saturation. |
| I3C/protocol-neutral expansion | Generic capture maps; established protocol regressions pass. | I3C pin support remains incomplete: ENTDAA captures only 5/8 identity bytes. Close ownership/turnaround, assignment, private read/write, rate and GL pin evidence. Count capabilities only from observed pin behavior. |
| `anneal0` locality | Not applied to active RTL; historical flat/fenced results are inconclusive. A cached-corpus screen of same-resource candidate-4 maps 3 and 4 gives 349/1,000 mapped for both; map 4 is slightly closer link/stream as drawn, while map 3 mirrored both axes trades longer links for shorter pad/stream estimates. | With corrected compiler and frozen workload, compare candidate-4 vs anneal0-LR with the same resource multiset, mapping, communication distance, timing and routed PPA. The geometry screen at compiler `experiments/arch_study/candidate4_arrangement_geometry_screen.json` is a heuristic only. Promote only on repeatable physical benefit. |
| Other roadmap | These items are not completed by the fabric campaign. | Hard-macro/tile hardening and assembly; Qi, HDMI-CEC and SD coverage; px8/legacy cleanup; `circt/lab` retirement; KV260 Vivado/board evidence remain separate tasks listed in `NEXT_STEPS.md`. Prioritize based on the frozen product contract. |

**Execution order:** (1) let precheck and FIFO+CTS-6 reach terminal states and
archive exact artifacts; (2) freeze product workloads and acceptance limits;
(3) finish RX-service and protocol-pin suites; (4) select a resource/locality
candidate from product-weighted compiler evidence; (5) route it under matched
constraints with required signoff checks enabled; (6) close macro,
manufacturing and electrical exceptions. SRAM bandwidth redesign is not on
the critical path without measured contention. This plan makes the remaining
experiments reviewable; it does not imply the chip or protocol matrix is done.

### Same-resource alternate placement PNR (submitted 2026-12-03)

The compiler geometry screen selected `crc6cand_3` as a useful mirrored
alternative to the active `crc6cand_4` cell-kind map. I created an isolated
copy of the candidate-4 FIFO/default-CTS physical source and changed only
`src/mesh.v`'s cell-kind table. The 4-shifter / 5-timer-counter / 2-IO /
3-logic / CRC inventory, FIFO RTL, floorplan, PDK and PNR configuration are
unchanged. Source hashes and the exact kind table are recorded in
`/scratch/wzhang20/eda/candidate4_arrangement_cand3/experiment_manifest.json`.

PNR job `3009745` is submitted; full-rule Magic job `3009747` is dependent on
its success. This tests whether a same-capacity rearrangement improves
physical placement/routing. It is not the historical `anneal0-LR` resource
mix, and no result should be counted until PNR and the dependent scan finish.

At 13:59 UTC both PNR jobs are active. `3009745` completed multi-corner STA
prep and entered floorplan initialization. `3009363` is in its first detailed-
route optimization pass (30% checkpoint, 5,012 intermediate violations);
these are in-progress repair counts, not final DRC. CI precheck remains active
and still exposes no live logs.

At 14:01 UTC, alternate-map job `3009745` had reached post-CTS timing repair.
Its completed Yosys synthesis reports 427,978.782 µm² standard-cell area and
101,014.9056 µm² sequential area, versus 428,167.8576 and 101,014.9056 µm²
for matched FIFO/default-CTS candidate 4 (`3007372`). The −189.0756 µm²
change (−0.044%) is effectively neutral and is only pre-placement mapped
area. Report hashes and scope are preserved in
`/scratch/wzhang20/eda/candidate4_arrangement_cand3/progress.json`; no route
or signoff conclusion follows from it.

At 14:02 UTC, alternate-map PNR `3009745` had entered global routing;
candidate-4 FIFO+CTS-6 PNR `3009363` was at 50% of its first DRT optimization
pass with 5,012 intermediate violations. Both remain live. Magic jobs
`3009390` and `3009747` remain dependency-pending, and CI precheck remains
active without accessible live logs.

The alternate's nominal-corner post-CTS checkpoint (`43-openroad-stamidpnr-1`)
reported 143 max-fanout violations and −0.06445 ns hold WNS, versus 146 and
−0.08002 ns in the matched candidate-4 FIFO control; setup WNS is 0 for both
at that stage/corner. This is a small intermediate improvement before the
flow's post-CTS repair and route, not final signoff. Both hashes are archived
in `progress.json`.

At the alternate's global-route checkpoint, standard-cell area is 537,912 vs
539,388 µm² (−0.27%), but overflow is 35 vs 28 (+7: M2 +6, M3 +1, M4 0),
wirelength is 2,771,236 vs 2,756,253 µm (+0.54%), and vias are 282,656 vs
282,174 (+0.17%). Thus the as-drawn alternate trades a negligible area gain
for worse GRT congestion. DRT and downstream checks are still running; full
logs and hashes are in
[`candidate4_arrangement_cand3_3009745`](experiments/physical_repair/candidate4_arrangement_cand3_3009745/).

At 14:06 UTC, the alternate's initial GRT stage has completed and its flow is
in post-GRT antenna repair; the PNR job remains live. Its final GRT report is
therefore a completed stage measurement, but subsequent repair and detailed
route can change downstream metrics. The candidate-4 FIFO+CTS-6 run remains
in first-pass DRT optimization at 60% with 10,155 intermediate violations.

At 14:07 UTC, alternate-map job `3009745` has advanced through antenna repair
into detailed routing. Candidate-4 FIFO+CTS-6 job `3009363` is at 80% of its
first DRT optimization pass with 15,021 intermediate violations. Neither
count is a final DRC result; both Slurm jobs remain active. CI precheck is
still active with logs unavailable until completion.

At 14:12 UTC, candidate-4 FIFO+CTS-6 DRT iteration 0 completed with 25,241
repair violations and iteration 1 started. The count includes 12,084 Metal2
shorts and 6,229 Metal2 spacing findings; it is not the final DRC result.
The alternate arrangement's DRT iteration 0 had reached 10% with zero
intermediate violations. Its completed GRT and the candidate-4 FIFO+CTS-6
stage reports are now separately archived under their experiment folders.

At 14:13 UTC, the candidate-4 FIFO+CTS-6 post-GRT nominal timing checkpoint
reported one max-fanout violation, versus 147 in the matched FIFO/default-CTS
control; max slew is zero, and setup/hold WNS report zero at this checkpoint.
This is before detailed route and not final all-corner timing. The first DRT
iteration had reached 10% with the same 25,241 intermediate violations. The
GRT overflow remains 28 (same as FIFO/default-CTS; 13 above no-FIFO/CTS-6).
Copied stage metrics are archived in
[`candidate4_fifo_cts6_3009363`](experiments/physical_repair/candidate4_fifo_cts6_3009363/).

At 14:20 UTC, candidate-4 FIFO+CTS-6 DRT iteration 1 reached 40% with
22,818 intermediate violations, unchanged from 30% and down from 25,241 at
10%. The alternate-map DRT iteration 0 reached 40% with 4,924 intermediate
violations, unchanged from 30%, after zero at 10% and 20%. Both optimizer
runs remain live; these counts are not final DRC. Snapshot logs and hashes
have been added to each experiment archive.

### Broader task-list reconciliation (2026-12-03 14:20 UTC)

The physical jobs are the only currently running experiments; they do not
close the other workstreams. Remaining work and its dependency:

- **I3C as a protocol-neutral workload:** pin behavior is incomplete (ENTDAA
  returns 5/8 identity bytes). Generic capture alone is not protocol support.
  Next is a fixed-fabric pin-debug matrix for identity, assignment, drive
  ownership/turnaround, framing, private read/write and rate. Any RTL fix must
  be a reusable fabric improvement that supports multiple protocol
  compositions; do not add I3C-specific or I3C-hardened RTL. Verify generic
  fixes at gates as well as RTL.
- **Resource additions:** failure classes and exploratory alternatives are
  measured on the generated stress corpus, but there is no product workload
  contract. Freeze required programs, concurrency, pins, rates, duration,
  host service and loss tolerance; then rerun mapping/classification and
  physically test only the smallest relevant generic change. Candidate-native
  3x6 is a measured no-go as built.
- **SRAM / RX service:** traces show zero SRAM wait/conflict saturation.
  Continue matched FIFO/no-FIFO host-service tests for required bursts/rates,
  including gate-level pin evidence. Test an extra endpoint only if a required
  stream needs it; change macro bandwidth only if a required workload shows
  bank contention.
- **`anneal0`:** it is not applied to RTL. The same-resource alternate-map
  route is useful placement evidence, but it is not historical anneal0-LR.
  That comparison needs the corrected compiler and the same frozen workload
  and resource inventory.
- **Other roadmap:** hard-macro/tile assembly, Qi, HDMI-CEC/SD coverage,
  px8/legacy cleanup, `circt/lab` retirement and KV260 board evidence remain
  separate backlog items. They are not completed by the fabric campaign.

The experiment definitions are concrete enough for the next decision gate,
but candidate selection still needs a frozen product workload contract. At
14:50 UTC, CI workflow `47071355054` has GDS and GL success; precheck
`144229014356` remains active on “Run Tiny Tapeout Precheck.” P10 `3009363`,
P11 `3009745`, and P12 `3009952` remain in detailed-route optimization. The
latest archived checkpoints are P10 iteration 3 start, P11 iteration 1 at
80%, and P12 stage 51/post-GRT timing; these are not final DRC. P12 compiler
mapping job `3010067` **failed after 7 seconds**, before producing mapping
results: the CIRCT bridge loader could not find `libz3.so.4`. The job is not
pending resources; repair its runtime library environment before resubmission.
Dependent Magic scans `3009390` and `3009747` remain pending on their route
jobs. CI still withholds precheck logs until completion. These route-optimizer
counts and an in-progress precheck are not signoff results.

### What remains in the task list (reconciled 2026-12-03 14:50 UTC)

The list is **not clear/complete**, but the remaining work is bounded and can
be run as gated experiments rather than expanding the exploratory matrix:

| Status | Work | Next decision/evidence |
|---|---|---|
| Mixed | Candidate-4 CI precheck; P10/P11/P12 physical runs | CI precheck `144229014356` passed all nine checks; SG13 DRC, zero-area and pin-label XML each have zero items. All three PNR jobs are terminal. P11/P12 are timing no-go as built. All P10/P11/P12 full-rule Magic scans completed; all marker centers are inside SRAM macro boxes, but the reports remain nonzero and are not clean Magic signoff. Candidate-4 still has antenna/fanout/PDN/overlap findings and missing ESD/electrical evidence. |
| Complete | P12 compiler placement/routing census `3010176` | The corrected GroupsRRG placement/routing census maps 438/1,030; all 592 refusals are resource-class and zero are placement/routing-class. It matches the 438 capacity-only estimate. Detailed shortage breakdown and exact per-program records are archived in the P12 experiment folder. |
| Definition needed | Product workload contract | Name required/optional/stress programs, exact image hashes, pads, concurrency, rate, payload/duration, host polling and loss tolerance. This is the gating input for selecting architecture experiments. |
| Conditional experiment | Generic resources and `anneal0` locality | Only compare protocol-neutral resource mixes/locality against the frozen suite; report compiler capacity separately from actual mapping and physical fit. The current logic→TC run is a useful physical screen, not a product decision. |
| Conditional experiment | SRAM bandwidth/extra endpoints | Existing traces show no bank contention. Extend matched host-service/FIFO tests for required traffic; modify SRAM architecture only if a required case demonstrates wait/conflict saturation and a measurable throughput need. |
| Functional gap | I3C and protocol-neutral pin behavior | Debug ENTDAA's missing three identity bytes, then verify assignment/private transfer, ownership turnaround and rates at top-level pins and gate level. Generic capture is not full protocol support. |
| Separate backlog | Hard-macro assembly, Qi/HDMI-CEC/SD, px8/legacy cleanup, `circt/lab`, KV260 | These remain independent roadmap work; prioritize them after product scope is agreed. |

The compiler runtime retry and exact P12 mapping census are complete, and the
planned physical comparisons are now running. The remaining architecture
selection gate is the product workload contract: freeze required programs,
image hashes, pads, rates, concurrency, host service and loss tolerance before
selecting a fabric or launching speculative RTL variants. Existing traces
provide no contention evidence for an SRAM bandwidth change.

**Runtime retry update (2026-12-03 14:57 UTC):** the missing Z3 dependency is
isolated under `/scratch/wzhang20/eda/compiler_runtime_libs`; the compiler
frontend executable uses the compatible container loader. A UART frontend +
CIRCT bridge smoke check passed. Job `3010135` completed the evaluation pass
but could not write into the mounted compiler checkout; no output survived.
The script now accepts an output-path override, and retry job `3010176` writes
the JSON to shared scratch. No census result is claimed until that file is
verified and copied into the experiment archive.

### Same-size resource-mix physical screen P12 (2026-12-03 14:28 UTC)

To measure the physical cost of the highest-scoring same-size demand-screen
trade, I copied the exact candidate-4 FIFO physical source/config from
`/scratch/wzhang20/eda/candidate4_fifo` and changed only `src/mesh.v` cell 1
from logic to timer/counter. The 15-PE inventory is now 4 shifters, 6
timer/counters, 2 IO, 2 logic and CRC. Config SHA-256 is
`6b8726ea706a1267af811d8c2ac960e4c09d972c6e2e6899e48a6830415de8b0`; changed
mesh SHA-256 is
`cfda801f1e04ddd2abbd083a095faaa9c4689311f03449621d172e429fad2894`.
The capacity-only corpus upper bound is 438/1,030, versus 379/1,030 for
candidate 4; it is not compiler placement mapping or product-weighted
coverage. I submitted compiler placement/routing census job `3010067` on the
same map and 1,030 corpus; it is pending because compute nodes are unavailable
or reserved. PNR job `3009952` is running against matched FIFO/default-CTS
control `3007372`. Archive: `experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/`.
This is a physical screen only, not a product candidate or signoff claim.

At the PNR synthesis stage, Yosys reports 417,168.4356 µm² / 30,556
instances, compared with 428,167.8576 µm² / 31,633 in matched control
`3007372`: −10,999.422 µm² (−2.569%) and −1,077 instances. Sequential
area rises 1,861.5744 µm² (102,876.48 vs 101,014.9056 µm²). Both synthesis
reports show zero check errors and zero unmapped instances. SRAM macro area is
unknown/blackboxed, and the synthesis measurement precedes placement. At
matched stage 45 after CTS/resizer but before global routing, stdcell area is
524,576 vs 539,388 µm² (−14,812) and estimated wirelength is 1,718,760 vs
1,771,930 µm (−53,170). Slow setup WNS improves by 1.090 ns, but slow setup
violations rise 882→1,482; fast hold WNS worsens 0.015 ns, with hold
violations 2,053→2,091. Fanout rises 146→152 and estimated power rises
0.00755871→0.00767170 W. This favors area/wire estimates but worsens timing
violation count and power. Job `3009952` has reached stage 45; global routing
and final timing/signoff remain unmeasured. At stage 50 the OpenROAD antenna
recheck is zero nets/pins after 42 diodes (matched control 36 diodes); at
14:41 the run had entered DRT and completed pin access on 519 pins. No DRT
optimizer result was available yet. Hashed report comparisons are in
`experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/reports/`.

The completed GRT stage reports overflow 22 (Metal2 5, Metal3 15, Metal4 2)
vs 28 (5/18/5) in matched FIFO control `3007372`; global-route wirelength is
2,705,083 vs 2,756,253 µm (−1.86%) and vias are 273,405 vs 282,174
(−3.11%). The same 2.75% lower stdcell area persists at GRT. This is a
positive area/congestion screen, tempered by the worse pre-GRT timing
violation count. It is not final detailed-route DRC or signoff. Full matched
GRT metrics and report hashes are in
`experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/reports/global_route_comparison.json`.
At matched post-GRT antenna repair, OpenROAD antenna violations are zero in
both runs. P12 inserted 42 diodes vs 36 in control; area remains 13,433 µm²
lower (−2.47%), GRT wire is 54,950 µm shorter (−2.00%), and GRT vias are
4,717 fewer (−4.84%). This antenna check is before detailed route, so final
antenna/signoff closure remains open. P12 has started DRT; initial access
completed on 519 pins. The comparison and raw state hashes are in
`experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/reports/post_antenna_repair_comparison.json`.
At post-GRT stage 51, setup WNS remains −13.671 ns vs −14.761 ns in control,
but setup violations are 1,482 vs 882; fast hold WNS is −0.927 vs −0.912 ns
and hold violations are 2,091 vs 2,053. Fanout is 153 vs 147, antenna remains
zero in both. Thus the area and GRT congestion benefit does not remove the
timing risk. Detailed route may change these counts. Matched checkpoint data
are in `experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/reports/postgrt_timing_comparison.json`.

**P12 compiler result (2026-12-03 14:59 UTC):** the corrected exact-corpus
GroupsRRG census maps 438/1,030; the 592 remaining cases are all classified as
resource failures, with zero placement/routing-class failures. This matches
the 438 capacity-only estimate and is +59 mapped stress cases over candidate
4's 379. It does not represent product coverage. Report and hash are archived
under `experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/compiler/`;
job `3010196` is regenerating this census with exact per-program resource
shortage reasons so the residual demand can be compared against candidate 4.

**P12 residual shortage detail (2026-12-03 15:01 UTC):** all 592 failures
have per-program resource reasons (1,148 overlapping shortage incidences):
526 need 7 merged timer/counters vs 6; 229 need 3 logic vs 2; 216 need 5 IO
drivers vs 4; 108 need 5 shifters vs 4; 58 need 4 logic vs 2; and 11 need 6
shifters vs 4. Thus the logic→timer/counter swap trades timer capacity for
logic capacity. The detailed census is hashed and archived in the P12 compiler
folder. Candidate-4's count is 651 resource-failing programs, not 641.

**Live physical update (2026-12-03 15:02 UTC):** candidate-4 precheck remains
active. P10 `3009363` is at LibreLane's stage-64 IR-drop-report step (the job
has not reached terminal status). P11 `3009745` detailed-route iteration 1
reached 80% with 14,363 intermediate violations. P12 `3009952` DRT iteration 0
reached 10% with 22,633 intermediate violations. These are live optimizer
checkpoints, not final DRC/signoff. Magic jobs `3009390` and `3009747` remain
queued behind their route jobs.

**Physical artifact update (2026-12-03 15:03 UTC):** P10 `3009363` has reached
stage 65 (`magic-streamout`) and produced a GDS artifact in its live run tree,
but Slurm still reports the job active. P11 remains in DRT iteration 1 at 80%;
P12 has advanced to iteration 0 at 20%. Do not report any of these as final
until the run reaches terminal state and downstream checks/Magic scans finish.

**Live PNR update (2026-12-03 15:05 UTC):** P10 `3009363` has advanced
through Magic streamout, KLayout rendering, and LEF output and is now running
KLayout DRC; this stage has not emitted its report yet. P11 `3009745` DRT
iteration 1 reached 90% with 14,363 intermediate violations. P12 `3009952`
remains at 30% of DRT iteration 0 with 20,093 intermediate violations. CI
precheck remains active. No terminal signoff result is available.

**Live PNR update (2026-12-03 15:06 UTC):** P10 `3009363` is still inside
KLayout DRC rule execution (including SRAM-related checks); no report has
finished. P11 `3009745` completed DRT iteration 2 at 13,465 intermediate
violations (Metal2 spacing 4,831; Metal3 spacing 83; Metal4 spacing 1; shorts
8,549 total across M2–M4; one off-grid) and started iteration 3. P12
`3009952` reached 40% of DRT iteration 0 with 20,093 intermediate violations.
The CI precheck remains active. These are intermediate DRT findings, not final
DRC results.

**Live status (2026-12-03 15:08 UTC):** CI precheck remains in progress.
P10 `3009363` is still processing KLayout DRC rules. P11 `3009745` reached
DRT iteration 3 at 30%, down to 10,459 intermediate violations from 13,465 at
the end of iteration 2. P12 `3009952` reached 50% of DRT iteration 0 at
20,093 intermediate violations. Dependent Magic scans remain queued. No
terminal route/signoff report is available.

**Live route update (2026-12-03 15:10 UTC):** P10 `3009363` continues KLayout
DRC rule execution. P11 `3009745` DRT iteration 3 reached 60% with 7,153
intermediate violations. P12 `3009952` DRT iteration 0 reached 60% with
17,636 intermediate violations. CI precheck remains active; none of these
counts is a terminal signoff report.

**P10 terminal PNR result (2026-12-03 15:11 UTC):** job `3009363` completed
exit 0. Final detailed-route DRC, KLayout DRC and LVS are zero; slow setup
slack is +0.606 ns, fast hold slack +0.239 ns, and setup/hold/slew/cap
violations are zero. Relative to matched FIFO/default CTS `3007372`, the
FIFO+CTS-6 combination adds 1.20% stdcell area and 0.42% route wire, cuts
fanout violations from 148 to 1, and reduces antenna violations from two to
one. One antenna violation, one fanout violation, 834 PDN findings, and 22
Magic overlaps remain; overlap gate is disabled. Exact GDS, metrics, KLayout
and LVS reports are archived under `experiments/physical_repair/candidate4_fifo_cts6_3009363/`.
The separate full-rule Magic job `3009390` failed because its reports directory
was absent; fixed retry `3010414` is active. The separate CI candidate precheck
also remains active.

**P11/P12 route update (2026-12-03 15:16 UTC):** P11 `3009745`'s detailed
route optimizer reached zero repair violations, but post-processing then found
40 antenna nets/pins and inserted 47 diodes; its antenna-repaired detailed
route is now underway. P12 `3009952` completed DRT iteration 1 at 13,013
intermediate violations and started iteration 2. The CI precheck and P10 full
Magic retry `3010414` remain active; the Magic process is consuming CPU but
has not yet emitted its report.

**P11/P12 route update (2026-12-03 15:20 UTC):** P11’s antenna-repaired
reroute reached DRT iteration 1 at 30% with 1,180 intermediate violations;
its preceding route had zero repair DRC before post-processing identified and
repaired 40 antenna nets/pins with 47 diodes. P12 DRT iteration 2 reached 30%
with 12,716 violations. P10 Magic retry `3010414` remains CPU-active at
~1.7 GB RSS, with no report emitted yet. CI precheck remains active.

**P11 route progress (2026-12-03 15:20 UTC):** the antenna-repaired DRT
reroute reached 60% of iteration 1 with 870 intermediate violations, down
from 1,180 at 30%. P12 remained at iteration 2, 30%, 12,716 violations at
this check. P10 full-rule Magic retry is still running with CPU use and about
1.76 GB RSS, but no report has been emitted. CI precheck remains active.

**P11 route progress (2026-12-03 15:21 UTC):** antenna-repaired DRT
iteration 1 reached 90%, with intermediate violations down to 548 from 870
at 60%. P12 remains at DRT iteration 2, 30%, with 12,716 intermediate
violations. P10 Magic retry `3010414` is CPU-active (~1.76 GB RSS), but its
report has not been written. Candidate-4 CI precheck remains active.

**P11 post-route STA update (2026-12-03 15:22 UTC):** P11 `3009745` reached
stage 64. Its antenna-repaired detailed route reports zero final route DRC,
but still has four antenna nets/pins after 47 diodes. Post-route slow setup
WNS is −1.506 ns with 28 violations; fast hold slack is +0.253 ns with zero
violations; max fanout violations are 145. Global-route overflow remains
35 vs 28 in the FIFO/default-CTS control. This alternate placement is failing
the current timing/antenna objectives; KLayout, LVS and Magic remain pending.
The dependent Magic script was updated to create its reports directory before
execution.

P11's stage-64 area/routing metrics are now available: 541,996 µm² standard
cells (−0.25% vs 543,366 µm² control), 2,089,077 µm routed wire (+0.87%),
290,096 vias (+0.41%), and GRT overflow 35 vs 28. The small area saving does
not offset its −1.506 ns slow setup slack, 28 setup violations, 145 fanout
violations, and four antenna violations after repair.

**Live route/checkpoint update (2026-12-03 15:25 UTC):** P11 `3009745` is
running stage 70 KLayout DRC after antenna-repaired routing; its detailed-route
DRC count is zero, but its stage-64 STA still fails setup and antenna limits.
P12 `3009952` DRT iteration 2 reached 60%, with 12,602 intermediate
violations. P10 Magic retry `3010414` remains active with no report; CI
precheck remains active.

**Live status refresh (2026-12-03 15:27 UTC):** The CI precheck `144229014356`
is still `in_progress`; GDS and GL jobs remain successful. Slurm confirms
P10 full-rule Magic `3010414`, P11 alternate placement `3009745`, and P12
same-size resource mix `3009952` are all still running; P11's dependent Magic
job `3009747` remains dependency-pending. The P10 Magic report exists but is
still zero bytes. P11's physical log has advanced into the Magic rule tables
(M1) after its route/checkpoint work, so downstream checks are actively
consuming time. P12's DRT iteration 2 advanced from 60% / 12,602 intermediate
violations to 80% / 12,131. Those optimizer counts are not final DRC. No
terminal evidence changes the experiment disposition yet.

**Candidate-4 CI precheck closed (2026-12-03 15:28 UTC):** workflow
`47071355054` completed successfully, including the Tiny Tapeout precheck.
The archived `results.md` lists all nine checks as passing; parsed SG13CMOS5L
DRC, zero-area, and pin-label-overlap reports each contain zero items. The
precheck artifact and full job log are archived at
`experiments/physical_repair/candidate4_ci_47071355054/precheck_reports/` and
`precheck_job.log`. The existing GDS hash remains
`e9c1dc10bd602dc2585f5b211eda3be13f272fc38dc82c881d24d8696becd276`. This
closes the TT precheck only: candidate-4 still has three antenna and 150
fanout violations, 971,490 PDN findings with that error gate disabled, and
44 disabled-gate Magic overlaps; ESD/latch-up/pad electrical qualification is
not evidenced by this CI run. P10 Magic, P11 route/Magic, and P12 route remain
active at this checkpoint.

**Live physical advancement (2026-12-03 15:31 UTC):** P11 `3009745` has a
zero-total KLayout DRC report (`drc.klayout.json`, all reported rules zero) and
has advanced to Magic Spice extraction; its main flow is still running, LVS and
terminal checks remain to be confirmed, and standalone full-rule Magic remains
dependent job `3009747`. P12 `3009952` completed its second DRT optimization
iteration and started iteration 3; no final route DRC/STA is available. P10
Magic `3010414` remains Slurm-RUNNING with CPU time increasing, but its report
is still zero bytes. This makes P11's KLayout result a positive interim check,
not final signoff.

**P11 terminal PNR (2026-12-03 15:32 UTC):** job `3009745` completed with
exit 0 and archived its final GDS (`6900e248ea9b4ee197c252d53512f04820a70888d6576f50db66cdba74e3ef7b`), metrics, route, KLayout and LVS reports. Detailed-route DRC, KLayout DRC and LVS are all zero. But slow setup is −1.506 ns with 28 violations; global-route overflow is 35 (control 28), detailed wire is 2,089,077 µm (+0.87%), fanout is 145 and antenna remains 4 nets/pins after 47 diodes. Final stdcell area is 541,996 µm² (−0.25% vs 543,366 µm² control). This alternate arrangement is a physical no-go for current timing objectives. The first full-rule Magic scan `3009747` failed before DRC: its Tcl script opens `STEP_DIR/reports/drc.magic.rpt` without ensuring the directory exists. Retry `3010566` supplies a Tcl wrapper that creates the exact report directory before sourcing the DRC script. P12 `3009952` and P10 Magic `3010414` remain active.

**Live follow-up (2026-12-03 15:34 UTC):** after the P11 flow completed,
full-rule Magic retry `3010566` is running and has created its report at the
correct `STEP_DIR/reports/drc.magic.rpt` path; the first retry `3009747` is
confirmed failed before scanning. P10 Magic `3010414` remains active with CPU
usage increasing and a zero-byte report, so neither Magic result is terminal.
P12 `3009952` is in DRT iteration 3 at 50%, with 305 intermediate violations;
this is not final route DRC. Candidate-4 CI/precheck and P11's configured route,
KLayout and LVS checks are now terminal, but candidate-4 has residual exceptions
and P11 is eliminated by timing.

**P12 antenna-repaired reroute (2026-12-03 15:38 UTC):** the first P12 DRT
pass reduced optimizer violations to 1, then post-route antenna analysis found
37 violations and inserted 39 diodes. A new detailed-route pass is now running
(pin access completed); its final DRC and post-route STA are still unknown.
This repaired route supersedes the near-zero first-pass optimizer checkpoint
for signoff purposes. P10 Magic `3010414` and P11 full-rule Magic retry
`3010566` remain CPU-active with zero-byte reports at this observation.

**Live check (2026-12-03 15:41 UTC):** P12's antenna-repaired DRT has
started optimizer iteration 0 and reached 20% with zero intermediate
violations; routing has only just restarted, so no final result yet. P10 Magic
`3010414` and P11 Magic `3010566` are both confirmed Slurm-RUNNING with CPU
usage increasing (about 2.36 GB and 1.76 GB RSS respectively); both reports are
still zero bytes. These Magic reports remain open; their handles are active,
not stuck based on this check.

**Live check (2026-12-03 15:44 UTC):** P12 antenna-repaired DRT iteration 0
has advanced through 40%, with 844 intermediate violations (the optimizer
count fluctuates during repair; no final DRC yet). P10 Magic `3010414` and P11
Magic retry `3010566` are still Slurm-RUNNING with rising CPU time and zero-byte
reports. No restart is warranted while these job handles remain active.

**Live check (2026-12-03 15:45 UTC):** P12 antenna-repaired DRT iteration 0
reached 80% with 349 intermediate violations and is starting its third guide/
tile optimization pass. This is still optimizer work, not final route DRC.
P10/P11 full-rule Magic jobs remain active; CPU is increasing and no report
content has been written yet. All three job handles are confirmed present in
Slurm.

**P12 post-route screen (2026-12-03 15:45 UTC):** the antenna-repaired
logic→TC route in `3009952` has zero detailed-route DRC. It inserted 39 diodes
and reduced antenna findings 37→1 net/pin. The post-route slow setup is
−0.995 ns with 19 violations; fast hold is +0.259 ns with zero violations;
fanout is 153. Stdcell area is 529,921 µm² (−2.47% vs the 543,366 µm² matched
FIFO control); detailed route wire/vias are 2,026,554 µm / 277,550 (−2.15% /
−3.93%). This same-size resource trade improves area and route use but fails
timing, so is a no-go as built despite mapping 59 more stress-corpus programs.
The flow is continuing through IR-drop reporting; KLayout, LVS and final
terminal checks are not yet confirmed. See P12 README for the exact checkpoint
and comparison scope.

**P12 flow advancement (2026-12-03 15:47 UTC):** IR-drop reporting completed
(worst-case reported drop 0.000139 V; source-location caveat remains in the
flow log). P12 `3009952` has advanced through Magic streamout, KLayout streamout/
render, and Magic LEF write; KLayout DRC and later checks have not yet
completed. The post-route STA/timing no-go is unchanged. P10/P11 full-rule Magic
jobs remain active and have not emitted reports.

**P10 full-rule Magic closed (2026-12-03 15:50 UTC):** retry `3010414`
completed with exit 0 on the archived FIFO+CTS-6 GDS (`57547d03...883959`),
and its report is archived with SHA-256
`9441bda7f36abc49f00f09c3ae3d8815f5e6861ba1b8f6d3f6e48f19e114d6eb`. It
contains 116,190 raw markers. Dynamic placement classification puts every
marker center inside the two SRAM macro boxes (58,097 and 58,093; zero
outside/ambiguous). Per-rule differences vs two standalone macro reports are
+5 N-well-spacing and +9 contact-overlap boundary markers. This localizes the
findings to SRAM integration but is not a clean Magic result or an independent
macro qualification. P11 Magic retry `3010566` and P12 KLayout/final flow
`3009952` remain active.

**P12 terminal PNR (2026-12-03 15:55 UTC):** job `3009952` completed with
exit 0. Final detailed-route DRC, KLayout DRC and LVS counts are all zero.
The antenna-repaired route retains one antenna net/pin after 39 diodes; max
fanout is 153. Slow setup remains −0.995 ns with 19 violations; fast hold is
+0.259 ns with zero violations. Final stdcell area is 529,921 µm² (−2.47% vs
543,366 µm² control), detailed route is 2,026,554 µm / 277,550 vias (−2.15% /
−3.93%). GRT had 22 overflow units vs 28 control; GRT wire/vias were
2,705,083 µm / 273,405 vs 2,756,253 µm / 282,174. Thus the same-size
logic→TC mix saves area and route resources while gaining 59 stress mappings,
but is a timing no-go. Its Magic DRC was disabled in PNR; standalone full-rule
Magic `3010779` is running. P11 full-rule Magic retry `3010566` remains active.
The P12 manufacturability report marks antenna failed, LVS/DRC passed; 22
Magic overlaps and 12 PSM warning findings (6 PSM-0038, 6 PSM-0039) remain in
the inherited flow. This is not zero-exception signoff.

**Current physical run set (2026-12-03 15:59 UTC):** all PNR jobs P10
(`3009363`), P11 (`3009745`) and P12 (`3009952`) are terminal. Candidate-4 CI
and Tiny Tapeout precheck passed their configured checks, but residual findings
remain. P10's standalone Magic scan and SRAM localization are complete. P11
Magic retry `3010566` and P12 Magic scan `3010779` are both confirmed running
with increasing CPU and reports still being generated. P11/P12 fail slow setup;
P12 is lower area and route use but retains one antenna and 153 fanout
violations. No variant has zero-exception physical signoff evidence.

**P11 full-rule Magic closed (2026-12-03 16:08 UTC):** Tcl-wrapper retry
`3010566` completed with exit 0 on exact P11 GDS hash
`6900e248ea9b4ee197c252d53512f04820a70888d6576f50db66cdba74e3ef7b`. Its
report SHA-256 is `a4662820a862482a55f20d43444f0f3cde1f398018b560e629b47fbe60cc74a2`
and contains 116,192 raw markers. Dynamic placement classification places all
centers inside the two SRAM macro boxes (58,097 and 58,095; zero outside or
ambiguous); deltas vs two standalone SRAM reports are +6 N-well spacing and
+10 contact-overlap boundary markers. This is macro-localization evidence,
not a clean Magic report or independent macro qualification. P12 full-rule
Magic `3010779` remains active; P10/P11/P12 PNR and the official CI/precheck
are terminal.

**P12 Magic live check (2026-12-03 16:11 UTC):** standalone full-rule job
`3010779` remains Slurm-RUNNING with CPU time increasing and has loaded the
GDS/rule deck; its report remains zero bytes while DRC runs. The PNR metrics
and timing disposition are terminal; only P12's standalone Magic report and
classification remain to close this physical comparison.

**P12 Magic progress (2026-12-03 16:19 UTC):** standalone full-rule job
`3010779` is still active. Its log has advanced from reading the final GDS and
selecting `drc(full)` to loading the DRC CIF style; CPU and RSS increased. The
report remains empty while the rule scan runs, so no P12 Magic finding count is
claimed yet.

**P12 full-rule Magic closed (2026-12-03 16:31 UTC):** job `3010779`
completed with exit 0 on exact P12 final GDS hash
`469cce94481ed70954588b5c3b36124808a587ff60d93e88b069a5cb312a158f`. The
report SHA-256 is `a46abf48754f11f4eee69dc89ca0ea6594948bdc259f19c5e7b09baddd033295`
and it contains 116,198 raw markers. Dynamic classification puts all marker
centers inside the two SRAM macro boxes (58,100 and 58,098; zero outside or
ambiguous). Per-rule deltas against two standalone SRAM reports are +7
N-well-spacing and +15 contact-overlap boundary markers. This localizes the
findings to SRAM integration, but it is not a clean Magic report or independent
macro qualification. P12 report/log/classification and hashes are archived in
`experiments/physical_repair/candidate4_logic_to_tc_cell1_fifo/reports/`.
All PNR and standalone Magic jobs are now terminal; residual antenna, fanout,
PDN/overlap and missing electrical signoff evidence mean no zero-exception
physical signoff claim is supported.

**P10 exact-source replay completed (2026-12-03 19:02 EST):** job `3013299`
completed exit 0. Its enabled KLayout DRC reports zero items on the exact
KLayout-streamout GDS (SHA-256
`d3e9eba412a06bd332348a0e6644489c5e4816a6d6528f975d7125b5764fb269`); the
JSON and rule database are archived. This closes only that check. Detailed
route DRC and disconnected-pin counts are zero, but the replay retains one
max-fanout violation at all corners, one antenna violation, and 28 units of
GRT overflow. Magic DRC was disabled, 22 Magic illegal overlaps were reported
with the fatal gate disabled, and the IR-drop report lacks source locations.
Anneal0-LR (`3013545`) is running; at 19:02 EST, detailed-route iteration 0
had reached 50% with 4,823 intermediate violations, unchanged from 30–50%. These
are transient router counts, not final DRC. Its completed global-route
checkpoint has 22 overflow units versus P10's 28 (-21.4%), estimated wire
length -0.24%, and standard-cell area -0.22%; vias are +0.21%. These are
intermediate matched measurements, not final route/signoff or locality results.
Actual-GDS extraction `3013656` failed because its Librelane process did not
load the configured custom PDN plugin. Retry `3013804` then failed because an
empty abstract-cell list became an invalid Tcl regex. Corrected retry `3013938`
used a valid no-match regex and completed extraction, but failed the enabled
overlap gate with 27 illegal-overlap findings (23 pwell/nwell and 4 rmetal/metal), plus
six separate missing-terminal/device-to-supply extraction reports. Feedback is archived at
`experiments/physical_repair/p10_actual_gds_extract_20261203/actual_gds_feedback.txt`.
Exact-GDS full-rule Magic DRC `3013847` and Anneal0-LR `3013545` are active at
last check. Generic post-antenna repair `3013724` waits for both. See the
canonical record and `post_route_checkpoint.json` for source hashes and
complete metrics.


**P10 actual-GDS extraction closed (2026-12-03 19:07 EST):** retry `3013938` completed `Magic.SpiceExtraction` using the exact KLayout-streamout GDS and failed `Checker.IllegalOverlap` with 27 illegal-overlap findings (23 pwell/nwell and 4 rmetal/metal). Its feedback also has six separate missing-device-terminal reports connected to VDD/VSS (33 entries total). This is a real failed enabled check, not a waiver or signoff pass. The feedback and extracted SPICE/log are retained under the experiment and Slurm scratch run. Exact-GDS full-rule Magic DRC `3013847` and Anneal0-LR `3013545` remain active at the latest check; post-antenna repair `3013724` is pending on their completion.


### Update (2026-12-04 03:27 UTC): exact-source pins and PNR checkpoint

- The corrected candidate 17-active exact-source run completed. Its
  `chip_compiled_programs` pin regression passed; the separate
  `chip_i3c_sdr_target` test failed ENTDAA after five identity bytes. Archived
  log/XML: `experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/pin_results_corrected_helper.{log,xml}`.
  This confirms the non-I3C compiled workload suite at pins, not gate-level
  behavior or complete protocol coverage.
- Matched physical job `3014922` remains `RUNNING` and has accumulated about
  37 CPU minutes / 3.2 GB peak RSS. Its detailed-route log is presently zero
  bytes; the last saved progress (60%, 9,985 intermediate violations) is stale
  and not a final DRC result. GRT remains worse than P10 (49 vs 28 overflow).
- Product workload freeze, required protocol behavior/rates, candidate-native
  area and routing margin, source-to-placed-cell locality measurement, and
  zero-exception final signoff remain open. I3C is only a diagnostic workload
  for protocol-agnostic compiler/fabric capability; do not add I3C-specific or
  hardened RTL.

### Update (2026-12-04 04:02 UTC): 16-active pin result and matched route progress

- Candidate 16-active exact-source `chip_compiled_programs` pin regression
  completed with all 30 compiled-program tests passing. The separate I3C
  testcase fails at ENTDAA after five identity bytes, returning
  `12 34 56 78 9A FF FF FF`. Its archived XML is
  `experiments/physical_repair/candidate4_3x6_resource_mix_screen_20261204/pin_results_16active.xml`.
- The RTL-only trace shows two queued stream words remain after byte five and
  the `reading` state remains asserted, while the program-derived
  `send_private` event stops. This points to workload/compiler-control
  behavior; it is not evidence for adding a specialized hardware feature or
  changing SRAM bandwidth. Keep I3C as a diagnostic workload until a generic
  fix is justified and verified end to end.
- At 04:02 UTC, matched 17-active PNR `3014922` remained live in DRT iteration
  2 at 40% with 15,463 intermediate violations. Matched 16-active PNR
  `3015171` remained live in DRT iteration 0 at 40% with 4,484 intermediate
  violations. Neither count is a final DRC result; both candidates still have
  worse global-route overflow than P10.
- Matched compiler placement/locality screens `3015408` (16-active) and
  `3015450` (17-active) both mapped the same 34 proposed named rows. The
  16-active map measured 0.706 mean critical hops / 3.882 mean routed track
  wires; 17-active measured 0.647 / 3.441. Static row/column occupancy and
  CRC-to-shifter distances are archived separately; they show 17-active has
  lower column-count spread while 16-active keeps shifters closer to CRC. These
  are compiler and grid descriptors, not placed-cell locality. See
  `candidate4_3x6_resource_mix_screen_20261204/` for hashed artifacts.
- Next useful work: audit the candidate resource/placement evidence and
  continue generic compiler/control diagnosis while the matched routes finish.
  Do not promote either candidate without complete matched physical reports,
  the frozen workload/acceptance contract, and zero-exception applicable
  signoff on an exact GDS hash.

### Update (2026-12-04 04:15 UTC): physical locality evidence and DRT advancement

- The paired locality rerun is reproducible: both `3015408` and `3015450`
  map 34/34 rows with the same parameterized runner and compiler-source hashes.
  The comparison is archived in `named_locality_16active.json` and
  `named_locality_17active.json`.
- I extracted area-weighted centroids for standard cells under each source PE
  hierarchy from both candidates' stage-41 and post-GRT stage-48 DEFs. Mean
  logical-neighbor centroid distance is 460.5 µm (maximum 1,147.5 µm) for
  16-active and 445.4 µm (maximum 1,063.0 µm) for 17-active. Coordinates did
  not move between those stages. The result is not workload-weighted or routed
  communication locality, but it shows the unconstrained placer has not kept
  logical neighbors physically close. See `placed_cell_locality.json` and
  `measure_placed_cell_locality.py`; the previous hard-fence geometry was
  infeasible, so a soft-guidance experiment still needs a validated capacity
  model before PNR.
- At 04:15 UTC, 17-active PNR `3014922` was in DRT iteration 3 at 30% with
  11,247 intermediate violations. 16-active PNR `3015171` was in iteration 1
  at 10% with 24,603. Both jobs were live; neither value is a final DRC count.

### Update (2026-12-04 04:27 UTC): workload-weighted locality and region capacity

- Joined each proposed workload's 452 compiler source-to-sink PE edges to the
  measured stage-48 PE centroids. 16-active gives an edge-weighted mean
  Euclidean centroid distance of 511.9 µm and equal-workload mean 521.6 µm;
  17-active gives 535.2 µm and 544.3 µm. This reverses the compiler-only
  hop/track ranking: 16-active has better placed-centroid locality, while
  17-active maps 253 more of the 1,030 exploratory programs. Centroid distance
  is a lower bound, not routed length or timing. Exact inputs/results are in
  `workload_weighted_placed_locality.json` and the two `named_locality_*.json`
  files in the experiment archive.
- Saved-ODB region preflight `3015535` failed for both mixes at the 0.85
  utilization limits. 16-active's best sampled geometry is 1.56 cell / 0.99
  outside utilization; 17-active's current geometry has an almost-zero-area
  region after blockage charge and 4.13 outside utilization. Per-cell areas,
  settings, ODB hashes, and log are archived. Do not retry the same row-major
  fences. A new area-aware region-to-cell assignment or a different locality
  method must pass capacity preflight before PNR.
- Both full matched PNR runs remain live. The 17-active first DRT route reached
  zero detailed-route violations, then antenna analysis found 49 violating
  nets/pins, inserted 51 diodes, and started a post-antenna reroute; the rerun
  is at iteration 0, 30%, with 471 intermediate violations. 16-active is in
  DRT iteration 1 at 70%, with 19,597 intermediate violations. Neither has
  final PPA or signoff reports.

### Update (2026-12-04 04:55 UTC): 17-active post-route hard-gate result

- Matched 17-active PNR `3014922` completed detailed routing and post-route
  STA and advanced to Magic DRC. Detailed-route XML has zero items; final
  route reports 2,213,996 µm wire and 321,617 vias. Post-diode antenna check
  reports zero violating nets/pins after 51 diodes were inserted for 49 initial
  violations. Disconnected-pin count is zero.
- Post-route STA is a hard no-go: slow-corner setup WNS −3.756826 ns, TNS
  −92.9313 ns, 70 violating paths. Hold, max slew, max fanout, and max cap
  counts are zero. The critical path starts at the additive output of the CRC
  in logical cell 7 and ends at `fabric.rd_left[10]`; a 4,935-load net and its
  buffer/logic chain dominate the path. This is direct evidence that the
  generic fabric's high-fanout cross-cell connectivity and physical placement
  around the CRC/word/SRAM-reader path need joint repair.
- Post-route area is 607,240 µm² standard cells plus 98,838.5 µm² SRAM macros;
  timing-repair buffers account for 119,716 µm². The IR report shows connected
  VPWR/VGND and about 0.02% drop, but `VSRC_LOC_FILES` is unset, so it is not
  qualified IR signoff. Exact streamout GDS SHA-256 is
  `6c3810f17f97132017f9c4f48533953d6caa82e5c6ca6d92df66da5e490ba4a4`.
- At the observation, the enabled exact-GDS Magic DRC process was actively
  using CPU, but its report remained zero bytes. KLayout DRC and LVS have not
  completed. Interim artifacts and report hashes are archived in
  `physical_17active_interim_3014922/`. Do not promote this candidate even if
  the remaining checks pass; setup timing already fails.
- Matched 16-active PNR `3015171` remains active in detailed routing. OpenROAD
  is consuming approximately one CPU with the stage log still unflushed; keep
  the process running and wait for its authoritative route/STA outputs.

### Update (2026-12-04 05:02 UTC): live process verification and RTL boundary

- Revalidated both Slurm allocations and their node processes. Job `3014922`
  is still running `magicdnull` at approximately 100% CPU on `tri0734`; the
  full-chip Magic DRC report remains zero bytes while it processes the
  69.3-MB exact-GDS streamout. Job `3015171` is still running OpenROAD detailed
  routing at approximately 100% CPU on `tri0090`; its stage log has not yet
  flushed. These are verified active waits, not terminal failures.
- The 17-active candidate remains disqualified by its measured slow setup
  failure regardless of Magic's eventual result. Do not launch another PNR
  against the same mix while 16-active is still routing and both 3x6 saved-ODB
  region preflights fail capacity.
- Implementation boundary reaffirmed: no I3C-specific or hardened RTL. Any
  future RTL edit must improve a reusable protocol-independent fabric
  capability; use protocol images only as workloads that expose general
  resource, event-routing, buffering, or locality gaps. The existing generic
  resource/capture/queue work is not evidence of I3C support by itself.
- Next actionable architecture work is to change the physical locality and
  region-capacity method around the observed CRC-to-word/SRAM-reader path, then
  rerun its saved-ODB capacity screen before any fenced PNR. Do not claim a
  successful geometry until the per-region capacity preflight passes.

### Update (2026-12-04 05:04 UTC): top-level configuration-region correction

- Reviewing the saved-ODB classifier exposed a second source-attribution bug:
  it treated every `store.byte_[0..35]` top-level configuration latch as a
  per-cell byte using `8 * byte / 512`, which assigned all 288 word-network /
  window-wire bits to PE cell 0. Those are not PE configuration bytes.
- Corrected `odb_mesh_regions.py`: word-network bytes 0..15 now follow the
  configured CRC/word-port cell; shared window-wire bytes 16..35 are treated
  as global connectivity. Added `MESH_WORD_PORT_CELL` to the LibreLane plugin
  (default 6 for the active 3x5 RTL); the 3x6 saved-ODB preflight explicitly
  selects cell 7. This changes placement classification only, not RTL or
  protocol behavior.
- Read-only saved-ODB preflight `3015739` completed on the exact 16-active and
  17-active pre-GPL ODBs without modifying either PNR job. The 16-active best
  sampled geometry improved to 1.01 cell / 0.86 outside utilization, from
  1.14 / 0.57; 17-active is 1.05 / 1.05, from 1.14 / 0.98. Both still exceed
  the 0.85 limits. Reassigning store bytes reduced cell 0 from 86,850 to
  46,046 µm² and placed 7,709 µm² of word-port configuration at CRC cell 7.
  This confirms the old classifier materially distorted ownership, but the
  old two-start coordinate search also may have stopped at a local optimum.
- Deterministic multi-start geometry search `3015742` completed against the
  same saved ODBs and corrected ownership. Best 16-active utilization is
  1.01 cell / 0.88 outside; 17-active remains 1.05 / 1.05. Randomized starts
  did not find a feasible 0.85 geometry. Keep hard regions disabled; a
  different function placement or region model is required before fenced PNR.

### Update (2026-12-04 05:12 UTC): multi-start capacity result and route status

- The corrected ownership preflight improves the previously measured
  16-active region score, but even deterministic multi-start search fails the
  exact 0.85 region/outside limits. Do not interpret this as proof that all
  geometries fail; the next placement experiment must change function
  assignment or the region model, then re-run the same saved-ODB accounting.
- Matched 16-active PNR `3015171` has passed detailed routing and produced its
  Magic/KLayout streamout GDS; Magic DRC is active on `tri0090`. The post-route
  STA and antenna stage reports exist; their hard-gate summary is recorded in
  the 05:13 checkpoint below. The 17-active exact-GDS Magic DRC process remains
  active on `tri0734`; that candidate remains rejected on slow-corner setup
  timing regardless.

### Update (2026-12-04 05:13 UTC): 16-active post-route hard-gate results

- Exact 16-active matched PNR `3015171` has completed detailed route and
  post-route STA. Detailed-route XML has zero items; route wire is 2,144,606 µm
  with 302,450 vias. Slow-corner setup fails at WNS −1.208250 ns / TNS
  −13.843528 ns with 30 violating paths. Fast and typical setup pass; hold,
  slew, max fanout, and max-cap violations are zero in all reported corners.
- Worst slow path is CRC additive in cell 7 to `fabric.rd_left[0]`; placed
  cell centers are 948.7 µm apart. This is a placement-distance measurement,
  not routed path length. The route still spends 109,613 µm² on timing-repair
  buffers. Post-repair antenna remains 2 violating nets / 2 pins after repair.
- Post-route area is 566,202 µm² stdcell plus 98,838.5 µm² SRAM macros. IR
  reports about 0.02% VPWR / 0.01% VGND drop and connected shapes, but
  `VSRC_LOC_FILES` is unset, so IR is unqualified. Exact KLayout streamout GDS
  SHA-256 is `f4bdd6a3a8c7fcc6fd2a42f62047ea8d0ef02ced81a1d092139d2afeace3b4bc`.
  Magic DRC is still running with a zero-byte report; KLayout DRC and LVS have
  not completed. The candidate is not promotable on timing and antenna gates.
- Interim source reports and hashes are archived in
  `physical_16active_interim_3015171/`. Together with 17-active's
  −3.756826 ns slow setup and 70 violations, both tested 3x6 placements fail
  timing. The next candidate must alter general resource placement/physical
  organization; protocol-specific RTL remains prohibited.
- At 05:18 UTC both Slurm jobs are still live. The 17-active Magic report has
  grown to 4.8 MB while `magicdnull` consumes CPU; it is not a final DRC report.
  The 16-active Magic report remains zero bytes while its checker runs. Do not
  interpret either intermediate report; KLayout DRC/LVS remain pending.


### Update (2026-12-04 05:20 UTC): 17-active final flow result

- Matched 17-active PNR `3014922` terminated FAILED (`ExitCode=2:0`) at the
  enabled Magic full-chip DRC gate: 116,192 reported findings and 24 illegal
  overlaps. The full Magic report is archived in
  `physical_17active_interim_3014922/magic_drc.rpt`; findings are not yet
  geometrically classified or waived.
- Independent KLayout DRC reports zero rule violations, and Netgen LVS reports
  a unique circuit match with all mismatch counters zero. Detailed route DRC is
  also zero. These do not override the Magic result. Slow setup remains
  WNS −3.756826 ns / TNS −92.931290 ns / 70 paths. Antenna is zero after 51
  diodes. IR remains unqualified (`VSRC_LOC_FILES` unset). The final snapshot,
  raw reports, hashes, and outcome are under
  `physical_17active_interim_3014922/`.
- Compiler-only relocation variant `16active_crc12` completed as job `3015791`:
  it maps 32/34 provisional named workloads (fails `usb` and
  `usb_device_in`), with mean 0.500 critical hops and 2.688 track wires over
  mapped workloads. This first-feasible compiler proxy is not comparable as a
  physical result and does not beat the prior 16-active mapped coverage gate;
  no PNR was launched. Results and source hashes are in
  `named_locality_16active_crc12.json`.
- No I3C-specific or hardened RTL was added. The new work is compiler/placement
  exploration for general fabric resources. Neither 3x6 candidate is close to
  signoff: both fail slow setup, 16-active also fails antenna, and 17-active
  fails Magic DRC/overlap.

### Update (2026-12-04 05:24 UTC): classify the 17-active Magic report

- Parsed the final raw Magic report and accounted for all 116,192 coordinate
  records in seven rule-name buckets. Largest buckets are 61,440 `M2.d`
  minimum-area findings and 51,916 generic “Can't overlap those layers”;
  remaining buckets total 2,836. Geometric cross-check against the exact routed DEF and SRAM macro LEF shows
  every reported rectangle fully contained in one of the two SRAM macro boxes
  (58,096 per macro; zero outside/crossing). This strongly points to macro
  interior/deck handling, not fabric standard cells. It does not prove the
  hard macro is qualified or that these findings can be waived; obtain the
  PDK/foundry macro signoff basis before disposition.
- The inventory and exact source report hash are archived as
  `physical_17active_interim_3014922/magic_drc_rule_inventory.json`. This is
  categorization by rule name and bounds, not signoff disposition or a waiver.
- Job `3015171` remains reported RUNNING by Slurm, although its Magic DRC report
  is still zero bytes and its stage log has not changed since 00:12 local.
  Keep the live job; verify terminal state/report output before concluding.


- Follow-up spatial check: exact route DEF locates SRAM macros at (2.88, 81.00)
  and (1574.40, 81.00) µm; the macro LEF size is 146.88 × 336.46 µm. Every
  Magic report rectangle fits wholly inside one macro box (58,096 each). The
  inventory now includes DEF/LEF hashes and containment counts. This narrows
  the 17-active Magic blocker to SRAM macro deck/qualification disposition,
  while the separate 24 Magic illegal overlaps and failing setup remain real
  independent blockers.


### Update (2026-12-04 05:31 UTC): correct Magic DRC mode

- The 17-active PNR script forced `MAGIC_DRC_USE_GDS=1`, while the checked-in
  project config explicitly documents `0`: Magic checks the SRAM's LEF
  integration view because the IHP SRAM is foundry-hardened; KLayout performs
  physical GDS DRC. The 116,192 full-GDS Magic findings are all geometrically
  inside SRAM macro bounds, confirming the mode mismatch produced macro-interior
  findings. Do not call those 116,192 tapeout defects or waivers.
- Submitted standalone correct-mode Magic integration check `3015883` against
  the exact 17-active routed DEF/state with `MAGIC_DRC_USE_GDS=false`; it is
  running on `tri0469`. It does not rerun PNR. Keep the 17-active slow-setup
  failure and separate 24 extraction-overlap reports as independent concerns.
- Both standalone PNR jobs remain live; 16-active Magic GDS check still has no
  flushed report.

### Update (2026-12-04 00:34 local): CRC/word-port cell-11 placement screen

- General resource-placement variant `16active_crc11` completed job `3015901`.
  It preserves the exact 16-active resource multiset, relocates CRC/word-port
  from cell 7 to cell 11 (beside shifter 10), and maps all 34 named workloads.
- Against baseline 16-active, compiler proxy mean critical hops worsens
  0.706→0.794, mean track wires stays 3.882, and maximum track wires improves
  22→19. Max critical hops stays 2. This is a locality/flexibility Pareto
  tradeoff, not a physical result or promotion. It needs geometry capacity and
  physical measurement before selection. Results/source hashes are archived in
  `named_locality_16active_crc11.json` and its summary.
- Prior CRC/word-port cell-12 swap (`16active_crc12`) remains rejected at the
  named-workload mapping gate (32/34; USB and USB-device-in cannot route).

### Update (2026-12-04 00:35 local): exact RTL follow-up for CRC11

- Based on the 34/34 CRC11 compiler screen, cloned the 16-active generic RTL
  into `/scratch/wzhang20/eda/candidate4_3x6_16active_crc11`, swapping only the
  cell-7 CRC and cell-11 IO types (same resource multiset). The isolated
  manifest records the updated parameter and RTL hashes. No protocol logic was
  introduced.
- Yosys synthesis job `3015968` is running. If hierarchy/check and area are
  acceptable, next run the exact-source gate-level-safe compiled-program pins
  and saved-ODB region-capacity preflight. Do not promote or launch PNR before
  those gates. The compiler-only CRC12 variant remains rejected on two named
  workload mapping failures.
- Exact CRC11 RTL synthesis job `3015968` completed exit 0: Yosys hierarchy
  and `check -assert` each report zero problems; mapped stdcell area is
  425,590.0488 µm², 38.82 µm² above baseline 16-active. Source, script and log
  hashes are in the isolated scratch manifest. Exact-source host-pin regression
  `chip_compiled_programs` is running as job `3015971`; its test is black-box
  and top-pin driven. Saved-ODB region capacity is the next gate after pins.
- Pin run attempt `3015971` failed before simulation because the compute-node
  environment selected system Python 3.11, which lacks cocotb. This is a runner
  setup failure, not design evidence. Corrected job `3015972` explicitly selects
  the project venv's Python 3.12 and local Verilator; it is running.
- The first corrected pin retry `3015972` stopped before simulation because
  the inherited `VERILATOR_ROOT` pointed to an incompatible Verilator 5.050.
  Retry `3015973` unsets that variable and uses the local OSS-CAD-suite
  Verilator; it is running. Both failures occurred in tool setup, before RTL
  compilation or pin behavior.
- Retry `3015973` reached the Makefile but failed because the repository test
  directory is read-only on compute nodes. Corrected job `3015974` directs both
  Verilator build and cocotb XML into the isolated scratch candidate tree; no
  RTL was compiled in the failed attempt.

### Update (2026-12-04 00:48 local): canonical Magic SRAM integration result

- Standalone Magic DRC `3015883` completed on the exact 17-active routed DEF in
  project mode (`MAGIC_DRC_USE_GDS=0`). It reports **four M3.f integration
  spacing findings**, at `[134.98,417.80,149.76,418.00]`,
  `[82.44,80.54,96.86,80.74]`, `[1624.90,80.54,1646.62,80.74]`, and
  `[1653.96,80.54,1686.14,80.74]` µm. These are real top-level macro-edge M3
  spacing issues and must be fixed. Report, log, exact route-DEF hash, and
  summary are archived in `physical_17active_interim_3014922/`.
- Distinguish the two Magic runs: the earlier full-GDS experiment (`USE_GDS=1`)
  produced 116,192 macro-interior checks and caused PNR `3014922` to fail its
  experimental gate; it is not the canonical project Magic mode. The canonical
  LEF/DEF run finds four M3.f integration errors. KLayout GDS DRC and LVS both
  remain zero/matching. 17-active still fails slow setup independently.
- Corrected both future 16/17 PNR runners to use `MAGIC_DRC_USE_GDS=0`, matching
  checked-in config and the hardened-SRAM integration flow. Added a standalone
  canonical Magic check for the exact 16-active DEF as job `3016070`.
- CRC11 pin-run setup now uses a freshly compiled 3x6 suite (30 images) under
  isolated `compiled_crc11`, avoiding both accidental 3x5 corpus selection and
  stale earlier 3x6 images. Job `3016066` explicitly selects contract
  `mesh_3x6_sh3tc7_io2_logic3_crc11_T2` and completed with
  `TESTS=1 PASS=1 FAIL=0 SKIP=0` across the 30-image aggregate workload suite.
  This is RTL pin evidence, not GL evidence. Earlier runner attempts
  `3015971`–`3016064` did not produce valid design results: environment/path
  setup errors, then cancelled wrong-corpus run, then contract-name mismatch.
- The first region-preflight launch `3016183` reached `Project.MeshRegions`
  but failed before measuring capacity: the plugin serialized LibreLane
  `Decimal` blockage values with plain `json.dumps`. Audit also found the
  helper's implicit 3x5 row/column defaults were not overridden for the 3x6
  design. A first fix passed explicit `MESH_ROWS`/`MESH_COLS` and float
  blockage coordinates, but retry `3016191` exposed a stale helper in the
  scratch source that did not accept the new options. Both failed logs are
  retained as `region_preflight_crc11_invalid_3016183.log` and
  `region_preflight_crc11_invalid_3016191.log`. The runner copied both current helper and plugin. The resulting geometry run
  `3016220` exposed a capacity-model bug: it subtracted all 22,398 µm² of
  SRAM-edge GPL blockage from every region, even where no blockage overlaps.
  Its 0.97/0.85 worst-cell result is superseded. The model now uses rectangle
  union overlap per region and subtracts actual GPL blockage area from outside
  capacity. The run log and detailed geometry log are archived as
  `region_preflight_crc11_accounting_3016220.log` and
  `region_preflight_crc11_accounting_3016220_detail.log`. Run `3016233` reported
  0.67/0.85 utilization, but that result is invalid: its ODB predates IO
  placement and modeled no fixed cells. Exact matched PNR `3016246` subsequently
  failed GPL at 103.233% utilization in cell 0. The failure and invalid
  preflight archives are retained for audit. The next model must run after IO
  placement and match GPL accounting before another full PNR is considered.
- 16-active matched PNR `3015171` terminated FAILED at its noncanonical
  full-GDS Magic gate with 116,189 macro-contained markers (58,099/58,090 in
  SRAM0/SRAM1; zero outside). KLayout DRC is zero and LVS circuits match
  uniquely; the extraction overlap checker reports 22. Its independent no-go
  gates remain slow setup (−1.208250 ns WNS, 30 paths) and 2 antenna nets/pins.
  Canonical Magic integration check `3016070` completed on this exact DEF and
  found two M3.f macro-edge spacing violations at `[82.44,80.54,96.86,80.74]`
  and `[1653.96,80.54,1686.14,80.74]` µm. The exact-DEF report and hash are
  in `physical_16active_interim_3015171/canonical_magic_3016070/`. This is the
  original cell-7 CRC placement, not the later CRC11 RTL variant.

### Update (2026-12-04 01:25 local): CRC11 physical-capacity and GL recheck

- The CRC11 region estimate `3016233` is invalid and superseded. Matched PNR
  `3016246` failed at GPL-0301: `mesh_cell_0` had 60,627.922 um2 region area,
  22,716.288 um2 fixed area (including placement-blockage accounting) and
  39,137.174 um2 movable area (103.233%). The earlier estimate did not model
  GPL's fixed-area accounting. Do not use its 0.67 result.
- Updated both CRC11 preflight and full-PNR launchers to run `Project.MeshRegions`
  after `Odb.ApplyDEFTemplate`, which follows IO/custom-IO placement in this
  flow. The helper accounts the global GPL blockage area and fixed-cell overlap
  per candidate region. Preflight `3016326` reached the corrected stage but
  rejected the geometry: best cell-region utilization 1.06 and outside
  utilization 0.89, both above the 0.85 planning limits. The ODB still reports
  zero fixed standard-cell instances; GPL's fixed-area term is largely the
  placement blockages, not 40 fixed IO cells. No regions were created and no
  PNR was run. Change region assignment/geometry and rerun the capacity gate.
- Synthesized-netlist GL regression `3016293` reached simulation but failed at
  startup with unknown (`X`) bits on `uo_out` while reading the host status
  register. This is not a pass and does not establish functional equivalence.
  The exact RTL pin regression remains the only passing CRC11 functional result
  (30 images); I3C ENTDAA remains a separate failing protocol diagnostic.
- Implementation remains protocol-agnostic: no I3C-specific or I3C-hardened
  RTL. Tapeout readiness remains unproven; timing, antenna, canonical Magic,
  complete signoff and a feasible physical region plan remain open.

### Update (2026-12-04 01:35 local): row-flexible region geometry screen

The failed row/column-factorized search ties every row to the same six column
widths, despite a highly uneven within-row cell-area matrix (including a
49,417 um2 cell beside much smaller cells). Added an experimental row-flex
geometry mode: each physical row keeps a shared band height but may use its own
column partitions. The 0.85 capacity limits and GPL blockage model are
unchanged. The helper and plugin pass Python syntax compilation and
`git diff --check`. First capacity job `3016342` passed at 22 um channel width
(0.83 worst cell, 0.82 outside), but it used a search loop with stale dimension
references after accepted coordinate moves. Those numbers are exploratory, not
yet the controlled result. The loop is corrected and a fresh exact-helper
preflight is the next gate. This is only a geometry screen; no RTL or
protocol-specific hardware changed, and it is not yet a physical-locality or
signoff result.

The first attempt to reproduce the row-flex result with the stale-reference fix
(job `3016347`) failed inside `Project.MeshRegions` with a `NameError` after the
search loop refactor; it is not capacity evidence. Fixed the remaining reference
and submitted job `3016371` using a fresh scratch run tag. It is pending scheduler
allocation. The exploratory pass `3016342` remains archived separately.

### Update (2026-12-04 01:45 local): controlled row-flex capacity pass

Corrected preflight `3016371` completed successfully on the exact CRC11 16-active
source after IO placement. It selected a row-banded, per-row-width geometry with
24 um channels; estimated worst cell utilization is 0.82 and outside utilization
0.81, both below the unchanged 0.85 planning limits. The selected region report,
step config and summary are archived under
`region_preflight_crc11_rowflex_3016371/`. The earlier exploratory pass
`3016342` is not the result of record, and rerun `3016347` is a helper error.
Matched full PNR job `3016375` is now running with the same row-flex mode,
resource map, CRC cell 11, and post-IO capacity stage. This is a capacity pass,
not yet physical closure or signoff.

### Correction (2026-12-04 01:50 local): GPL blockage ordering

The `3016371` row-flex capacity result and matched PNR `3016375` cannot be used
as a physical pass. Audit of flow logs showed that moving `Project.MeshRegions`
after `Odb.ApplyDEFTemplate` made it delete the two `Project.AddGplBlockages`
rectangles before GPL. Global placement therefore ran without the intended
blockages; cleanup then failed because `Project.DropGplBlockages` found zero of
two rectangles. The GPL placement statistics are invalid for the intended
floorplan. Restored MeshRegions to its original insertion before
`Project.AddGplBlockages`; current ODB has zero fixed standard-cell instances,
and the relevant fixed-area charge is the later GPL blockage accounting. Fresh
correct-order row-flex preflight `3016408` is running. The earlier 3016371
capacity report remains archived as a diagnosis, explicitly not approval.

Product direction clarified: maximize useful workload flexibility within the
area limit, preserve the spatial fabric paradigm, and use placement regions to
make locality/delay more predictable. Exact required protocol modes/rates and
release workload manifest remain to be frozen before final coverage claims.

Correct-order preflight `3016408` completed with the same row-flex result as the
exploratory late-stage run: 24 um channels, 0.82 worst-cell and 0.81 outside
utilization. It inserts MeshRegions before `Project.AddGplBlockages`; this keeps
the intended GPL blockage lifecycle intact. Its report/config are archived in
`region_preflight_crc11_rowflex_3016408/`. After confirming the prior late-stage
PNR failed at `Project.DropGplBlockages` (GPL blockers had been deleted),
submitted corrected full PNR `3016411` with the original insertion ordering and
row-flex geometry. That matched physical run is now the authoritative PNR
attempt.

### Update (2026-12-04 01:55 local): post-GPL region relaxation

Correct-order PNR `3016411` kept the two GPL blockage rectangles and completed
global placement with per-region GPL utilization from 19.330% to 84.477%. It
then failed in `OpenROAD.RepairDesignPostGPL`: repair inserted 7,201 buffers in
2,336 nets (initial findings: 1,461 fanout, 194 slew, 3 capacitance, 1,037 long
wire), and DPL could not place instance `_30574_`. The active region groups
persisted after GPL because `MESH_REGIONS_GPL_ONLY=false`. This is a real
placement failure and shows pre-repair capacity did not cover buffer growth.
The archived logs/config are in `physical_crc11_rowflex_pnr_3016411/`.

Enabled the existing `MESH_REGIONS_GPL_ONLY=true` path for the next PNR: regions
guide global placement, then the restore step removes those groups before
post-GPL repair/DPL. The GPL blockage rectangles remain in place for placement
and are separately dropped as configured. Locality must be checked on resulting
post-DP/GRT DEF and routed paths. Matched retry `3016429` is running; no DRT or
signoff evidence exists from 3016411.

One follow-up audit while retry `3016429` was still before GPL completion found
that `Project.RestoreObstructions` previously returned as soon as any blockage
was present. Since GPL-only SRAM blockages are present at that point, this
skipped restoring the distinct `FP_OBSTRUCTIONS` keepout strips before their
removal step. Updated the helper to merge missing floorplan rectangles while
preserving current GPL rectangles, and synced it into the active scratch flow
before the restore stage. Helper SHA-256 for the restore stage is
`9d03f16bb3f75004dcdb541fe9f66dfa20478f028dafa2950c65345e624fde5e`; record
this run as a controlled live-source patch, then use the checked-in hash for any
subsequent replay. This change preserves macro-edge placement keepouts while
releasing the PE region groups after GPL.

### Steering correction: do not advance 3x6

The owner had already crossed generic 3x6 out in the candidate decision table
(line 98 of `FABRIC_CONVERGENCE.md`) for its measured area, setup-timing and
route-pressure results. I overlooked that decision and continued row-flex
3x6 capacity/PNR experiments. Cancelled job `3016429`; row-flex results remain
labeled diagnostics only and do not reopen that architecture. The project
priority is physical feasibility first; maximize mapping flexibility only
among candidates that pass the physical gates and area limit. Placement regions
may guide GPL locality, but must not prevent post-GPL repair/DPL; resulting
locality and delay must be measured after placement/routing.

The current worktree itself is 3x5: its resource map is 4 shifters / 7 timers /
2 IO / 3 logic / CRC, with generic compare capture and a two-byte RX holding
queue. New exact-source 3x5 row-flex capacity screen `3016437` is pending. This
restarts evaluation on the remaining spatial architecture without changing its
RTL for I3C. Keep P10/Anneal0 as physical reference points; neither is a
zero-exception tapeout candidate yet.

### Current 3x5 capacity screen result (2026-12-04)

The corrected exact-source 3x5 screen `3016455` completed. Current worktree RTL
hash for `src/mesh.v` is `9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063`.
Row-flex 3x5 regions with 26 um channels estimate 0.79 worst cell and 0.71
outside utilization, below the unchanged 0.85 planning limits; all 15 active
regions were generated. This is only capacity evidence. Earlier attempts
`3016437` and `3016443` failed in runner setup (missing assumed `VERILOG_FILES`
key; then a duplicate LibreLane variable name) and provide no design evidence.
The preflight used the exact current RTL and P10 flow base. A matched full PNR
is the next physical gate.

The current 3x5 preflight's synthesis area is 428,167.8576 um2 standard cells
(SRAM blackboxed), essentially equal to the matched P10 synthesis baseline
428,168 um2. Its row-flex geometry descriptors are width CV 0.262, height CV
0.057, region-area CV 0.273, and mean/max cross-row cutline standard deviation
60.6/81.5 um. These values enter the Pareto record as geometry proxies only;
PNR `3016463` must show whether GPL-guided placement yields good final locality,
timing and signoff.
