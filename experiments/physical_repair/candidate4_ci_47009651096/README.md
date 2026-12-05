# Candidate 4 physical CI evidence

Source: isolated candidate-4 commit `d576fa0` (four shifters, five
timer/counters, two IO, three logic, CRC; generic compare/capture present;
no two-byte RX FIFO). GitHub workflow
[47009651096](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/47009651096).
The GDS job completed successfully in about 3 h 10 min. The run used the
standard IHP SG13CMOS5L three-corner flow. The Tiny Tapeout precheck is still
running at capture time; the GL job failed during Python test-module import,
before pin behavior ran, because its test asserted stale A3H PE-held cells.

## Physical findings

| Metric | Candidate 4 CI result |
|---|---:|
| Standard-cell area | 539,385 µm² |
| SRAM macro area | 98,838.5 µm² (2 macros) |
| Total placement utilization | 52.83% |
| Standard-cell utilization | 48.62% |
| Global-route overflow | 81 units: Metal2 16, Metal3 60, Metal4 5 |
| Routed DRC | 0 |
| KLayout DRC | 0 |
| LVS | 0 differences/errors |
| Antenna | **1 violating net / pin** (`net358`, SRAM bank 1 input bit 15, Metal3) |
| Max-fanout violations | **144 at fast, typical, and slow corners**: 140 clock-buffer leaves and 4 non-clock outputs |
| Max-slew violations | 0 at all three corners |
| Max-cap violations | 0 at all three corners |
| Worst setup slack | +0.314 ns, slow corner |
| Worst hold slack | +0.254 ns, fast corner |
| PSM power-grid shape findings | 971,490 reported; flow config suppresses this gate |
| Magic DRC | Disabled by flow config; 44 illegal-overlap findings waived |

Compared with the older `12bfff8` baseline's 519,833 µm² standard-cell area
and 51.2% utilization, candidate 4 adds 19,552 µm² (+3.76%) and 1.63
percentage points of total utilization. Its 81 overflow units improve on the
baseline's 88, but congestion remains and Metal3 accounts for 60 units. These
results are from distinct source revisions and should not be mixed as an
isolated change attribution.

This is a useful physical build, but it is **not zero-exception signoff**:
fanout, antenna, congestion, power-grid findings, skipped Magic DRC and the
unfinished precheck/GL gates remain. The GL failure was a stale test
expectation, not a behavioral pass. A gate-safe dynamic assertion has been
prepared in the isolated candidate worktree; rerun CI after the current
workflow is terminal.

The antenna repair stage reduced the pre-repair violations but left the one
`net358` violation. Both pre-repair and final antenna reports are preserved.

The four non-clock fanout violators are `fanout1212/X` (fanout 10, limit 8),
`_53419_/Q`, `fanout1284/X`, and `fanout4917/X` (each fanout 9, limit 8).
The final DEF/SPICE cross-check identifies `_53419_/Q` as `fabric.rd_length[4]`
(the reader-length control bit). The other three are post-route buffer outputs:
`fanout1212/X` drives eight logic sinks plus two antenna diodes;
`fanout1284/X` drives five logic sinks, one wire pin, and three antenna diodes;
`fanout4917/X` drives five buffer inputs and four antenna diodes. Thus three
of the four residual non-clock violations include antenna-repair diode load;
simply adding another buffer may interact with the remaining antenna issue.
The 140 clock-buffer leaf violations are separate and dominate the count.
See `fanout_violators.txt` for the extracted STA list.

The preserved source artifacts are `metrics.json`, `metrics.csv`,
`openroad-globalrouting.log`, `antenna.rpt`, `antenna_summary.rpt`,
`drc.klayout.json`, `lvs.netgen.rpt`, `manufacturability.rpt`, and
`config_merged.json`.
