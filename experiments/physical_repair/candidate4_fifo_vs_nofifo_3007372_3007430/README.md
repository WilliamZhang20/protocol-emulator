# Candidate-4 two-byte RX FIFO physical A/B

Matched full LibreLane routes for jobs `3007372` (two-byte per-shifter RX
FIFO) and `3007430` (one-byte RX register control). Both jobs exited 0. A
normalized comparison of their resolved LibreLane configurations has no
differences; the source trees are identical except for `src/tile_shifter.v`.
This isolates the FIFO RTL change. It is a useful physical A/B, not clean
tapeout signoff: both runs retain configured waivers/disabled checks.

| Metric | No FIFO | 2-byte FIFO | FIFO delta |
|---|---:|---:|---:|
| Standard-cell area | 537,736 µm² | 543,366 µm² | +5,630 µm² (+1.047%) |
| SRAM macro area | 98,838.5 µm² | 98,838.5 µm² | unchanged |
| Total utilization | 52.689% | 53.155% | +0.466 percentage points |
| Global-route overflow | 13 (M2 1, M3 9, M4 3) | 28 (M2 5, M3 18, M4 5) | +15 units |
| Global-route wire length | 2,741,522 | 2,752,516 | +10,994 (+0.401%) |
| Detailed-route wire length | 2,058,182 | 2,071,094 | +12,912 (+0.627%) |
| Max-fanout violations | 142 | 148 | +6 at every corner |
| Slow-corner setup slack | +0.1699 ns | +1.4771 ns | +1.3072 ns |
| Fast-corner hold slack | +0.2285 ns | +0.2527 ns | +0.0242 ns |
| Max-slew / max-cap violations | 0 / 0 | 0 / 0 | unchanged |
| Routed DRC / KLayout DRC / LVS | 0 / 0 / 0 | 0 / 0 / 0 | unchanged |
| Residual antenna violations before ECO | 1 net/pin | 2 nets/pins | +1 |
| PDN findings / Magic overlaps | 834 / 22 | 834 / 22 | unchanged |

The FIFO materially improves worst slow-corner setup slack, at the cost of
area, fanout and 15 more global-route overflow units. It does not improve the
measured maximum tested stream rate: the FIFO pin test passes through
3.571 Mbaud and overruns at 4.167 Mbaud; the no-FIFO path with fast host polling
also passes through 3.571 Mbaud. The FIFO does add two-byte RX elasticity and
passes the finite 8-byte slow-service case. Existing 32-byte slow-poll tests
still overrun with FIFO, so it does not remove the host-service contract.
This trade should be selected only if that burst elasticity or timing margin
is a product requirement and the congestion/fanout penalties can be closed.

The separate antenna-ECO continuation (`3008079`) clears the FIFO layout's
two antenna violations with 79 antenna cells and completes downstream DRC,
LVS and STA checks. It does not change the inherited global-route congestion,
fanout, PDN findings or waived overlaps; see the adjacent
[`candidate4_fifo_antenna_eco_3008079`](../candidate4_fifo_antenna_eco_3008079/)
evidence bundle.

## Gate caveats

Both runs report 834 power-grid findings while
`ERROR_ON_PDN_VIOLATIONS=false`, and 22 Magic overlap findings while
`ERROR_ON_ILLEGAL_OVERLAPS=false`. Magic DRC is disabled. Routed DRC, KLayout
DRC and LVS are zero, but that is not zero-exception signoff.

## Preserved evidence

- `nofifo_metrics.json`, `fifo_metrics.json`: final run metrics.
- `nofifo_global_route.log`, `fifo_global_route.log`: per-layer overflow
  summaries and route wire length.
- `nofifo_resolved.json`, `fifo_resolved.json`: equal resolved flow configs.
- `nofifo_drc.klayout.json`, `fifo_drc.klayout.json`: KLayout rule counts.
- `nofifo_lvs.netgen.rpt`, `fifo_lvs.netgen.rpt`: Netgen LVS reports.
- `nofifo_manufacturability.rpt`, `fifo_manufacturability.rpt`: flow summary.
- `input_sha256.txt`: hashes of both RTL variants and resolved configs.
- Original logs and layouts:
  `/scratch/wzhang20/eda/candidate4_nofifo_control/src/runs/nofifo_control/`
  and `/scratch/wzhang20/eda/candidate4_fifo/src/runs/fifo/`.
