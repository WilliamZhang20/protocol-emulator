# GRID12 horizontal SRAM endpoints

**Recommendation for the next integration trial** — give each bank one reader
and two identical writers. Start with separate 8-bit read and write paths per
row and a one-byte TX holding register at each PE. Keep the single 8-bit
time-shared lane as a routing alternative. Both variants have nearly identical
mapped cell area. Routing demand and timing still need an integrated comparison.

```text
                 west edge                       east edge
                ┌─────────┐                     ┌─────────┐
                │         ├── L ── T ── S ── L ─┤         │
1 KiB SRAM ──── │ 1R + 2W ├── S ── L ── F ── T ─┤ 1R + 2W │ ──── 1 KiB SRAM
                │         ├── T ── F ── L ── S ─┤         │
                └─────────┘                     └─────────┘
```

Each horizontal line represents a row mux with four taps and two edge ports.
A read can come from either edge and a write can go to either edge. The dual
variant separates reads and writes by function, independent of compass
direction. The RTL models the byte muxes, without imposing physical wire
tracks or modifying any event switch. Control fanout and placement of each
edge mux remain physical design questions.

## What the data supports

The 1,354 original bare images lower to 21 distinct binding patterns
([histogram](profiles.json)). They lack host plans and reservations.
The row survey counts configured directions after GRID12 placement.
An unused row costs no slots. A direction with two clients uses two slots.

| Maximum simultaneous route demand per row | Bare images | Standard fixtures | Additional regressions |
|---|---:|---:|---:|
| No DMA | 4 | 4 | 0 |
| One stream | 629 | 62 | 12 |
| Two streams of opposite directions | 683 | 11 | 2 |
| Two streams of one direction | 38 | 0 | 0 |
| Three streams | 0 | 7 | 0 |

The three populations overlap. The 38 same-direction conflicts include 28
read pairs and 10 write pairs. Splitting the directions alone cannot cover
these routes. The static slot period needed for the dual variant is at most
two across all three populations. The shared lane needs up to three.

The production RTL replay samples the DMA consumer and producer handshakes,
page grants, PE stalls, and both physical bank grants on each rising edge.
The following are measurements of successful transfers. The fixtures exercise
particular host and wire schedules, so these are lower bounds on possible demand.

| Replays | Read bytes | Write bytes | Cycles with DMA grants at both SRAMs | Same-row simultaneous R/W | Minimum read / write spacing at a port |
|---|---:|---:|---:|---:|---:|
| Standard, both pad configurations | 4473 | 1879 | 145 | 0 | 20 / 39 clocks |
| Additional 14 | 282 | 178 | 8 | 2 | 20 / 35 clocks |
| 12 fractional I³C offsets | 3096 | 4320 | 0 | 0 | 36 / 37 clocks |

The standard and additional groups each peak at two accepted bytes per row
in any 32 clocks and four in 64. The two same-cycle collisions occur on a
single full-duplex PE in `packets`. The standard fixtures had twelve single-cycle
DMA output stalls across two page cases. The SD cases held non-DMA outputs
for 1,764 PE-cycles. No group showed simultaneous successful host and DMA
grants at opposite banks. The testbench deliberately stresses that case.
The 12 MHz I³C target at 50 MHz showed zero DMA output stalls at all offsets.

## Placement, capacity and progress

The compiler searches buffer orders and optional bank breaks, assigns a local
engine and a row slot, and splits the old packed page into two ordinary
256-byte regions. A contiguous stream crossing 1024 uses two preloaded
descriptors. One completion pulse starts the second part. The old bank cannot
retire another byte of that stream. A split read suppresses its first last-byte
marker. There is no global cursor or runtime segment arbiter.

| Engines per bank | Unsplit standard plans | With continuation |
|---|---:|---:|
| One reader, one writer | 56/84 | 78/84 |
| One reader, two writers | 69/84 | 84/84 |

All 14 additional regressions fit unsplit. Six standard plans need three
concurrent writer reservations. Of 84 standard plans, 71 reserve a buffer
larger than 512 bytes. The existing allocation crosses the bank boundary
in 26 plans. Repacking leaves 11 split writers and four split readers.
Four plans have no DMA, 28 use one bank and 52 use both under this policy.
Two 512-byte readers still require two banks with one reader per controller.
Use host/array ping-pong when the plan fits, and shared or dual-array ownership
otherwise. The host must drain outstanding responses, writes and TX buffers
before changing ownership. Masks authorize host operations and descriptor
launches. They do not cancel a running operation or enforce disjoint addresses.

A local descriptor takes a 10-bit base, 11-bit length, 4-bit site and 2-bit
slot. Six descriptors use 162 input bits plus two period bits, two continuation
bits and four ownership bits. These are inputs to the area experiment. The
compiler must reject aliases and illegal ranges and hold the descriptor stable.
The reader has one outstanding credit. A writer captures a byte before
requesting the bank, so intermittent slots cannot lose arbitration forever.
The skid register decouples a one-cycle PE request from the lane slot.
With a permanently stalled sink, only its local buffers fill. A bank read
completion here means delivery into the TX buffer. The host must distinguish
that event from actual consumption and protocol completion.

`make rows-prove` runs PEak in Python, compares each of six generated kernels
to its symbolic interpretation, and checks descriptor retirement, slot
recurrence, routing, credit and buffer properties. The production round-robin
arbiter grants a continuously asserted request within four cycles for the
larger controller and returns a read exactly two cycles after grant. This gives
a conservative ten-clock refill budget from an empty active reader with free
downstream space at period three, excluding a continuation launch. These are
local guarantees. A consumer that never takes data or a missing external event
can wait forever. The separate [SPI induction](../README.md#verification)
checks the production routed array under explicit service assumptions.

## Matched block synthesis

Yosys 0.67+111 and ABC, SG13 typical 1.20 V at 25 °C, flattened with the same
black-box `sram_wrapper` boundary for both banks. Areas are standard-cell µm².

| Block | One shared lane | Separate read and write |
|---|---:|---:|
| Existing temporal_memory | 42,105 | 42,105 |
| 1R + 1W, direct | 15,819 | 15,813 |
| 1R + 2W, direct | 22,996 | 23,379 |
| 1R + 2W, buffered at all 12 taps | 31,033 | 31,027 |

Direct versions can miss a pulsed consumer between slots. Only buffered
versions were stress-tested. The roughly 11,078 µm² difference is a block
estimate. Existing endpoint steering and page logic outside temporal_memory
are excluded. New descriptor storage, host register compatibility, validation,
committed-count readback, packet/CRC gating, early stop, and safe ownership
switching still need integration. No full-chip savings, timing closure or
wire-level equivalence is implied. Keep the current production implementation
until pin replays, especially fractional I³C, pass on the integrated candidate.

## Reproduce

Run in the repository root with the PEak and simulation environments installed.

```sh
make rows-test
make rows-test ROW_IMAGES=/path/to/1354/native/hex
make rows-area LIBERTY=/path/to/sg13cmos5l_stdcell_typ_1p20V_25C.lib
make temporal-progress
```

The default uses one representative per binding pattern. With the original
images, each buffered variant ran 1,476 tests against the behavioral SRAMs.
These cover 1,354 placements with synthetic 17-byte streams, 98 complete
fixture reservations with synthetic data, and 24 extra port and ownership
tests. The tests check order, backpressure, last markers, completion and
host readback. They are separate from the production protocol replays.

For production traces, use distinct directory names for each set of compiled
GRID12 plans. The script instruments a copy of the RTL under build/rows.
The fractional plan is automatically replayed at all twelve offsets.

```sh
python -m architecture.temporal.rows.replay path/to/a path/to/b path/to/new14 path/to/private
python -m architecture.temporal.rows.traffic build/rows/replay/{a,b}
python -m architecture.temporal.rows.traffic build/rows/replay/new14
python -m architecture.temporal.rows.traffic build/rows/replay/private
```
