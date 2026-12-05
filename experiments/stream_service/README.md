# Host RX service and FIFO experiment

## Question

The candidate-4 continuous `streams_rx2.spt` chip-pin test runs two UART
receivers and one transmitter at 3.125 Mbaud (50 MHz clock, 160 cycles per
8N1 byte). One receive stream goes to the SRAM writer; the other is host-held
at shifter cell 9; transmit uses the SRAM reader. The original one-byte host
register overran. This experiment separates SRAM arbitration from host-drain
latency and tests a generic second byte of receive elasticity.

## SRAM trace on the original one-byte register

Run: `TRACE_HOST_SERVICE=1 CHIP_PROGRAM=streams_rx2 make sim SIM=verilator`.
RTL-only probes are explicitly disabled when `GATES=yes`; gate-level tests
continue to use only top-level pins.

The overrun reproduced. Over 917 traced cycles:

| Bank | Requests by client `{host, reader, writer}` | Grants | Waits | Conflict cycles |
|---|---:|---:|---:|---:|
| 0 | `[8, 3, 0]` | `[8, 3, 0]` | `[0, 0, 0]` | 0 |
| 1 | `[0, 0, 4]` | `[0, 0, 4]` | `[0, 0, 0]` | 0 |

The single host RX register's occupancy high-water was one. The reader queued
and outstanding high-water marks were both two; writer queue high-water was
one. No SRAM request waited, and neither bank had a cycle with multiple
requesters. This trace points to host RX service latency, not SRAM bandwidth.

## Two-byte generic host RX queue

Each shifter tile now has a two-byte FIFO behind the same host-visible
`rx_full`/`rx_hold`/`rx_pop` interface. It is protocol-independent and does
not alter SRAM ports or stream endpoints. At the same line rate, the exact
continuous pin test passed all expected bytes on both receive links and the
transmit link. Cell 9 reached occupancy two; no overrun was recorded. Ten
host polls completed, with durations 136, 156, 240, 198, 188, 200, 200, 200,
228, and 270 cycles. The SRAM trace still had zero waits/conflict cycles:
bank 0 requests/grants were `[8, 8, 0]`; bank 1 requests/grants were
`[8, 0, 8]`.

This proves the FIFO fixes this finite eight-byte test at 3.125 Mbaud. It does
not prove sustained unbounded traffic: average host poll time exceeds the
160-cycle byte interval, so a longer continuous stream still needs a sustained
rate test and a declared host service contract.

### Sustained 32-byte comparison and faster host polling

To separate finite FIFO elasticity from sustainable service rate, the same
2-RX/1-TX workload was extended to 32 bytes per stream. With the original
five-read polling sequence, the two-byte FIFO still overran at poll 6; the
FIFO reached occupancy two and SRAM waits/conflicts remained zero. The RTL
host-drain schedule, rather than SRAM bandwidth, was below the arrival rate.

An optional `FAST_HOST_RX_POLL=1` mode reads only the status/overrun bytes
needed for the active host-held stream. The 32-byte workload then passed on
the original one-byte RX implementation: all RX/TX data matched, 65 polls
completed, steady busy polls took 108 cycles (below the 160-cycle byte
interval), the RX high-water remained one, and both SRAM banks had zero waits
and conflict cycles. Thus this workload does not require the two-byte FIFO if
the host uses the faster service schedule. The FIFO remains a useful finite
burst cushion, with a measured +3.18% isolated shifter-tile area cost; it is
not a substitute for a declared host service rate.

With the FIFO variant and fast polling, the 32-byte test also passed at 2.5,
3.125 and 3.571 Mbaud (200, 160 and 140 clocks per byte). At 4.167 Mbaud
(120 clocks per byte), it overran at poll 12: busy polls took 144 clocks,
FIFO occupancy reached two, and the host could not keep up. All four points
had zero SRAM waits/conflict cycles. This brackets the tested schedule's
failure between 3.571 and 4.167 Mbaud; it is not a universal maximum-rate
claim because the test used one deterministic stream phase and host schedule.
The original one-byte RTL also passed at 3.571 Mbaud with fast polling (57
polls, RX-full high-water one), so the FIFO is not needed at or below that
measured point for this schedule.

## Standard-cell area proxy

Standalone `tile_shifter` synthesis with the IHP SG13CMOS5L typical library
(`sg13cmos5l_stdcell_typ_1p20V_25C.lib`) gives:

| Variant | Standard-cell area per shifter tile | Sequential area | Sequential cells |
|---|---:|---:|---:|
| One-byte host register | 31,862.91 µm² | 11,757.31 µm² | 240 DFF + 36 config latches |
| Two-byte host FIFO | 32,874.77 µm² | 12,296.19 µm² | 251 DFF + 36 config latches |
| Delta | +1,011.87 µm² (+3.18%) | +538.88 µm² | +11 DFF |

For four candidate-4 shifters, the isolated-tile synthesis delta projects to
about 4,047 µm², approximately +0.78% of the 519,833 µm² standard-cell area
reported by the older `12bfff8` physical run. This is a synthesis proxy, not
post-placement area: it excludes top-level buffering, placement, clock tree,
and route effects. No physical headroom conclusion follows from it; the
baseline global route already reports 88 overflow units.

The first valid full-chip LibreLane synthesis of candidate 4 plus generic
compare/capture and the FIFO reports 428,167.86 µm² standard-cell area,
101,014.91 µm² sequential area, and both SRAM macros retained. Against the
older `bdd424d` synthesis report this is +12,509.76 µm² (+3.01%), but the
source changes are combined, so this is not an isolated FIFO delta. The run
stopped before placement; its synthesis report and comparison limits are
preserved in [full_chip_synth_metrics.json](full_chip_synth_metrics.json).

The completed no-FIFO candidate-4 CI synthesis provides the controlled
comparison: both it and the FIFO synthesis use Yosys 0.66 and the same
candidate-4 generic compare/capture source. The FIFO adds 3,373.12 µm²
(+0.794%) standard-cell area, 2,155.51 µm² sequential area, and 149 cells at
full-chip synthesis. This isolates synthesis area, not placement or routing
effects. Full-chip FIFO PNR job `3007372` completed in 1h32m. It gives a
controlled local physical data point, not a clean signoff:

| Metric | Candidate-4 + FIFO result |
|---|---:|
| Stdcell / SRAM macro area | 543,366 / 98,838.5 µm² |
| Core utilization | 53.155% total; 48.981% stdcell |
| Global-route overflow | 28 total (M2 5, M3 18, M4 5) |
| Detailed-route DRC | 0 after 5 optimization iterations |
| Post-repair antenna | 2 violating nets / pins remain; 41 diodes inserted |
| Max fanout violations | 148 at each reported corner |
| Max slew / capacitance violations | 0 / 0 |
| Worst setup slack (slow) / hold slack (fast) | +1.477 / +0.253 ns |
| KLayout DRC / LVS | 0 / 0 |
| Magic DRC | skipped; `magic__drc_error__count` absent |
| PDN findings / illegal overlaps | 834 / 22 reported |

The route DRC checker and KLayout DRC passed, and LVS passed, but antenna
repair did not eliminate two pins (`net391` at SRAM bank 1 input 11 and
`net4386` at `_46927_/A`). The flow explicitly skipped Magic DRC. GRT still
warned on congestion; its 28 overflow units are unchanged from the earlier
pre-repair GRT report. The final checker also reports 834 PSM findings and 22
Magic illegal overlaps, so this is not zero-exception signoff. The full flow
log and `runs/fifo/final/metrics.json` are in the scratch snapshot
`/scratch/wzhang20/eda/candidate4_fifo/`.

The final antenna-check report localizes the residuals: `net391` reaches
`fabric.memory.bank1.ram.pin.in[11].ff.sram_pin_cell/D` with cumulative Metal3
ratio 339.68 against a 200 limit; its route is on the SRAM1 edge. `net4386`
reaches `_46927_/A` with cumulative Metal3 ratio 216.58 against 200; that
instance is at approximately (776.16, 170.10) µm. The config allows one DRT
antenna repair reroute (`DRT_ANTENNA_REPAIR_ITERS=1`); the global antenna pass
reduced 39 violations to 2 after 41 diodes. These locations and ratios make a
targeted additional repair trial measurable. Slurm job `3008033` is queued to
insert one ECO diode at each violating sink from the detailed-route checkpoint
and reroute affected nets; its result is not yet available. This does not claim
zero residual antenna violations.

Candidate-4 no-FIFO CI reports 81 global-route overflow units, but it is a
different flow invocation and not the matched control. The exact-config local
no-FIFO job `3007430` began after the FIFO run completed; it is running now.
The CTS-clustering run `3007462` remains queued behind that control.

The two local snapshots were diffed before relying on this control: their
LibreLane config files are identical, and `src/` differs only in
`tile_shifter.v` (the two-byte queue implementation). Thus the FIFO/no-FIFO
local route pair isolates the FIFO RTL; CI remains a cross-flow comparator.

## What the candidate mapping does with two RX streams

The candidate-4 `streams_rx2` image does not route both RX streams into SRAM.
Its `.mesh.json` assigns `recv0` to the one SRAM `writer` endpoint and `recv1`
to `port: host` at shifter cell 9. Both no-FIFO and FIFO candidate runs
overrun under the default poll, which reads both status bytes (and both
overrun bytes) on each iteration. A targeted test with
`FAST_HOST_RX_POLL=1`, which reads only the bytes needed for the active
host-held stream, passes with the two-byte FIFO and fails with the one-byte
register. This separates two effects: efficient host polling is required for
this continuous stream, and the FIFO provides enough elasticity for the
tested schedule. It remains bounded evidence, not a sustained-rate guarantee.
SRAM traces show zero wait/conflict saturation, so this is not evidence for
more SRAM bandwidth. The failure is caused by the host poll schedule, not an
injected 997-cycle delay.

The compiler study has a prior `STREAMS2` prototype that gives the fabric a
second reader/writer pair, allowing both receives to land in SRAM. It passed
the two-RX/one-TX pin test, but its GDS was not timing-clean: +5.0% stdcell
area, slow setup slack -0.725 ns and fast hold slack -0.136 ns, despite routed
DRC/KLayout DRC/LVS all zero. The extra endpoints do not add SRAM macro ports;
each bank still accepts one request per cycle. The compiler architecture study
documents a bank-paired alternative (one reader/writer pair per bank) that
reduces each arbiter from five clients to three but constrains a region to one
bank. Neither alternative has candidate-4 physical evidence.

So the experiment is now split into distinct hypotheses: (1) FIFO elasticity
for finite host-service gaps, measured by `3007372`; (2) a second generic
stream endpoint to route a concurrent RX stream directly to SRAM; and (3) a
per-bank endpoint/arbiter topology to recover timing. Compare the latter two
on exact `streams_rx2` and `streams_tx2` service schedules, with zero loss,
SRAM wait/conflict counts, bounded latency, and full PPA/route/signoff. Do not
describe an endpoint addition as extra macro bandwidth.

## Gates and remaining work

- `make lint`: passed after the FIFO change.
- `make synth-check`: passed with both SRAM macros retained.
- `make chip-synth-check`: passed with zero loops or other synthesis issues.
- Exact `streams_rx2` RTL pin test: the FIFO passes under targeted fast host
  polling; the one-byte version overruns under that same schedule. Both
  variants overrun under the default dual-status-byte poll.
- Full `make sim SIM=verilator`: the compiled-program regression passed,
  including `streams_rx2`; the separate I3C pin test still fails at five of
  eight ENTDAA identity bytes. The full result XML is preserved as
  [full_pin_results.xml](full_pin_results.xml). This I3C failure predates and
  is independent of the host RX FIFO experiment.
- Structured baseline/FIFO comparison and area proxy:
  [host_service_fifo_results.json](host_service_fifo_results.json).
- Rate-sweep `.spt` inputs and raw simulator logs are preserved in
  [rate_sweep](rate_sweep/), including the one-byte baseline run at 3.571 Mbaud.
- Measured: deterministic 32-byte rate points at 2.5, 3.125, 3.571, and 4.167
  Mbaud under fast host polling, plus one-byte baseline points at 3.125 and
  3.571 Mbaud. A start-delay sweep covers 3.571 and 4.167 Mbaud on the 3x5
  FIFO build. Still unmeasured: broader poll-cadence/phase coverage, longer or
  back-to-back workload envelope, and product-level service contract.
- FIFO full-chip PPA and route checks are now measured as above. A matched
  no-FIFO local physical result is still needed to attribute placement/route
  deltas; CTS clustering is a separate follow-on.
- The first local candidate-4 + FIFO LibreLane attempt (Slurm `3007266`)
  stopped during config load because the Tiny Tapeout `src/config.json` omits
  LibreLane's required `DESIGN_NAME` and `VERILOG_FILES` keys. It produced no
  physical evidence. Retry `3007305` added the required config fields but
  used source paths relative to the wrong directory. Retry `3007313` corrected
  those paths and synthesized, then stopped before placement because the
  config lacked the die area and Tiny Tapeout DEF/power-pin settings. Retry
  `3007338` included them but lacked the `tt/` DEF template tree. The tree is
  now linked into the isolated snapshot. Full PNR job `3007372` completed with
  DRT/KLayout DRC and LVS zero, two antenna violations, Magic DRC skipped, 834
  PSM findings, and 22 overlaps. Candidate-4 no-FIFO CI run `47009651096` has
  completed GDS; precheck remains in progress and its GL test failed before the
  pin tests on a stale source-table assertion.
- SRAM endpoint/macro expansion is not justified by this workload's trace.
  Revisit it only if another product workload shows bank wait/conflict cycles.
