# Candidate-4 CTS clustering run 3007462

This completed the no-FIFO candidate-4 control with `CTS_SINK_CLUSTERING_SIZE=6`. A source-tree comparison against `candidate4_nofifo_control` found no RTL differences; the die and placement constraints match. The run is archived from `/scratch/wzhang20/eda/candidate4_cts6/`, LibreLane 3.1.0.dev3, IHP SG13CMOS5L.

| Metric | CTS-6 result | No-FIFO control | Change |
|---|---:|---:|---:|
| Final standard-cell area | 544,768 um^2 | 537,736 um^2 | +1.31% |
| Macro area | 98,838.5 um^2 | 98,838.5 um^2 | same |
| GRT overflow | 15 (M2 2, M3 10, M4 3) | 13 (M2 1, M3 9, M4 3) | +2 |
| GRT wire length | 2,748,765 um | 2,740,176 um | +0.31% |
| Detailed-route DRC | 0 | 0 | same |
| KLayout DRC | 0 | 0 | same |
| LVS errors | 0 | 0 | same |
| Max fanout violations, final | 0 | 142 | -142 |
| Max slew / capacitance violations | 0 / 0 | 0 / 0 | same |
| Slow-corner setup slack | +0.052 ns | +0.170 ns | -0.118 ns |
| Fast-corner hold slack | +0.218 ns | +0.229 ns | -0.011 ns |
| Antenna nets/pins | 2 / 2 | 1 / 1 | +1 / +1 |

CTS clustering clears the final fanout violations while retaining positive reported timing slack, but slow setup margin is only 52 ps and antenna failures remain. This is not zero-exception signoff. The run reports 834 PDN findings (340 VGND, 494 VPWR) with `ERROR_ON_PDN_VIOLATIONS=0`, 22 Magic overlaps with `ERROR_ON_ILLEGAL_OVERLAPS=0`, and Magic DRC is skipped (`RUN_MAGIC_DRC=0`). No IO electrical, ESD, latch-up, or independent manufacturing signoff is supplied by this run.

The GRT detailed report records 15 overflow units. Final DRT/KLayout DRC and LVS are zero; antenna remains nonzero. Full relevant state, GRT log, final manufacturability report, config, and Slurm log are archived here. `final_state_out.json` is the final downstream state, not proof that disabled checks passed.
