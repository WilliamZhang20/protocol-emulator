# Candidate-4 FIFO + CTS-6 physical experiment (job 3009363)

This experiment combines the candidate-4 two-byte RX FIFO with
`CTS_SINK_CLUSTERING_SIZE=6`. The exact input/source hashes and matched-run
conditions are in [`experiment_manifest.json`](experiment_manifest.json).
The compact current status and completed-stage hashes are in
[`progress.json`](progress.json); copied PNR reports are under `reports/`.

## Completed GRT stage

At global routing the combination reports 545,900 µm² standard-cell area,
GRT overflow 28 (Metal2 5, Metal3 18, Metal4 5), 2,767,629 µm wire and
284,065 vias. The matched FIFO/default-CTS run 3007372 has GRT overflow 28,
2,756,253 µm wire, 282,174 vias, and 539,388 µm² standard-cell area. Thus the
combination keeps the FIFO run's GRT overflow count, while using 6,512 µm²
(+1.21%) more standard-cell area, 0.41% more wire and 0.67% more vias at this
stage. The no-FIFO/CTS-6 reference 3007462 reports 15 overflow units; the
FIFO+CTS-6 combination therefore has 13 more GRT overflow units than that
reference. This suggests the FIFO cost in route pressure remains even with
CTS-6; it is not a final physical conclusion.

## Terminal PNR results (completed 2026-12-03 15:11 UTC)

Slurm job `3009363` completed with exit 0. Exact final GDS is archived at
`gds/tt_um_protocol_emulator.gds` (SHA-256
`57547d03acf90b0d8671c69411275550ca820753630892be14293c0a0c883959`).
The detailed-route DRC count, KLayout DRC count, LVS error count, setup and
hold violation counts are all zero. Slow-corner setup slack is +0.606 ns;
fast-corner hold slack is +0.239 ns. Max slew/cap violations are zero, but
one max-fanout violation and one antenna net/pin violation remain.

| Final metric | FIFO + CTS-6 (`3009363`) | FIFO default CTS (`3007372`) | No-FIFO CTS-6 (`3007462`) |
|---|---:|---:|---:|
| Stdcell area (µm²) | 549,899 | 543,366 | 544,768 |
| Detailed-route wire (µm) | 2,079,744 | 2,071,094 | 2,062,835 |
| Detailed-route vias | 290,571 | 288,917 | 288,436 |
| Slow setup slack (ns) | +0.606 | +1.477 | +0.052 |
| Fast hold slack (ns) | +0.239 | +0.253 | +0.218 |
| Fanout violations | 1 | 148 | 0 |
| Antenna nets/pins | 1 / 1 | 2 / 2 | 2 / 2 |
| Routed DRC / KLayout DRC / LVS | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| PDN findings / illegal overlaps | 834 / 22 | 834 / 22 | 834 / 22 |

The combination removes 147 of the FIFO control's fanout violations and one
antenna violation, with positive final setup/hold slack. It costs 1.20% stdcell
area and 0.42% routed wire versus FIFO/default CTS; relative to no-FIFO/CTS-6,
it has 0.94% more area and 0.82% more wire, while setup slack improves by
0.555 ns and one antenna violation is removed at the cost of one fanout
violation. Total estimated power is 9.182 mW (vs 7.859 mW FIFO/default CTS,
9.058 mW no-FIFO/CTS-6). This is a physical trade, not a zero-exception
signoff result: the inherited config has `ERROR_ON_ILLEGAL_OVERLAPS=false`,
22 overlaps and 834 PDN findings remain, and the antenna/fanout violations
remain nonzero.

The integrated flow reports route DRC 0, KLayout DRC 0 and LVS 0; however,
the full-rule standalone Magic scan is separate. Its first attempt (`3009390`)
failed because the expected `reports/` output directory did not exist. Fixed
retry `3010414` completed successfully and its report is archived under
`reports/drc.magic.rpt` with exact GDS provenance in
`reports/classification_dynamic.json`. It reports **116,190 raw markers**;
the classifier places all marker centers inside the two SRAM macro boxes
(58,097 and 58,093 markers; zero outside and zero ambiguous). Per-rule counts
match two standalone SRAM scans except +5 N-well spacing and +9 contact-overlap
boundary markers. This localizes the raw Magic markers to the SRAM integration;
it is not a clean Magic report or independent SRAM qualification. The CI
precheck is now also complete and passed all nine checks on its own exact GDS.

Raw final metrics, KLayout report, LVS reports, manufacturability report and
checksums are under `reports/final/`. The full numerical comparison is in
`reports/final/terminal_summary.json`.

## Final-ODB diagnostic replay

Slurm job `3013299` replays this exact P10 RTL/CTS/FIFO source in
`/scratch/wzhang20/eda/p10_final_odb_replay_20261203` with run tag
`p10_final_odb`. It retains the final routed ODB for post-route
`check_power_grid`, fanout endpoint, and antenna endpoint evidence. The run
uses the new post-extension PDN verifier and has
`ERROR_ON_PDN_VIOLATIONS=true`. Job `3013247` was canceled while still pending
before the verifier change was ready; it produced no run output. The replay
manifest in the scratch directory records the flow plugin and config hashes.
