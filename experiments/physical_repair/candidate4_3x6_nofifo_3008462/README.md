# Candidate-4-native 3x6, no RX FIFO — job 3008462

The Slurm job completed successfully (`COMPLETED`, exit 0) after 2:09:37. Its
LibreLane flow reached all 87 configured stages. This is a completed physical
measurement, but it is **not a clean signoff or tapeout-ready result**.

## Matched comparison

The comparator is candidate-4 3x5 no-FIFO from job 3007430, archived in
`candidate4_fifo_vs_nofifo_3007372_3007430/`. Resolved PNR configs match; the
3x6 row changes the mesh capacity/topology. Both use the same die, floorplan,
PDK and timing setup.

| Metric | 3x5 no-FIFO | 3x6 no-FIFO | Change |
|---|---:|---:|---:|
| Final stdcell area (µm²) | 537,736 | 601,786 | +11.9% |
| SRAM macro area (µm²) | 98,838.5 | 98,838.5 | same |
| Global-route overflow | 13 | 22 | +9 |
| Global-route wire length (µm) | 2,741,522 | 3,032,352 | +10.6% |
| Global-route vias | 282,027 | 319,512 | +13.3% |
| Detailed-route DRC | 0 | 0 | same |
| KLayout DRC | 0 | 0 | same |
| LVS errors | 0 | 0 | same |

## Completed 3x6 flow findings

- Slow-corner setup WNS is **-2.070 ns**, with 51 setup violations. Fast-corner
  hold slack is +0.268 ns and hold violations are 0. The flow emitted warnings
  for setup and slew; a zero exit status does not mean these gates passed.
- Max fanout violations: 153 at every reported corner. Max slew violations: 9
  at slow corner, 0 at typical and fast. Max capacitance violations: 0.
- Antenna repair inserted 31 diodes, but final check still reports 4 violating
  nets/pins (all four listed in `antenna.rpt`).
- Detailed-route DRC is 0 and the `Checker.TrDRC` stage passed. KLayout DRC is
  0. LVS reports zero errors/differences. These checks do not override the
  timing, fanout, slew or antenna failures.
- Power-grid checker reports 834 findings (340 VGND, 494 VPWR) with
  `ERROR_ON_PDN_VIOLATIONS=false`. Magic reports 22 illegal overlaps with
  `ERROR_ON_ILLEGAL_OVERLAPS=false`. Magic DRC was explicitly skipped because
  `RUN_MAGIC_DRC=false`; the separate full-rule Magic result is reported
  below and is not a clean chip-level report.
- The flow reports `DRC Passed` for its configured KLayout check and `LVS
  Passed`; manufacturability still reports antenna failure and warns that
  Magic DRC did not report a count.

The generic 3x6 expansion therefore increases routed area and congestion and
has negative slow setup slack in this no-FIFO row. It does not fit the current
physical constraints as configured, even though routed DRC, KLayout DRC and LVS
are zero.

## Provenance and artifacts

`experiment_manifest.json` includes source-file SHA-256 hashes and the RTL base
commit (`94bf5af`, with a dirty experimental worktree). `resolved.json` records
the resolved flow configuration and disabled gates. `physical.log` is the full
flow log. Metrics, DRC/LVS/antenna reports, STA reports and checker states are
archived beside this README. The source run tree remains at
`/scratch/wzhang20/eda/candidate4_3x6_nofifo/src/runs/native3x6_nofifo/`.

The 51 slow-corner setup violations are register-to-register paths, not merely
unconstrained recovery checks. The worst path begins at
`fabric.fabric.cells[7].crc.tile.core.additive` and ends at
`fabric.rd_left[0]`, with −2.070 ns slack. This is an observed long cross-fabric
path; it merits locality/routing investigation but does not by itself prove
that the extra PE count caused the timing loss. The matched 3x5 control has
+0.170 ns slow-corner setup slack and zero setup violations.

## Standalone full-rule Magic DRC (job 3008921)

The standalone scan completed with exit 0 against the archived Magic streamout
GDS `magic_input.gds`, copied from
`/scratch/wzhang20/eda/candidate4_3x6_nofifo/src/runs/native3x6_nofifo/final/gds/tt_um_protocol_emulator.gds`. Its SHA-256 is
`bc017f9f84dde4d47176027ad9acad697bbe9adb2d815e246ad39fe046dbfa5f`. The raw
report SHA-256 is
`66a5345df78daab9019841e85ee7d0dda28ac3c8f9029da0eb3cbef232297d05`; it has
116,190 markers. The dynamic classifier uses this run's archived `resolved.json`
and the SRAM LEF and finds 58,097 and 58,093 marker centers inside the two SRAM
boxes, with none outside or ambiguous. Per-rule counts match twice the
standalone SRAM report except for +5 N-well-spacing and +9 contact-overlap
boundary markers. This localizes the Magic markers to SRAM geometry but does
not make the report clean or establish foundry qualification. The report,
Slurm log, Tcl environment, invocation and hashed machine-readable result are
archived here; regenerate the classification from the repo root with:

```sh
python3 experiments/physical_repair/classify_magic_macro_drc.py \
  experiments/physical_repair/candidate4_3x6_nofifo_3008462/drc.magic.rpt \
  experiments/physical_repair/sram_macro_magic_drc_3008790/drc.magic.rpt \
  --resolved experiments/physical_repair/candidate4_3x6_nofifo_3008462/resolved.json \
  --gds-file experiments/physical_repair/candidate4_3x6_nofifo_3008462/magic_input.gds
```
