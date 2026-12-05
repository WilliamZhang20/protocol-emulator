# Candidate-4 FIFO antenna ECO continuation

Slurm job `3008079` continued the detailed-route checkpoint from antenna ECO
job `3008043`. It skipped only `Odb.RemoveRoutingObstructions`, which had
failed because detailed routing had already removed a Metal3 obstruction.
The continuation exited 0 on 2026-12-03 after running the downstream
manufacturing, KLayout DRC, LVS and timing checkers. This is an ECO layout,
not the untouched candidate-4 baseline.

## Results

- Antenna: 0 violating nets and pins; the ECO inserted 79 antenna cells
  (430.013 µm²).
- Detailed-route DRC: 0 errors. KLayout DRC: 0 errors. Netgen LVS: circuits
  match uniquely, with 0 reported differences/errors.
- Timing checker counts: setup, hold, max slew and max capacitance all 0.
  Slow-corner setup slack is +1.4775 ns; fast-corner hold slack is
  +0.2527 ns.
- Area: 543,377 µm² standard cells, including antenna cells; 98,838.5 µm²
  SRAM macros; 53.1559% total utilization.
- Remaining findings: 148 max-fanout violations at all reported corners;
  inherited global-route overflow is 28 units; PDN checker reports 834
  findings (340 VGND, 494 VPWR); Magic reports 22 illegal overlaps.

## Gate limitations

- `RUN_MAGIC_DRC=false`; Magic DRC was skipped.
- `ERROR_ON_ILLEGAL_OVERLAPS=false`; 22 overlap findings are waived.
- `ERROR_ON_PDN_VIOLATIONS=false`; the 834 PDN findings do not fail the run.
- The flow's manufacturability summary says antenna/LVS/DRC passed. That
  summary is conditional on those configured gates and does not mean all
  physical exceptions are zero.
- This continuation did not include IO electrical/ESD/latch-up qualification.

## Preserved evidence

- `metrics.json`: final LibreLane metrics.
- `resolved.json`: resolved flow settings, including disabled gates.
- `antenna_summary.rpt`, `drc.klayout.json`, `lvs.netgen.rpt`,
  `manufacturability.rpt`: direct checker outputs.
- `routed_drc_checker_state.json`, `overlap_checker_state.json`: checker
  state outputs.
- `slurm_flow.log`: complete continuation flow log.

The original run directory was
`/scratch/wzhang20/eda/candidate4_fifo/src/runs/antenna_eco_finish/`;
Slurm stdout was `/scratch/wzhang20/eda/candidate4_fifo/antenna_eco_finish.log`.
