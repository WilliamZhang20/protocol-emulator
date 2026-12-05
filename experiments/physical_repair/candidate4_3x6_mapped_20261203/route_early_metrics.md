# Candidate-4-native 3x6 early physical metrics (job state 2026-12-03)

The rows share the candidate-4 no-FIFO/FIFO physical configs and matched 3x5
controls. GRT metrics are final for the global-route stage; DRT repair is still
running, so the DRT counts below are intermediate and are not final DRC.

| Variant | GRT overflow | Wire (µm) | Vias | GRT stdcell area (µm²) | Fanout at GRT |
|---|---:|---:|---:|---:|---:|
| Candidate 4 3x5 no-FIFO control | 13 (M2 1, M3 9, M4 3) | 2,741,522 | 282,027 | 537,736 | see control report |
| Candidate-4-native 3x6 no-FIFO (3008462) | 22 (M2 4, M3 16, M4 2) | 3,032,352 | 319,512 | 594,263 | see run state |
| Candidate 4 3x5 + RX FIFO control | 28 (M2 5, M3 18, M4 5) | 2,756,253 | 282,174 | 539,388 | 146 |
| Candidate-4-native 3x6 + RX FIFO (3008422) | 40 (M2 7, M3 28, M4 5) | 2,985,494 | 318,141 | 599,227 | 155 |

No-FIFO 3x6 vs 3x5: +9 overflow units, +10.6% wire, +13.3% vias,
+10.5% stdcell area. FIFO 3x6 vs 3x5 FIFO: +12 overflow units, +8.3% wire,
+12.7% vias, +11.1% GRT stdcell area, +9 fanout.

| Variant | First DRT pass violations | First optimization pass | Current later iteration |
|---|---:|---:|---|
| 3x6 no-FIFO | 31,565 (M2: 15,307 shorts, 7,824 spacing, 3,671 rechecks) | 19,386 | Job 3008462 completed. Antenna reroute inserted 31 diodes; final DRT checker clear, KLayout DRC 0 and LVS 0. Four antenna nets/pins remain. Slow setup WNS −2.070 ns (51 violations), max fanout 153, slow slew 9. PDN 834 and overlap 22 findings have disabled gates; Magic DRC skipped. See `candidate4_3x6_nofifo_3008462/`. |
| 3x6 + FIFO | 30,243 (M2: 14,750 shorts, 7,470 spacing, 3,376 rechecks) | 18,643 | First route and antenna-repair reroute both completed with 0 internal DRT violations and `Checker.TrDRC` clear. Antenna repair inserted 39 diodes; post-reroute antenna check still reports 3 sinks: bank1 SRAM input bits 6 and 20, plus `_54856_/A`. All-corner STA and Magic processing are active. Targeted ECO job 3008893 is queued from the route checkpoint. |

The first DRT pass outputs 2,267,446 µm/323,102 vias without FIFO. Router
repair counters fluctuate during iteration and must not be interpreted as
final design-rule counts. Job 3008462 is complete and its terminal-stage
exceptions are recorded above and in its archive. Job 3008422 remains live;
the zero DRT checker is not final signoff while antenna, STA, Magic and other
downstream checks remain unresolved.
