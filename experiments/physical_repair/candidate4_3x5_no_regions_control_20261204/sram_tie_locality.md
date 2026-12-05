# SRAM BIST tie-cell locality trial

This is a matched 3x5 no-region physical trial against control job `3016831`.
RTL, resource map, PDK, timing constraints, routing blockages, and flow settings
are unchanged. The only config delta is four `MANUAL_GLOBAL_PLACEMENTS` entries
for the tie-low cells driving the SRAM BIST pins implicated by the four Magic
M3.f markers.

The exact control GDS (`b60ef6e735bd3dd53ac83847969c54c4eecb58dc89caf9fe5b69f3f2f30d8a22`)
was queried on IHP GDS layer 30/0 (`Metal3`). Each marker overlaps a top-level
route to a constant-low tie cell:

| Bank | SRAM pin | DEF net | ODB tie instance | Current tie origin (um) | Trial tie origin (um) | Orientation |
|---|---|---|---|---:|---:|---|
| 0 | `A_BIST_EN` | `net5173` | `_55894_` | (49.92, 75.60) | (72.00, 71.82) | FS |
| 0 | `A_BIST_ADDR[4]` | `net5150` | `_55871_` | (96.48, 75.60) | (81.60, 71.82) | S |
| 1 | `A_BIST_ADDR[4]` | `net5181` | `_55902_` | (1686.24, 71.82) | (1654.56, 75.60) | FN |
| 1 | `A_BIST_WEN` | `net5207` | `_55928_` | (1623.36, 71.82) | (1645.92, 75.60) | N |

The trial positions use open legal slots in rows already occupied by SRAM pin
cells; they are not additional blockages. Objective: reduce the four long M3
BIST tie routes and determine whether Magic M3.f clears, while checking that
GRT, timing, antenna, PDN, overlap, LVS, and DRC do not regress. A pass on these
four markers alone is not candidate signoff.

- Config SHA-256: `2394817e8fe57d2cdbb904799e06dc98e33068ff07f12b070d9a834d7181cc36`
- Submission script: `run_sram_tie_locality.sbatch` (SHA-256
  `156771cc2480884fe5ec0e1bdfbcf927b493ef771c458fa54e4f71f235907586`)
- Matched RTL hashes: `mesh.v` `9e30c5239b2c29bf135665e6c677def539df1a9b790524fac93ed4beadd90063`,
  `mesh_soc.v` `ef469229d9a8111cbe22cadbeb1b2133d1c89fa30ebf7536755e26bff76e0b7f`,
  `word_network.v` `2a203562a8289c34d7cbda55c813df738f494a85420ceadd5f00ffaec294f685`,
  and `tile_shifter.v` `66d023a9bca0e6e2a0137309e3f4ab4ef21c6d2f3022944fd94581c408a5a02e`.
- Flow helper hashes match control `3016831`: mesh plugin
  `36ace267fe90b9759c99f41bb3d88700c61e7bcdf156dfaa581c788cd13d086f`, SRAM
  PDN plugin `fa1fc9d629c80741c825b0ba657ae28cb12618bc961d8c2640bce0606b6f8a25`,
  SRAM stripe helper `a5a4c4ccb260716fc86cc7f16388d56daec229d90d1d9821a11c32d37c436384`,
  and firm-placement helper `a4dde25d13a1f965b4cb1b35c98bb5fa349051a6a8c80376b3f1bd595758f967`.
- Slurm job `3018129` stopped before placement due to an instance-name mismatch
  in the manual-placement input; it produced no physical result. The mismatch
  was corrected using the tie-cell ODB instance IDs shown above.
- Retry `3018145` passed the first MGP step, which moved the four transient
  IDs, but `RepairDesignPostGPL` recreated the ties under hierarchical names
  and the second firm step rejected the now-absent transient IDs. It produced
  no DPL/route/signoff result.
- Retry `3018170` runs the two-stage placement: transient IDs before repair,
  recreated hierarchical names repositioned and firmed after repair. It is
  RUNNING on `tri0456`; physical placement/routing results are pending.
- Retry config SHA-256: `b64d3337a0859f03974c35ee017ea1c93451a43fd1085d5c1a3ba8be7767dd30`;
  submission script SHA-256:
  `fc2c421b2505a547162b36c6e2ffa52dbef64bd802f0e693ab1c314dcd82e837`.
- Updated mesh flow plugin SHA-256:
  `1cda83cb5a39f520376752229331fa3a0786f8aed4321f40ffeb4c87177864a3`;
  firm-placement helper SHA-256:
  `761c154330bc042ad9523e650d7d935242d1479e0507b9dc0a49e298eb1d0051`.


## Retry 3018170 checkpoint

At 2026-12-04 10:16:21 UTC, Slurm reported job `3018170` RUNNING on
`tri0456`. Its isolated run had advanced to `36-openroad-stamidpnr`; the
preceding power-grid checker reported clear. This passes the earlier failure
point from `3018145`, but does not yet prove the recreated tie cells occupy
the intended coordinates: inspect the post-repair/DPL DEF and firm-placement
state in the run directory. Global placement, detailed placement, routing, and
final signoff remain pending. The captured live log is
`/scratch/wzhang20/eda/candidate4_3x5_sram_tie_locality_v3_20261204/slurm.log`.
The retry config and script hashes are recorded in `signoff_summary.json`.


## Retry 3018170 disposition

Slurm job `3018170` failed at `39-odb-manualglobalplacement-1` at 10:16:55
UTC (exit code 2). Although it passed post-GPL repair and the power-grid
checker, stage 39 ran LibreLane's built-in manual-global-placement command
with the four transient `_558.._` IDs. Those instances had been recreated by
repair, so the command failed with “One or more instances not found.” The
custom post-repair helper was not invoked; no post-repair tie movement was
performed, and there is no DPL, route, or signoff result. The generated stage
command/log are preserved in the scratch run directory recorded in
`signoff_summary.json`. Fix the step substitution/command dispatch before
submitting another physical retry.


## Flow-dispatch correction and retry 3018198

The v3 failure was a flow-configuration error: Classic already includes
`Odb.ManualGlobalPlacement` after `RepairDesignPostGPL`. The config had added
a pre-repair MGP and inserted the custom helper before DPL, leaving the stock
post-repair MGP in between. It therefore ran against vanished transient IDs.

The config now replaces the stock `Odb.ManualGlobalPlacement` with
`Project.FirmManualPlacements` first, then prepends a separate MGP before
`RepairDesignPostGPL`. An expansion using the actual LibreLane 3.1.0.dev3
`Classic.Substitute` verified the exact sequence:

`Odb.ManualGlobalPlacement -> OpenROAD.RepairDesignPostGPL -> Project.FirmManualPlacements -> OpenROAD.DetailedPlacement`.

The corrected matched retry is Slurm job `3018198`, run tag
`current3x5_sram_tie_locality_v4`, with output under
`/scratch/wzhang20/eda/candidate4_3x5_sram_tie_locality_v4_20261204/`. It was
submitted with config SHA-256
`ade10dc1ea2059fd54acf26b7f8bedc8460bc394c910b538f4a607513a594240` and
script SHA-256
`f752e431affc39fb1f6a527e8406b7ad5f1fb148528a70801496b1a151909e90`.
Physical placement, routing, and signoff results are pending.


The v4 live checkpoint at 10:24:06 UTC shows job `3018198` RUNNING on
`tri0224` at `36-openroad-stamidpnr`; the preceding power-grid checker reports
clear. The corrected placement stages have not yet run, so tie movement remains
unverified.


## Retry 3018198 disposition and retry 3018213

Job `3018198` executed the corrected sequence through post-GPL repair, then
failed while constructing the custom helper command: LibreLane config values
were `Decimal` objects and `json.dumps` could not serialize the tie-location
values. It produced no stage-39 output or DPL/route/signoff result. The plugin
now converts each tie coordinate to `float` before JSON encoding. Matched retry
`3018213` was submitted with script SHA-256
`afef852c0ab69e37f5841ba89eb4b401cb5873c1133b2283cb8769fe937e9399` and plugin
SHA-256 `811a8622342baf6f714b07741d94da1b30d33f806041474c68d3e8fcff3f776c`.
Its config SHA-256 remains
`ade10dc1ea2059fd54acf26b7f8bedc8460bc394c910b538f4a607513a594240`.
Placement/routing/signoff results are pending.

Scheduler check: job `3018213` is currently PENDING for resources; no v5 run artifacts exist yet.


## Direct helper replay on the post-repair ODB

To avoid waiting for the queued full run, the corrected
`Project.FirmManualPlacements` helper was run directly on v4's actual
`38-openroad-repairdesignpostgpl` ODB. OpenROAD exited 0 and reported 396
durable SRAM pin cells FIRM plus all four recreated tie cells relocated and
FIRM. The output DEF confirms the four cells at the intended coordinates,
marked `FIXED`, and still connected to their original BIST nets. Input/output
ODB and DEF hashes plus per-cell evidence are in `signoff_summary.json`. This
validates helper dispatch/data handling, not downstream legalization, routing,
or signoff.

Retry `3018213` is now RUNNING on `tri0173` at synthesis stage 06 (last log
timestamp 10:27:38 UTC); full PNR remains pending.


## Retry 3018213 disposition

The v5 full run passed the corrected custom helper and entered DPL, where it
failed on four physical overlaps. Each trial tie position sits on a fixed SRAM
input delay gate: bank0 tie 5151 overlaps input 13 stage 7; bank0 tie 5174
overlaps input 9 stage 7; bank1 tie 5182 overlaps input 11 stage 7; bank1 tie
5208 overlaps input 20 stage 7. OpenROAD reports DPL-0005 overlap=4, DPL-0011
padding=4, then DPL-0033. No route or signoff result exists.

A DEF/site scan around the SRAM edge finds no unoccupied legal site in rows
y=56.70–75.60 um closer to the BIST pin anchors than the original tie
locations. The intended near-pin placements therefore cannot be used without
rearranging the fixed SRAM delay chain cells. Next experiment should isolate a
route-layer solution (the BIST SRAM macro pins are Metal2) or jointly optimize
the pin-delay/tie local placement; do not repeat these overlapping tie slots.


## M3 route-avoidance trial 3018290

Because the near-pin tie placements collide with fixed SRAM delay gates and no
closer free sites exist in those rows, a separate matched experiment leaves
all pin/tie placements unchanged and adds only four local Metal3 routing
obstructions over the exact offending route spans. The SRAM BIST macro input
pins are Metal2, so the trial tests whether routing can use M2/M4 for the
longer trunk segments while preserving pin access. Config SHA-256
`61f6c4fc2ad3aa84234e56ff2556295f24c8bad53b358d04614a59163de51770`; script
SHA-256 `e51e6d7b8feb0a833dc98459a39ce13be672388c00cbd683ecc2d7de17c7ac42`.
Slurm job `3018290` is submitted. Inspect layer-specific guides/routes,
congestion, DPL, DRC, antenna, fanout, timing, PDN/IR and LVS before judging
the trial.

Job `3018290` is RUNNING on `tri0812`; latest observed stage is `13-openroad-floorplan`. Physical metrics are pending.

Job `3018290` is at global placement. Stage-24 DEF confirms all four added M3 rectangles were loaded at their intended coordinates; the source `mesh.v` SHA matches the matched 3x5 control. Routing outcome remains pending.

The M3-blockage run passed detailed placement and is at CTS. A parsed comparison
of the stage-31 DEFs finds identical coordinates/orientations for all 31,633
components versus control job `3016831` (zero changed component placements),
confirming a placement-matched routing experiment.

Trial `3018290` passed DPL and reached post-CTS timing repair. Its stage-43
metrics exactly match control `3016831`: setup WNS/TNS/violations 0/0/0; hold
WNS/TNS/violations −0.0811654 ns / −0.345246 ns / 11. These are pre-postCTS
repair measurements. Global routing and signoff remain pending.

The M3-blockage run completed global routing and reached post-GRT repair
(stage 48; Slurm job 3018290 remains RUNNING). The final GRT congestion report
is exactly the control's 28 total overflow units: M2=5, M3=18, M4=5; global
route wirelength is 2,767,629 um. Thus the localized blockages did not reduce
the aggregate overflow. Stage-44 post-CTS stdcell area (545,900 um²), estimated
wirelength (1,784,160 um), and design violation count (0) also match control.
Stage 47's antenna report had 58 violating nets / 59 pins before post-GRT
repair. Post-GRT antenna repair then reported 59 violations, inserted 28
jumpers for 26 nets, reported 33 remaining violations, and inserted 42 diodes.
The flow has reached post-antenna design repair (stage 51); it is still RUNNING.
These are repair-stage counts, not final antenna signoff. Detailed route and
signoff remain pending. Stage 52 post-repair STA reports zero setup/hold,
fanout, slew and capacitance violations at the nominal corner, with hold WS
0.421258 ns and setup WS 9.5072 ns. Detailed routing (stage 53) has started;
the latest log shows pin access completed for 877 pins and detailed routing
underway. The route-progress counters closely track no-region control
`3016831`: the initial DRT pass ended at 21,306 versus 21,309 violations; the
first optimization pass ended at 12,117 versus 12,115. The second optimization
pass ended at 11,639 versus control's 11,634; the third pass is at 10% with
11,639 reported. These high
values are intermediate route-optimization counts and occur in the clean-DRT
control too; they are not final DRC counts or evidence of a route regression
by themselves. Detailed routing and signoff remain pending, including whether
the trial finishes with zero DRT violations.
This does not replace final multi-corner checks or DRC/LVS/antenna/electrical
reports.
