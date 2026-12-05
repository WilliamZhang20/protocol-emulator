# Matched 3×5 generic-flex physical experiment

Snapshot: 2026-12-04 23:15 UTC. This is an in-progress engineering comparison,
not a candidate selection or a signoff claim.

## Question and controlled difference

Compare the fixed P10 cell-3 timer against a protocol-neutral FLEX cell 3 that
can select timer or logic per loaded image. Both runs use the same 3×5 map,
source set, floorplan, SRAM/pad anchors, LibreLane configuration, PDN plugins,
and flow. `mesh_p10_control.v` changes the cell-3 kind to `TIMER`; the FLEX
source selects `FLEX`. Both include `tile_flex.v`. Region guidance is disabled
(`MESH_REGION_GUIDANCE=false`); this pair therefore does not evaluate the
Jane-Street-inspired geometry/locality objective.

| Variant | Slurm job | Synthesized standard-cell area (µm²) | Detailed route at snapshot |
|---|---:|---:|---|
| P10 control | 3021918 | 423,112.1076 | First optimization iteration, 10%, 0 intermediate violations |
| FLEX at cell 3 | 3021919 | 451,665.6606 | First optimization iteration, 10%, 0 intermediate violations |

FLEX adds 28,553.5530 µm² (+6.75%) at the synthesis stage. This is not final
placed area or proven area headroom. The route counts are partial checkpoints;
neither job has a final route or downstream signoff report in this snapshot.

## Exact run inputs

Both copied runs record the same config SHA-256:
`632bcf492a7f01304896d38520c2d60e5391cc995fef992e9a17d3bac35bcb36`.

Shared source SHA-256 values:

| File | SHA-256 |
|---|---|
| `src/tile_flex.v` | `031dc63d47ef1dc4993029b326ef8938840093284477a35c4221728c61c96aa3` |
| `src/word_network.v` | `115d0cd9a2868f20edaf11fde53304aea5867c232971fb82c22387ef08930810` |
| `src/tile_shifter.v` | `a17c3e77110b3a3e2f9c9a2f2bedd0d4894fa9cb924a4cef5f1fea05ada5dbd2` |

The role-specific mesh hashes are P10 control
`52f32110b78d88f5b19e5d083ff45353d8e41b0c3065857db3b0e66bce4dc566` and FLEX
`5af7a98798b09949ed54e20281c118159bbfe4ffd5cc82ee8032ac0e04f20f11`. Full
per-file hashes, including the physical plugins, are in each run's
`source.sha256` under `/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/{control,flex}/`.

The exact physical config enables detailed-route antenna repair, post-antenna
design repair, PDN violation errors, illegal-overlap errors, and KLayout DRC.
It sets `RUN_MAGIC_DRC=1` but `MAGIC_DRC_USE_GDS=0`, using the SRAM abstract
view for Magic. That is an explicit integration-view limitation in this flow;
it does not establish zero full-GDS Magic findings or zero exceptions. LVS,
all corners, antenna, fanout, KLayout, IR/EM, and manufacturing results must be
read from completed reports before interpreting either candidate. IR evidence
also remains unqualified until source-location and foundry-limit requirements
are met.

## Compiler/workload companion evidence

The completed mode-aware compiler image build produced 33/34 images: all 30
named standalone programs and 3/4 synthetic concurrency stresses. The I3C SDR
image selected the generic FLEX logic mode. The one unmapped stress program is
`combo_srx37_spi1h8_stx37`; a separate 1,000-case generated corpus is not a
product coverage contract. The image-by-image source and hex hashes are in
`/scratch/wzhang20/eda/flex_workload_build_20261204/images/flex_workload_build_summary.json`.
The 30-workload pin regression is Slurm job 3022091 and has not completed in
this snapshot; compilation was in progress. Passing image generation is not
pin-level behavioral evidence.

## Follow-up observed at 2026-12-04 23:16 UTC

Job 3022091 completed with exit 2. It ran all four I3C pin sequences, which
passed. Its compiled-program test included synthetic stress images and failed
on `combo_srx64_stx64_srx16` when the host RX service overran; it therefore did
not complete the named-workload set. The runner was fixed to copy only
manifest entries whose category is `named` (30 image triplets, including the
I3C image) and resubmitted as job 3022126. That job is running; no 30-program
pin result is available yet. The stress overrun remains a separate service
requirement question, not a named-protocol pass.

The matched physical pair is still in detailed-route optimization. At the
latest log check, job 3021918 (P10 control) had reached 20% of its first
optimization iteration with 0 intermediate violations; job 3021919 (FLEX) was
at 10% with 0 intermediate violations. These partial counts are not final
DRT results. Obstruction-split job 3021146 was at 40% of an optimization
iteration with 8,713 intermediate violations. Jigsaw search 3022084 was still
running without a candidate output. No placement/locality winner or signoff
pass is established.

## Reproduction and decision rule

The two matched physical jobs were launched with
[`run_matched_pnr.sbatch`](run_matched_pnr.sbatch), role `control` or `flex`.
The compiler workload build and pin regression use
[`run_flex_workload_build.sbatch`](run_flex_workload_build.sbatch) and
[`run_flex_named_pin.sbatch`](run_flex_named_pin.sbatch). Raw Slurm logs and
run artifacts remain under `/scratch/wzhang20/eda/` with the job IDs above.

Do not promote FLEX because it maps more workloads. First require the frozen
required workload and pin behavior, approved area/timing margins, completed
matched routing, and every applicable qualified physical/manufacturing gate
with zero unresolved violations and exceptions. Compare locality and physical
regularity only among candidates that pass those feasibility gates. The
current pair provides no evidence yet for final feasibility or locality.

## Follow-up: named pin regression completed

The corrected regression is complete (Slurm job 3022126, exit 0). It stages
only the 30 workload-contract entries marked `named` from the flex image
manifest, then runs the shared top-level pin test. The compiled-program test
passed for all 30 images, including `i3c_sdr_target`; the separate I3C test
passed ENTDAA, private read/write, repeated-START read, and unrelated-address
NACK. Cocotb summary: 2/2 tests PASS, 0 failures, 185,450,395 ns simulated.
This is RTL pin-level evidence for the experimental 3×5 map with generic FLEX
at PE3, not gate-level or physical signoff evidence.

Provenance: job source commit `3dda5b8ff7566eab3a546d78ea914f251938604c`;
`src/mesh.v` SHA-256 `5af7a98798b09949ed54e20281c118159bbfe4ffd5cc82ee8032ac0e04f20f11`;
`src/tile_flex.v` SHA-256
`031dc63d47ef1dc4993029b326ef8938840093284477a35c4221728c61c96aa3`;
pin log SHA-256
`9c2f6f4f84ddf3b5813a610b162c7996d01cbd3be8790e225d4988d5335b5757`.
Raw log and `source.sha256` are under
`/scratch/wzhang20/eda/flex_named_pin_20261204/run/`.

At this update, matched P10/FLEX physical jobs 3021918/3021919 and the
obstruction-split diagnostic 3021146 remain active in detailed-route stages;
no final route or signoff result is available. The Jigsaw shape search 3022084
also remains active without a reported candidate. GitHub `checks`, `docs`, and
`formal` passed on commit `1ccc4dc`; `test` and `gds` are still in progress.
No candidate is selected and zero-violation tapeout feasibility remains
unproven.


## Matched global-route timing and area checkpoint

The two live runs have both produced their OpenROAD global-route metric files.
These are pre-detailed-route checkpoints after placement/global-route repair;
they are not final timing, area, or violation counts. The exact source/config
match described above still applies.

| Metric | P10 static control | Generic FLEX at PE3 | FLEX change |
|---|---:|---:|---:|
| Standard-cell area at global route (µm²) | 539,038 | 571,482 | +6.02% |
| Global-route wirelength (µm) | 2,723,832 | 2,864,016 | +5.15% |
| Slow-corner setup worst slack (ns) | -16.347 | -12.378 | +3.969 ns |
| Slow-corner setup violation count | 885 | 1,085 | +200 |
| Slow-corner hold worst slack (ns) | -4.017 | -4.100 | -0.083 ns |
| Slow-corner hold violation count | 2,009 | 2,031 | +22 |
| Slow-corner max-slew violations | 9,493 | 9,271 | -222 |
| Slow-corner max-fanout violations | 1,310 | 1,397 | +87 |
| Slow-corner max-cap violations | 18 | 18 | 0 |

At this stage, generic FLEX improves slow-corner setup slack but costs area,
wirelength, setup/fanout violation counts, and hold slack/count. These are
global-route metrics, not final signoff results. P10 control `3021918` has since
finished the physical flow and failed Magic/slow-setup gates; FLEX `3021919`
remains in detailed routing. Source metrics:
`control/src/runs/generic-flex-3x5-control/46-openroad-globalrouting/state_out.json`
and `flex/src/runs/generic-flex-3x5-flex/46-openroad-globalrouting/state_out.json`
under `/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/`.

## Matched P10 control final result (job 3021918)

Job `3021918` terminated with exit 2 after the configured checkers ran. Its
KLayout-streamout GDS SHA-256 is
`15e7194136ca994f1a0068e96ed38543cfd0cd9715a94ed37e7f1fb3894a73a5`.
Detailed-route DRC=0, KLayout GDS DRC=0, antenna nets/pins=0, disconnected
pins=0, illegal-overlap=0, and Netgen LVS is a unique match. Magic LEF/DEF DRC
has 96 M4.b markers. Slow-corner setup has 2 violations, WNS −0.050834 ns;
STA reports 2 max-fanout violations at each corner. Hold, slew, and capacitance
counts are zero. GRT overflow is 23 units (M2 4, M3 15, M4 4). Standard-cell
area is 545,699 µm² plus 98,838.5 µm² SRAM macros. IR worst drop is reported
as 0.000173 V but is unqualified because `VSRC_LOC_FILES` is null. This run
uses `MAGIC_DRC_USE_GDS=0` and disables the KLayout-vs-Magic XOR check; it does
not establish exception-free full-GDS signoff. Its exact paths, obstruction
marker coordinates, and gate details are recorded in
[`docs/FABRIC_CONVERGENCE.md`](../../docs/FABRIC_CONVERGENCE.md).

## Generic FLEX no-region post-route checkpoint (job 3021919)

Job `3021919` completed and failed the configured flow on 96 Magic M4.b markers
at the SRAM obstruction edge. It used the older stripe splitter, so it does
not test the 0.22 µm clearance repair. KLayout DRC is 0, LVS passes, antenna is
0 nets / 0 pins, post-route detailed DRC is 0, and disconnected pins are 0.
Its exact streamout GDS SHA-256 is
`55e7a8c764b31a618de80486752d9592eec8657b3742ba906bbf498e5b77153d`. Slow-corner setup is −1.057254 ns
with 15 violations; the fast and typical corners have positive slack. STA
reports 2 fanout violations at every corner, while hold, slew, and capacitance
counts are 0. Detailed wirelength is 2,141,342 µm. Standard-cell area is
580,044 µm² plus the same 98,838.5 µm² SRAM macros. Its earlier GRT checkpoint
had 39 overflow units (M2 5, M3 32, M4 2), versus 23 for the P10 control.
The worst path starts at the new generic PE3 logic state
`fabric.cells[3].flex.tile.logic_tile.core.pool[9]` and reaches
`fabric.words.learned_cmp_value[3]`; the endpoint-cell Manhattan distance is
1,175.88 µm. This is a large locality/timing cost in the no-region placement.
Job `3023168` tests whether row-flex PE regions shorten this path and improve
setup. IR is not qualified without source
locations. GeneratePDN initially logged unconnected power shapes and SRAM
supply pins before stripe extension; the custom post-extension `check_power_grid`
then reported all VPWR/VGND shapes connected and the stale pre-extension
violation count was reset. This passes the configured connectivity check, but
IR remains unqualified because `VSRC_LOC_FILES` is unset. This run is archived
as a failed physical candidate, not a signoff pass.

## FLEX with placement-region guidance

The no-region pair leaves the locality objective unanswered. Runner
`run_matched_pnr.sbatch flex-regions` stages generic timer/logic FLEX-at-PE3
RTL and enables row-flex PE-region guidance. It copies the updated splitter
(`odb_sram_stripes.py` SHA-256 `9c547a50…`, whose CLI default is 0.22 µm), but
the copied PDN plugin is the earlier version and does not record that value in
the config. This means its source is not byte-for-byte matched to P10 region
job `3022889`; the physical ODB splitter behavior is expected to use 0.22 µm
and must be confirmed from the staged command/artifacts. It records the full
config and source hashes under
`/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-regions/`.
Slurm job `3023168` was submitted from runner commit `7005896`; it is running
and has not produced physical metrics yet.
Compare GPL/DPL feasibility, post-route endpoint distances, congestion, area,
and signoff reports against both the no-region FLEX run and the P10 region run.
This candidate remains exploratory until all zero-exception physical gates
pass and the named workloads and I3C pin tests are verified on its exact image.

### Region-guided FLEX placement checkpoint

Job `3023168` has passed global placement and detailed placement, completed CTS,
and reached global routing. Its area-aware region step selected a 24 µm
channel and created 15 PE regions with no fixed-object overlap; estimated
worst PE-region and outside-logic utilizations are both 0.83. At the CTS
checkpoint, standard-cell area is 599,418 µm². These are interim geometry and
area results, not final route or timing results. The current `odb_mesh_regions.py`
keeps the 3×5 row-major cell assignment and varies row/column region sizes; it
does not permute the blocks as a free-form jigsaw. Search job `3022084` is a
separate geometry-only packing search and has not returned a candidate. A
physical cell-function permutation remains to be evaluated after the current
matched runs provide final constraints and locality data.

The preflight geometry-only artifact copied into
`/scratch/wzhang20/eda/jigsaw_shape_search_20261204/jigsaw_shape/jigsaw_shape_screen.json`
reports zero candidates from 1,000 randomized trials and its 50,000-node
backtracking pass. However, the same capacity input's existing 15 row-major
boxes are feasible under the screen's capacity metrics: maximum region
utilization 0.802, outside utilization 0.709, and mean structural-edge center
distance 315.86 µm. The search did not seed or rediscover this known-feasible
layout, so its zero-candidate count is a search failure, not geometric
infeasibility. The expanded 1,000,000-node job `3022084` timed out at two hours
before writing output. Seed follow-up search from the known layout and retain
checkpoints; the geometry screen itself is not GPL, routing, timing, or signoff.

## Matched no-region FLEX with SRAM M4 clearance

The initial P10/FLEX pair used an older SRAM stripe splitter (`odb_sram_stripes.py`
SHA-256 `0f356f12…`), so the P10 control's 96 M4.b markers do not test the
clearance repair; the FLEX Magic result is still pending. The P10 clearance
runs use the obstruction-aware splitter (SHA-256
`9c547a50…`) and 0.22 µm clearance. To make the resource comparison under the
repaired PDN inputs, `run_matched_pnr.sbatch flex-gap022` now stages the same
FLEX-at-PE3 image with that splitter, explicit updated PDN plugin, and 0.22 µm
config value, without PE-region guidance. Compare it directly with P10
no-region clearance job `3022853`; this fills the missing matched point.
Slurm job `3023242` was submitted from runner commit `89aee8c` and is pending
allocation. The older FLEX run `3021919` remains useful for its route/timing
comparison, but its Magic result does not test the M4-clearance repair.

## Updated 0.22 µm FLEX route checkpoint and retained-region follow-up

The matched 0.22 µm FLEX run `3023242` completed with exit 2 after physical
checks and streamed out GDS
(`7824368447a3f72e134ce814c0268e4fc36f6d7e18b4ec445e0ab4b0c8f8df1c`).
Detailed-route DRC is zero after five routing iterations (46, 3, then 0 errors
for the remaining iterations); antenna is zero after 45 diodes. KLayout DRC is
zero and Netgen LVS reports no device, net, property, or unmatched differences.
Full-GDS Magic reports 32 `M4.e` markers, all at SRAM power-stripe edges; its
raw report is under
`/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-gap022/src/runs/generic-flex-3x5-flex-gap022/71-magic-drc/reports/drc.magic.rpt`.
Routed wirelength is 2,141,342 µm with 301,412 vias, and post-route
standard-cell area is 580,044 µm² plus 98,838.5 µm² SRAM macros.

The final STA checkpoint fails slow setup: WNS −1.057254 ns, TNS −8.773865 ns,
15 paths. Hold WNS is +0.879380 ns with zero hold violations; slew and
capacitance counts are zero; max-fanout has 2 violations at each corner. The
critical path is from PE3's generic logic state
`fabric.fabric.cells[3].flex.tile.logic_tile.core.pool[9]` at DEF
`(1490.88, 223.02) µm` to
`fabric.fabric.words.learned_cmp_value[3]` at `(352.80, 185.22) µm`, a
1,175.88 µm Manhattan separation. This identifies a concrete long-range
logic-to-word-network path for the locality experiment. IR reports connected
VPWR/VGND and small modeled drops, but remains unqualified because
`VSRC_LOC_FILES` is unset. The final checker retains 834 power-grid
connectivity findings from the initial pre-extension PSM run. The job staged
the stale plugin (SHA-256
`a266ab767fbd7f9dcb2a7ed102a90a80acacc6da074c6fff6e410c05d3ce99d2`) without
the integrated post-extension check; external audit job `3024022` checked the
exact stage-22 ODB SHA
`ef04b3f6c4783c05b41910d77e1dca033058abd5bcd89abd267411151fb6f49a` and found
both rails connected, and final IR analysis reports PSM-0040 for VPWR/VGND.
This is a stale flow-metric defect, not a signoff exception. The source artifacts are under
`/scratch/wzhang20/eda/generic_flex_3x5_matched_20261204/flex-gap022/`.

P10 run `3023947` tests 0.50 µm SRAM M4 clearance with the integrated
post-extension checker. The matched FLEX runner now supports role
`flex-gap050`: identical FLEX source and physical config, 0.50 µm clearance,
and the corrected plugin. Submit it after committing this runner revision;
compare Magic M4.e, post-extension PDN, area, timing, and routing against both
`3023242` and `3023947`.

The existing region FLEX run `3023168` uses
`MESH_REGIONS_GPL_ONLY=true`; its stage-32 restore log removes all 15 mesh-cell
regions after global placement, before detailed placement. It tests region
guidance during global placement, not a final region-constrained arrangement.
To test the locality objective directly, follow-up job `3024153` used the same
FLEX source, 0.22 µm PDN configuration, and row-flex geometry search with
`MESH_REGIONS_GPL_ONLY=false`, retaining the 15 region fences through detailed
placement. It failed in post-GPL design repair: OpenROAD `DPL-0017` could not
place instance `_31611_`. This rejects the exact fenced geometry/flow at this
stage; it does not establish that every region geometry is infeasible. No
locality endpoint comparison is available. Future region experiments need to
change and record the geometry or legalization constraints and pass DPL first.
