# Candidate-4 same-resource alternate arrangement (PNR job 3009745)

This is a controlled physical comparison of the active candidate-4 FIFO
arrangement (`crc6cand_4`) with alternate compiler arrangement `crc6cand_3`.
The isolated input source copies the candidate-4 FIFO/default-CTS PNR tree
used by job 3007372. Only the cell-kind assignment in `src/mesh.v` changes;
resource counts, FIFO RTL, floorplan, PDK, constraints, and physical-flow
configuration match the control. The exact kind map and source hashes are in
[`experiment_manifest.json`](experiment_manifest.json). The current
observations and report hashes are in [`progress.json`](progress.json).

## Completed stages

- Compiler mapping: both maps cover 379/1,030 generated stress designs and all
  30 standalone designs in the archived full-corpus screen. The cached
  geometry estimate is not a physical-placement result.
- Yosys mapped standard-cell area: 427,978.782 µm² alternate vs 428,167.8576
  µm² control (−0.044%); sequential area is unchanged at 101,014.9056 µm².
- Nominal post-CTS checkpoint: max-fanout violations 143 vs 146; hold WNS
  −0.0644509 vs −0.0800184 ns; setup WNS 0 for both at this stage/corner.
- Post-GRT nominal checkpoint: max-fanout violations remain 143, max slew is
  zero, and setup/hold WNS report zero before detailed route.
- Initial global route: standard-cell area 537,912 vs 539,388 µm² (−0.27%);
  GRT overflow 35 vs 28 (M2 11 vs 5, M3 19 vs 18, M4 5 vs 5); wirelength
  2,771,236 vs 2,756,253 µm (+0.54%); vias 282,656 vs 282,174 (+0.17%).
  This indicates a small area decrease with worse global-route pressure.

## Terminal physical result (job 3009745)

PNR completed with exit code 0. The exact final GDS is archived under `gds/`
(SHA-256 `6900e248ea9b4ee197c252d53512f04820a70888d6576f50db66cdba74e3ef7b`);
terminal metrics, route log, KLayout report, LVS report, and manufacturability
report are under `reports/`.

| Final metric | Alternate | Matched FIFO/default-CTS control | Assessment |
|---|---:|---:|---|
| Stdcell area | 541,996 µm² | 543,366 µm² | −0.25% vs control at final stage |
| Global-route overflow | 35 | 28 | Worse by 7 |
| Global-route wire / vias | 2,771,236 µm / 282,656 | 2,756,253 µm / 282,174 | +0.54% wire / +0.17% vias |
| Detailed-route wire / vias | 2,089,077 µm / 290,096 | 2,071,094 µm / 288,917 | +0.87% wire / +0.41% vias |
| Slow setup WNS / violations | −1.506 ns / 28 | +1.477 ns / 0 | Fails setup |
| Fast hold WNS / violations | +0.253 ns / 0 | +0.253 ns / 0 | Passes hold |
| Route DRC / KLayout DRC / LVS | 0 / 0 / 0 | 0 / 0 / 0 | Configured checks pass |
| Fanout violations | 145 | 148 | Small improvement, still nonzero |
| Antenna nets/pins after repair | 4 / 4 (47 diodes inserted) | 2 / 2 before ECO | Not clean |
| Magic overlap findings | 22 | 22 | Gate disabled |

The alternate placement is a **no-go** for the current objectives: its minor
area reduction does not offset negative slow-corner setup, 28 setup
violations, worse route pressure, and residual antenna/fanout findings. The
standalone full-rule Magic attempt `3009747` failed before running DRC because
the output directory was missing at the actual `STEP_DIR/reports` path. Fixed
retry `3010566` completed with exit 0. Its report contains **116,192 raw
markers**; dynamic classification places all centers inside the two SRAM
macro boxes (58,097 and 58,095; zero outside/ambiguous). Per-rule differences
against two standalone SRAM reports are +6 N-well spacing and +10 contact
overlap boundary markers. This localizes the raw findings to SRAM integration,
but it is not a clean Magic report or independent SRAM qualification. Report,
log, classifier output, hashes, and Tcl wrapper are archived under `reports/`.
PDN/overlap gates remain open. The result is not the historical `anneal0-LR`
arrangement.

Matched control reports are under the root repository's
[`candidate4_fifo_vs_nofifo_3007372_3007430`](../candidate4_fifo_vs_nofifo_3007372_3007430/)
archive; the exact control run is FIFO/default CTS job 3007372. The terminal
PNR outputs listed above are collected; raw working runs remain under
`/scratch/wzhang20/eda/candidate4_arrangement_cand3/`. P11's separate Magic
scan is complete; only independent disposition of the residual PDN/overlap
findings remains open.
