# Two DMA pairs on two single-port banks

See the [compression and SRAM orientation results](COMPRESSION.md) and the [6deefde controller and routing study](ARCHITECTURE.md) for the later credit and placement experiments.

## What the second pair buys

The second pair lets two configured shifters stream simultaneously. The
compiler uses this in the dual TX and dual RX fixtures. It does not
increase the bit rate of one UART or SPI port. Keep independent per-stream
addresses, credits and FIFOs so a stalled endpoint cannot block another.
A single arbiter for both banks could accept only one transfer each cycle.
Keep one round-robin arbiter per bank. Two writes to different banks can
then complete in the same cycle.

Run `bash experiments/switch_grid/dma_placement/throughput.sh` from the
repository root. The RTL test replaces the fabric with always-ready sinks
and always-valid sources. It uses the normal SRAM models, starts both
streams together and counts cycles from start through the last byte at
the mesh read port or the SRAM write grant. The host is idle.

| Workload | Bytes | Read cycles | Write cycles |
|---|---:|---:|---:|
| One stream | 256 | 515 | 258 |
| Two streams, separate banks | 512 | 515 | 258 |
| Two streams, same bank | 512 | 516 | 514 |

The two-entry readers each stop issuing when their outstanding and
queued bytes fill both slots. This leaves room to interleave reads
on one bank. Writes already approach one grant per cycle, so put
concurrent receive buffers in opposite banks when possible. These
measurements isolate memory bandwidth. Protocol rates also depend on
the pin schedule, word network and shifters.

## Area

Run `bash experiments/switch_grid/dma_placement/area.sh LIB [REV]` with
the IHP sg13cmos5l standard-cell typical 1.20 V 25 °C Liberty file.
Omit REV for the worktree. Yosys 0.67+111 with ABC produced these
flattened estimates for mesh_soc with the fabric and SRAM wrappers
black-boxed. The host interface, shifter muxes, SRAM pin registers,
physical hold cells and placement overhead are outside this comparison.

| Configuration | Mapped area (µm²) |
|---|---:|
| Single pair at 4ccc788 | 22,790 |
| Dual pair at 74d2571 | 36,669 |
| Masked round-robin arbiters | 35,266 |
| Also reuse second reader credit state for the end tag | 34,082 |
| Also store the queue head only once | 33,205 |

The cumulative changes recover 3,464 µm² (9.4% of this block).
The historical comparison includes intervening changes. It is an
estimate of incremental cost, not a whole-chip area measurement.

The first reader keeps its original tag counter. Its start handling
differs from the second reader when software writes start while busy.
The second reader's last-byte test depends on a two-entry FIFO and
permanent enable. Revisit it if the issue policy or FIFO depth changes.
The packet queue retains its registered host output and the original
full-queue behavior, including a simultaneous pop.

## Physical comparison

The published eight-guide layout at [74d2571](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/49321659518) scored 0.741 on the final DEF. The smaller dual DMA mapped to 507,030 µm² for the whole design, down from 511,930 µm². These are synthesis areas before placement and buffering.

The table uses the same smaller netlist, both DMA FIFO zones and the SRAM LEF from IHP-Open-PDK 2bbec755. Each row uses the same seed and differs only in the guide count per PE. Measurements are at the first global route, before timing repair.

| Guides | PE Spearman | Mean / max switch offset µm | Overflow | Global wire m |
|---|---:|---:|---:|---:|
| 6 | 0.7274 | 89 / 137 | 246 | 3.800 |
| 7 | 0.7451 | 88 / 128 | 278 | 3.855 |
| 8 | 0.7464 | 91 / 115 | 444 | 3.884 |
| 9 | 0.7429 | 93 / 121 | 176 | 3.794 |

The nine-guide layout retained 95 of 95 tracked pin-side registers and
226 of 228 edge configuration latches in the upper strip. It gave the
lowest overflow and shortest global wire estimate in this sweep.

With normal clock-tree settings, detailed routing left two Metal2 shorts
near the clock delay buffer. Assigning triple spacing at nominal width
to the root clock alone during detailed routing cleared both. The final
local DEF scored 0.749 with mean / maximum switch offsets of 94 / 120 µm.
Extracted worst setup was +1.8847 ns and hold was +0.2622 ns. Detailed
wire length was 2.792 m versus 2.774 m at 74d2571. Area improved while
wire length increased slightly.

Run the power-grid check with `PDK_ROOT` set to the same IHP checkout
used to generate the layout. Its SRAM abstract has multiple supply
ports per pin. Using the older repository abstract changes the available
routing resources and invalidates the congestion comparison.
