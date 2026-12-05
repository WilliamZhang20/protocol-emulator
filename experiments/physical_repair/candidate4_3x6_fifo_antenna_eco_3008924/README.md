# Candidate-4-native 3x6 + FIFO antenna ECO continuation

The run is Slurm job `3008924`, continued from the detailed-route checkpoint
of failed setup-cleanup attempt `3008905`. It skips only the stale
`Odb.RemoveRoutingObstructions` cleanup stage. The flow inserted the three
antenna diodes and rerouted before continuing through timing, IR, GDS streamout
and KLayout checks. The stock LibreLane `Magic.DRC` step is gated off in this
configuration, so a separate full-rule Magic run is required.

- ECO GDS: `antenna_eco.gds`
- SHA-256: `20327194c1e2706e037fd7fdfdc22d3c2527bb90c395aff1f3e8be8605858038`
- Original generated GDS: `/scratch/wzhang20/eda/candidate4_3x6_native/src/runs/antenna_eco_3x6_fifo_finish/12-magic-streamout/tt_um_protocol_emulator.magic.gds`
- Standalone full-rule Magic DRC: job `3008952`, completed exit 0; report,
  Slurm log, invocation and Tcl environment are in `drc.magic.rpt` and
  `magic_drc_manual/`.

This archive is evidence for the ECO variant only. Its antenna, timing,
KLayout DRC, LVS and Magic results below are measured on the ECO artifacts;
the unreported ECO PDN count is not inherited from the starting 3x6 route.

## Completed continuation results (job 3008924)

Job `3008924` completed with exit code 0 after continuing through Stage 89.
The final metrics, DEF, KLayout GDS, DRC report, LVS report and
manufacturability report are archived here. It reports:

- Antenna: 0 violating nets and 0 violating pins (39 inserted diodes).
- Detailed route: 0 DRC errors; 2,218,712 µm wire and 331,788 vias.
- KLayout DRC: 0 errors. LVS: 0 errors/differences.
- Timing: slow setup WNS −1.60477 ns, TNS −39.81028 ns, 43 violations;
  fast hold slack +0.21379 ns and 0 hold violations.
- Standard-cell area 604,667 µm²; max-fanout violations 157; max-slew
  violations 0. The overlap checker still reports 22 Magic illegal-overlap
  findings. Magic DRC is explicitly skipped, so full-rule DRC remains the
  separate active job `3008952`.
- The continuation's metrics do not report a PDN violation count; do not
  inherit the original route's PDN result as if it were recomputed here.

The final KLayout GDS SHA-256 is
`673b4c105ff46fca22beecd92b02ae460eef64d34bd44020df8bad1a874e7574`.
The standalone full-rule Magic run uses the Magic streamout GDS with SHA-256
`20327194c1e2706e037fd7fdfdc22d3c2527bb90c395aff1f3e8be8605858038`.
Both GDS views are archived separately. The antenna issue is cleared by this
ECO, but the negative slow setup slack, fanout, overlaps and unreported
PDN count mean this is not signoff closure.

## Full-rule Magic result (job 3008952)

The job completed with exit code 0 and reports 116,195 raw bounding-box
markers (`drc.magic.rpt`, SHA-256
`1515b78370e749ed2130904d047db4b987930c4add90ee2c5ca0b176e54af3de`). The
tested Magic GDS hash matches the archived `antenna_eco.gds` hash above. The
final ECO DEF places SRAM macros at (2.88, 81.0) and (1574.4, 81.0) µm; the
classifier finds all 116,195 marker centers inside those macro boxes (58,100
and 58,095 per macro, respectively), with none outside. Per-rule counts match
two standalone SRAM reports exactly for four rules; SRAM N-well spacing and
SRAM contact overlap differ by 8 and 11 markers. This localizes the Magic
markers to macro geometry, but it is not a clean Magic report or independent
macro qualification. The checked-in flow explicitly disables Magic DRC for
the hardened SRAM LEF-abstract integration and keeps KLayout DRC enabled;
the macro-specific policy does not clear the ECO's setup, fanout, overlap or
other physical findings. The reproducible comparison is archived as
`classification_dynamic.json` with hashes for the reports, final DEF and LEF.
Regenerate from the repo root with:

```sh
python3 experiments/physical_repair/classify_magic_macro_drc.py \
  experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/drc.magic.rpt \
  experiments/physical_repair/sram_macro_magic_drc_3008790/drc.magic.rpt \
  --def-file experiments/physical_repair/candidate4_3x6_fifo_antenna_eco_3008924/final.def
```
