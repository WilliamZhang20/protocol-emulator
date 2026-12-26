# Local program prototype

Each T, S or F has independent writable code, a PC, three static 16-bit
operands and a writable live operand. L runs a paired LUT30 state program.
There is no central instruction stream. The host writes code while stopped.
Execution reset retains the code. Configuration reset erases it.

## Programming contract

[Assembler](program.py) and [RTL](phase_pe.sv) use little-endian three-byte
words starting at byte zero. P0–P2 occupy bytes 48–53. P3 is a runtime
write port. The store depth is a power of two from 1 through 16.
A four-entry PE has 144 logical configuration bits and two PC bits.
Eight such sites require 1,152 configuration bits before routes and L.
Synthesis removes unused upper PC selector bits.

| Bits | Action |
|---|---|
| 23–21 | WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT or XFER |
| 20–18, 17–15, 14–12 | Launch, advance and branch selectors, each choosing never, always or one of six statically routed events |
| 11–8, 7–4 | True and false local PC |
| 3–2, 1–0 | Operand and one of four one-hot retirement pulses |

A word stays selected until retirement. WAIT branches on launch. DELAY
counts subsequent advances. A coincident retrigger on a conditional
self-looping DELAY restarts and suppresses the pulse. CLOCK chains intervals
without a fetch bubble. P1 and P2 supply period and phase for correction.
COUNT and STREAK can count the launch edge, saturate and expose a near
threshold. A P3 counter write reloads it. TIMEOUT takes an early predicate
before decrement, so credit wins a deadline tie. Ordinary successive
operations launch on the edge after retirement. Clear returns to PC zero.
Use positive interval values and serial widths 1–16. Raw descriptors
are trusted and have no range trap.

SHIFT receives on advances. XFER accepts left-aligned TX and independently
samples input. Bits 4–0 give width, bit 5 selects P2 low byte for the first
interval, bit 6 skips the first advance, bits 15–8 give the recurring
interval (zero selects routed steps). Hold TX valid and launch until ready.
A self-loop can take the next word at the final shift. An occupied RX slot
blocks launch unless consumed concurrently. A missed SHIFT launch sets
sticky fault until stop/reset. The F aliases TX and timer state in one
16-bit register. A transition discards the prior working value. The split
control has a separate TX register with the same instruction semantics.

[Executable examples](examples.py) cover UART center sampling and a
preframed 8N1 word, SPI duplex and two tail delays, USB response and
EOP threshold, I²C credit versus timeout, I³C discovery/barrier/private
selection, lead and phase delay. These are individual programs. The USB
codec, packet handling, CRC and full serial framing are still legacy chip
functions. The examples do not establish whole-protocol equivalence.

## Results

[Area](area.csv) is flattened SG13 typical 1.20 V 25 °C cell area in µm².
[Setup slack](slow.csv) uses OpenSTA at 1.08 V 125 °C, 20 ns, ideal clock,
zero interface delays and 10 fF output load, no routing or configuration
timing. All 20 variants had positive setup slack.

| Entries | T | S | F | Split F | A compute | B compute |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 12,056 | 12,881 | 18,471 | 19,006 | 111,755 | 123,760 |
| 4 | 13,987 | 14,650 | 20,042 | 20,927 | 125,996 | 137,443 |
| 8 | 17,973 | 19,046 | 24,735 | 25,586 | 160,528 | 172,978 |

A sums 3T+3S+2F and B sums 2T+2S+4F. At four entries sharing saves
16 flops and 885 µm² per F. B costs 11,447 µm² more. Doubling A's depth
from four to eight costs 34,532 µm². These sums exclude L, routing,
stream engines, host, SRAM, and missing serial features. Neither sum can
be subtracted from the 465,772 or 450,141 µm² whole-chip references.

* [Pressure](pressure.py) encoded all 1,354 legacy vectors without a field
  collision. After 3,648 private clock fusions, 2,124 timers take one word
  and 600 take two. Image maxima are zero for 721, one for 34 and two for
  599. There are 659 other serial sites. Static images cannot establish
  minimum depths after temporal reuse. The longest executable examples
  take four. Both grids still have four exceptions by raw counts.
* [Packed logic](packed.py) uses q0 for sampled R/W, q1 for direction,
  q2 for completion and q3/q4 for remaining delay. ABC PDR proved the
  three exported results on production paired LUTs for arbitrary input
  histories, including restart on expiration. The compiler must supply
  qualified accept and clear. This proves local packing only. The separate
  timer proof and 4,096 shifter histories are described in the README.
* [Port tests](verify.py) compare RTL to zero-delay SG13 cells across all
  depths and shared versus split F. 47,592 primary trace edges include PC
  walks, mixed random operations, queue stalls, overrun, lead and UART
  first interval. Icarus ignores unsupported specify paths. STA is separate.
* [Overlay](overlay.py) keeps legacy 3×5 placement and writes code through
  the host. Programmed timers drive routes with original outputs checked
  each running cycle after startup. The dummy delay replaces only busy and
  stop. Legacy serial data still drives pins. The two default suites passed
  52 + 28 fixtures, plus six source builds covering UART, SPI and the four
  outliers. These counts include related variants. The harness skips
  ethernet_tx_coded, i3c_sdr_target and streams_rx2_32_fast12. No claim
  of full 3×4 placement, serial lowering or whole-chip gate simulation.
* **Open I³C issue.** Fixed two-clock payload half-bits pass at 12.5 MHz.
  [Fractional replay](fractional.py) lengthens one of every twelve payload
  half-bits by one fabric edge. All twelve offsets fail on both original
  images and programmed images. All fail the 32-byte private read with SDA
  released at a sample. Some also fail T-bit checks. [PE tests](wire_cases.py)
  instead supply each byte and T-bit as one nine-bit word, launch and
  advance directly on falls and check active and serial every cycle for
  32 words × 12 offsets. All pass, including mapped cells. This bypasses
  synchronizer latency, actual OE, arbitration and the existing slot logic.
  Integrate and verify those paths before claiming 12 MHz support.
* [Memory model](islands.py) split 4 of 158 reservations across 84 fixtures.
  It checked both endpoint placements, bidirectional host visibility,
  bounded two-entry queues, ordering and stalls. It serializes segments
  and models one stream at a time. Concurrent arbitration, packet tags,
  prefetch deadlines and SRAM RTL remain open.

Keep four entries as the evaluation point. Require pin-level fractional
timing, complete serial and stream semantics and routed conflict checks
before selecting either array or beginning layout.

## Reproduction

Run from this directory with the repository virtual environment activated.
IMAGES points to the 1,354 legacy hex files. SOURCES is the compiler target
directory named target for the six source builds. Set TYP and SLOW to the
SG13 liberty files, CELLS to the matching Verilog directory and STA_SIF
to the LibreLane image. Use a fresh overlay directory.

```sh
root=$(realpath ../../..)
b=$root/build/temporal
grid=$root/experiments/grid_fabric/reorg/grid15
python pressure.py "$IMAGES"
python islands.py "$root/build/compress/final-chip"
python packed.py | diff - packed.vh
sby -f -d "$b/packed" packed.sby
python measure.py "$TYP"
bash timing.sh "$b/area" "$SLOW"
python verify.py --cells "$CELLS"
d=$b/replay
python overlay.py "$d" "$SOURCES" "$grid/compiled_sw" "$grid/compiled_nibble_sw"
for suite in target compiled_sw compiled_nibble_sw; do
  CHIP_COMPILED="$d/$suite" python "$d/tools/precommit_sim.py" --jobs 8
done
# Both negative controls currently exit nonzero. Run separately.
python fractional.py "$d" "$SOURCES"
python fractional.py "$d"
```
