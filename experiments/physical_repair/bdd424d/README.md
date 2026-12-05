# Physical repair baseline: `bdd424d`

Source is the full signoff run from CI workflow 46838147219 (`gds`), commit
`bdd424dde7c6d70a184ca34e2ab159cef56c3ee0`. The corresponding preserved run
is `/scratch/wzhang20/eda/physical_bdd/runs/wokwi`.

## Baseline findings

- Max slew: 18 violations at slow (`nom_slow_1p08V_125C`); zero at typical and
  fast. The preserved final metrics are `metrics.json`.
- Max fanout: 138 violations at every corner. Effective `MAX_FANOUT_CONSTRAINT`
  is 10 (`constraints.json`).
- Antenna: two violating nets/pins after repair: `net271` at
  `fabric.memory.bank1.ram.pin.in[16].ff.sram_pin_cell/D` and `net4309` at
  `_26016_/A`, both on Metal3 (`antenna_summary.rpt`).
- Global-route congestion: the full log reports 88 overflow units: Metal2 17,
  Metal3 69, Metal4 2. The captured hotspot CSV has 70 locations and its
  rounded usage-minus-capacity values sum to 86 (Metal2 15, Metal3 69, Metal4
  2). It is a coordinate map, but it does not account for two Metal2 overflow
  units; regenerate/reconcile this map before treating the location-level map
  as complete. The full per-layer resource/demand/usage summary is in
  `global_route.log`.
- The same CI run completed routed DRC (zero), KLayout DRC (zero), LVS, setup
  and hold checks. Final metrics show positive worst setup and hold slack in
  all corners. The original antenna violations remain open.

Raw overflow map provenance: `/scratch/wzhang20/eda/physical_bdd/overflow.csv`.

## Congestion replay (2026-12-02)

A CPU replay from the baseline pre-GRT ODB (Slurm job 3005704) emitted
[`congestion_replay_20261202.rpt`](congestion_replay_20261202.rpt) and its
parsed coordinate/direction table
[`congestion_replay_20261202.csv`](congestion_replay_20261202.csv). The replay
reports 93 overflow units (Metal2 18, Metal3 73, Metal4 2), which agrees with
the parsed 93 units. The original CI run reports 88 (Metal2 17, Metal3 69,
Metal4 2). This rerun is therefore a separate congestion sample, not an exact
location reconstruction of the CI run. The router report includes direction
and bounding boxes; its CSV labels vertical rows `Metal2_or_Metal4` because the
report format does not identify a specific layer there. The run script and log
are preserved alongside the report.
