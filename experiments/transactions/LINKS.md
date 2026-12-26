# USB and Ethernet hardware tradeoffs

The following is the original isolated study. The [integrated design](../../docs/GRID15.md#primary-packet-controls) now uses packet-triggered rewind without the dedicated deadline counter. See [whole-chip results](IO.md).

Start with **one shared receive fault path** for a selected shifter. Feed
its result into both packet metadata and a fabric-visible predicate that can
inhibit a reply. Then try SRAM rewind on one reader. Keep clock recovery
programmable for now.

These are isolated RTL experiments on the existing GRID15 design. No change
to the chip or the 266/318 strict pin-test baseline is implied. The inputs
and outputs that need routing are a major part of the decision.

## Area and scope

Yosys/ABC, SG13CMOS5L typical 1.20 V, 25 °C. Rounded mapped cell area in
µm². Reference byte shifter with 24 wired sources ≈23,450 µm² in the earlier
tile sweep. Percentages below refer to that tile, not the die.

| Probe | µm² | Benefit and cost boundary |
|---|---:|---|
| Sticky dual-high detector | 93 | One pair, over an externally supplied active interval. Covers Ethernet 11 and USB SE1. |
| USB header and fault guard | 537 | Check SYNC, PID complement, exact DATA0/1 and receive faults. Requires a completed-byte tap, partial-word indication and decoder errors. |
| Reader rewind | 310 | Holds ownership until ACK, restarts from original base and length on retry. |
| Dedicated ACK window | 1,276 | Exact two-byte ACK, rejection and 1,056-clock deadline. Reuse existing timers and compare resources where available. |
| Ten-byte flop store | 6,561 | Storage and indexed read only. Still needs addressing, ACK and replay control. |
| Phase counters | 341–664 | Three sampling strategies, excluding output delay flops, delimiter acquisition, line interface and recovery after loss of lock. |

The first two total about 630 µm² (2.7% of one byte shifter). Rewind with
its own ACK window is about 1,586 µm² (6.8%). These sums exclude source
selection, configuration, SRAM write interlocks, clock trees, placement,
routing and timing closure. Replicating a guard per shifter scales the
logic fivefold. A shared guard limits simultaneous monitored links. Compare
a fixed boundary attachment against a routed attachment before choosing.

## Receive faults

The existing shifter already detects stuffing and Manchester errors.
Its end-following path holds a completed byte and can discard partial
bits. Firmware saw identical bytes and status for clean, partial-byte,
SE1 and short-EOP raw captures. Preserve the fault before dropping bits.
The tile's three local outputs currently carry active, data and pulse.
Explore a configurable replacement for one output, checking whether the
workload still needs all three. Gate the armed reply before consumption.

The guard test sweeps all 256 PID values. Only C3 and 4B pass DATA
classification. Bad SYNC, decoder error, dual-high and partial-word stimuli
suppress eligibility, and the following clean control succeeds. The line
latch holds a one-cycle violation through end of frame. Ethernet should OR
it into final error status without aborting or joining frames. Verify the
external squelch actually permits 11 before spending dedicated gates on it.

These tests inject decoded events. They assume start precedes the byte
strobes and finish follows the last one. They do not verify tap alignment,
missing-stuff detection in the responder, token length, payload CRC or EOP
duration. The existing CRC check and program-level EOP guard remain necessary.

## Packet replay

Reuse the programmed reader region. Freeze base, length and data while held,
including after DMA reports done. Start the ACK window at transmitted EOP,
excluding local echo. A bad or unrelated next packet closes the window.
A retry restarts the idle reader. A clean ACK commits and permits the
endpoint toggle to advance. The example deadline is a study parameter.

The actual stream_reader passed 45 combinations of lengths 2–10 and
0–4 cycles of injected stalls, each with two retries and a final commit.
The first byte appeared within six clocks **after restart** with a one-cycle
memory response. The controller test drives ACK and expiry directly. The
ACK decoder is tested separately with ACK, NAK, extra byte, partial byte
and timeout. No contention bound, full wire turnaround or host ownership
interlock was proven. Test a new IN token arriving before timeout and during
refill, host overwrite, reset and lost ACK before integrating this option.

## Ethernet clock recovery

Each result counts exact recovery of every bit from preamble through FCS on
16 seeded 60-byte bodies. The probes start at the first preamble rise.
They use the same jitter generation as the compiler's link_edges.py.
The production column is a separate, stricter end-to-end pin test.

| Boundary jitter | Production | Fixed +1 | Track 4–6 clocks | Two-event filter +1 |
|---|---:|---:|---:|---:|
| 0, ±2, ±5 ns each | 16 | 16 | 16 | 16 |
| ±8 ns | 16 | 14 | 16 | 10 |
| ±12 ns | 12 | 13 | 11 | 0 |
| ±15 ns | 5 | 12 | 2 | 0 |

At zero jitter, all probes passed ±200 ppm. Fixed phase lost all 16 at
each of ±1,000 and ±20,000 ppm, while both trackers passed all 16 at each
offset. Fixed sampling therefore trades away drift tolerance. No candidate
justifies replacing the current receiver. A future test should combine
jitter and drift on longer frames and include the real input synchronizers.

## Reproduce from the ASIC repository

    cd experiments/transactions
    python3 link_area.py "$LIBERTY"
    iverilog -g2012 -s link_tb -o /tmp/link_tb link_options.sv link_tb.sv ../../src/stream_reader.v
    vvp /tmp/link_tb
    python3 phase_sweep.py
