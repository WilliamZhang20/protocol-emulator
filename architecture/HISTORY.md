# Earlier GRID12 revisions and experiments

For the current implementation see the [architecture guide](README.md).

## Validation at a4214fb

The standard inventory contains 55 wide and 29 nibble images. All lower
successfully. The 80 reference replays and the two additional wide cases
(`i3c_sdr_target` and `streams_rx2_32_fast12`) passed at the RTL pins.
The fractional SDR example passed at all twelve offsets. Track the two
long Ethernet TX sessions separately with `make temporal-full`.

The separate bare-image inventory placed 1,340 of 1,354 inputs. Eleven
require extended frame options, two require other frame or sample controls
and one requires a timer gate. These vectors have no host schedule or
buffer reservations. They establish placement coverage only.

| Standard-cell area in µm², SRAM excluded | Original | Compact | GRID12 |
|---|---:|---:|---:|
| Flattened Yosys and ABC, SG13 typical 1.20 V at 25 °C | 465,772 | 450,141 | 455,847 |
| LibreLane synthesis | — | 470,171 | 467,062 |

The original and GRID12 direct mappings used the same script and liberty
file. The [compact measurements](https://github.com/WilliamZhang20/protocol-emulator/blob/ba81a1fd18260fc8956648f680bf895f2d98f3a5/experiments/transactions/sequencer/README.md)
come from the earlier sequencer run. Mapping choices change the ranking.

Placement-only Slurm run 3225544 stopped after Project.RestoreObstructions.
The DEF audit verified fixed anchors during global placement and release
at unchanged coordinates for all twelve PEs and twelve switch boxes.
The mapped-netlist audit also checked both island zones and 396 SRAM
pin cells. The placer flagged high fanout on cfg_rn. Detailed routing,
extracted timing and gate-level replay remain open.

## Revision 6 connection blocks and PE pins

Each site has two adjacent channel connections. Both blocks have two
independent 4:1 muxes. The horizontal block uses the fourth code of each
existing two-bit selector, so either tap can reach any of the four
non-fixed horizontal arrivals. Each sees both directions at the local switch.
Both byte and nibble versions of I²C target read/write and USB device
use the fourth code on H1. Restricting the revision 6 router to the old
3:1 choices left both I²C target read/write images unroutable across
the compiler's search. With 4:1 taps all 98 images compile.

Every PE also has four fixed wires from those channels. The switches retain
the same 118 outgoing lane muxes. DMA and CRC use their original switch
return pools upstream of the PE connection blocks.

```text
  horizontal channel                    vertical channel
    6 directed lanes                      8 directed lanes
     |           |                         |            |
  2 fixed    2 x 4:1                    2 fixed     2 x 4:1
     |           |                         |            |
     +-----------+-----------+-------------+------------+
                             |
                  8 physical mesh inputs
                             |
 local feedback ----> sparse pin muxes   <---- two service signals
                             ^                 plus I/O at S0/S1/S4
                             |
                    registered PE state
```

The fixed wires matter. A trial with four selectable wires alone failed
placement or routing on 15 of the 98 fixture programs. High fan-in LUTs
in USB and Ethernet need up to six mesh signals at once. Fixed wires let
these inputs arrive concurrently without adding CB muxes.

Lane numbers below follow the switch order E0–2, W0–2, N0–3, S0–3.
Use bytes 0–2 on L sites and bytes 10–12 on temporal sites. Each field
selects an entry in its row, starting at zero.

| Bits | Input | Arrival lanes in selector order |
|---|---|---|
| 1–0 | H0 | 1, 2, 4, 5 |
| 3–2 | H1 | 1, 4, 5, 2 |
| 5–4 | V0 | 7, 8, 9, 12 |
| 7–6 | V1 | 8, 11, 12, 13 |
| 10–8 | Service 0 | First site-specific row of eight sources |
| 15–13 | Service 1 | Second row of eight on L, four on T/S |

Write zero in bits 11–12, bits 16–23 and temporal bit 15. The
[service table](mesh/services.def) drives PEak wiring and both
compilers. Temporal PEs see four host pulses, seven local DMA status
signals and packet match. Logic sites see four host pulses, both banks'
completion pairs, their local available/last/space and five packet or
CRC signals. Only one signal from each row can be used at once. Two
requests in the same row require a different placement or another PE.

The mesh returns only 14 arrivals and four local taps per switch.
GPIO and service signals enter separately. The PE input fields have a six-bit
stride. Write zero in the two high bits of each field. Codes 0–11 index
the corresponding row of [pins.def](mesh/pins.def), starting at
zero. Unused entries read zero. Each row lists local source IDs.

| Source ID | Signal |
|---|---|
| 0–1 | Constants |
| 2–5 | Local feedback |
| 6–9 | H0, H1, V0, V1 |
| 10–11 | Fixed lanes 0 and 3 |
| 12–13 | Fixed lanes 6 and 7 on the top row, 6 and 10 in the middle, 10 and 11 on the bottom |
| 14–15 | Service 0 and 1 |

Codes 12–15 select four shared GPIO signals at S0, S1 and S4. Each site
selects its own four from the 16 I/O events with four packed nibbles,
least significant first, in bytes 3–4 on L or 14–15 on T/S. Other sites
read zero for codes 12–15. The pads remain in the upper left.

Revision 4 let every PE pin select any of 32 sources. Revision 6 gives
each temporal event pin four local choices, including zero. The compiler
assigns event names to reachable pins and rewrites launch, advance,
predicate and row DIN references. Constant predicates can use instruction
codes directly. Clear, default data and sample bypass the instruction
decoder, so they need their own static choices. LUT pins also have fixed
roles and can consume different signals simultaneously. Their rows have
7–9 local choices. A placement must satisfy every row at once.

The router reserves fixed wires first and matches remaining distinct
arrivals to muxes. Repeated consumers share a pin. For example, lane 1 can
move to H1 so lane 2 can use H0. A third distinct service signal on one
PE is a compile error. Recompile all older images before loading.

Temporal byte 13 holds four two-bit DIN overrides, PC0 first. Code zero
uses the dedicated data binding. Codes 1–3 reuse event inputs 0–2. The
current PC selects the input, so the final sample still belongs to the
outgoing row. No switch or configuration write is required at a branch.
The native two-channel capture (`backend/grid12/examples/alternating_adc.mlir` in the compiler checkout)
uses two SHIFT rows per bank, one per data pin.

### Area comparison

The same `make temporal-area` recipe with the typical SG13 liberty mapped
the complete top level with SRAM macros black-boxed. These are synthesis
estimates. The floorplan dimensions are unchanged.

| Design | Mapped cell area (µm²) |
|---|---:|
| Before revision 4 | 464,719 |
| Four configurable inputs with original wide selectors and row DIN | 467,920 |
| Revision 4, two CBs, fixed wires and row DIN | 454,732 |
| Revision 5, sparse PE input muxes and shared GPIO inputs | 438,501 |
| Revision 6, edge byte ports and restricted service and logic muxes | 430,797 |

Revision 5 global routing reported zero overflow on all layers, with
Metal2 at 65.90%, Metal3 at 61.76% and Metal4 at 19.20% utilization.
This was a global estimate. Detailed routing still had violations at
the time of the comparison. The revision 6 trial retains three physical
horizontal tracks per direction and changes only the tap choices.


## Earlier selector experiments

Revision 3 timer, serial and flexible tiles used the same banked input mux as
logic tiles. Each selector decodes the upper three bits once for eight
lanes, then uses the low three bits to choose a lane. The local PC and
operand selector each decode four rows once across a whole word. The
image format, instruction depth and number of available routes are unchanged.

| Direct SG13 mapping | Area (µm²) |
|---|---:|
| GRID12 before selector changes | 455,847 |
| Banked event inputs | 449,216 |
| Banked inputs and shared instruction and operand decode | 446,752 |

Before revision 2, the eight stores contained 640 resettable configuration latches.
At 27.216 µm² each they occupy 17,418 µm² before decode. The existing
single-port 1 KiB macro measures 146.88 × 336.46 µm, or about 49,420 µm².
A shared macro would also require local buffering or arbitration when
multiple PCs change together. The stores remain local so coincident
transitions have no port conflict.

LibreLane run 3225960 reduced synthesis area from 467,062 to 461,529 µm².
Typical pre-placement setup slack changed from −4.93 to −5.23 ns.
The latter path starts at rst_n and ends at uio_out[5] through high-fanout
control nets. The numbers precede buffering and routing. Timing remains open.

## Revision 2 area and storage experiment

| Standard-cell area in µm² | Prior GRID12 | Revision 2 | Compact reference |
|---|---:|---:|---:|
| Flattened SG13 typical | 446,617 | 440,079 | 450,141 |
| LibreLane synthesis | 461,529 | 452,701 | 470,171 |

The preceding LibreLane measurement predates the equivalent branch-selector
portability change. Run 3226142 used the shared line register. Typical
pre-placement worst setup slack was −2.09 ns on the reset-to-pad path.
Timing remains open. Full routing and extracted timing were outside this run.

A trial storing the two precomputed timer limits added 32 latch bits per
timer-capable site and mapped to 447,178 µm². Keeping the full correction
arithmetic on all F sites also cost more. A T-only correction circuit kept
all 1,340 accepted survey placements out of 1,354, with the same 14 rejections.

Run the instruction-storage comparison with the PDK SRAM LEF directory,
standard-cell Liberty file and mapped Verilog from the same area run.

```sh
.tools/peak39/bin/python -m experiments.instruction_store.storage \
    "$SRAM_LEFS" "$LIBERTY" build/grid12/mapped.v
```

A legal PEak event trace requests eight independent next words together.
The following estimates assume one separately addressed instruction per
site, with two reads per instruction for 16-bit SRAM. They exclude
arbitration, distribution, prefetch and data SRAM contention.

| Storage | Area in µm² | Read service for eight PCs |
|---|---:|---|
| 628 local instruction latches | 17,092 | Concurrent combinational selection |
| One 64×16 single-port macro | 15,240 | 16 read slots |
| One 64×22 dual-port macro | 39,384 | At least 4 cycles if both ports read |
| One 256×32 single-port macro | 49,488 | 8 read slots |

The smallest macro saves just 1,851 µm² before adding local storage or
wires. Even one 20-bit latch per bit of the eight current instructions
costs about 4,355 µm² using the same resettable cell. The comparison
uses latch area versus macro footprint and excludes the local word muxes.
It is an architectural estimate. No third SRAM was instantiated.

### Instruction capacity study

Run `make temporal-capacity LIBERTY="$LIBERTY"` with the typical SG13
library. The [PEak experiment](../experiments/instruction_store/capacity.py) checks concrete branch
targets and refill states, then compares the emitted Magma RTL to SMT.
This historical comparison predates revision 7. The estimates sum instruction latches, a common read/branch implementation
and, for the banked case, combinational refill control across eight PEs.

| Organization | Stored bits | Estimated area (µm²) | Increase (µm²) |
|---|---:|---:|---:|
| Four resident words | 628 | 23,478 | 0 |
| Eight resident words | 1,384 | 54,708 | 31,230 |
| Two banks of four | 1,256 | 52,197 | 28,718 |

Eight resident words need two extra target bits per instruction for
independent true and false branches. A banked store preserves the two-bit
targets within each bank. The trial controller accepts ten ordered bytes
into the inactive bank and swaps only at an explicit boundary after the
last write. An abort discards partial progress. A bank cannot be refilled
faster than ten accepted byte writes per tile. Host bandwidth and the
shortest interval between swaps determine whether execution must stall.

These estimates exclude host transport, write distribution, added state
registers, per-row DIN expansion and timing repair. Revision 7 keeps the four-row store. Its [two-row refill mode](programming/pages.md)
uses the existing latches and supports optional SRAM playback.

## Reference coverage recovery

The original survey used 1,354 already-mapped reference images. Revision 2
initially placed 1,340. All 1,289 combination images passed, leaving 14
rejections among 65 other images. All 14 were rejected during decoding
or lowering, before the placer could measure resource pressure.

The final survey placed 1,354/1,354. See the [recovered pin contracts](SAFETY.md#recovered-pin-contracts)
for current behavioral coverage and the [SRAM drawing](../experiments/row_memory/sram.svg) for the
separate row-network experiment. To check behavior, we rebuilt the 14 exceptions from
Spatial sources, compared their hex files byte for byte with the survey,
and replayed their host operations and pin assertions on both fabrics.
The [native fixtures](verification/vectors/regressions/) preserve the programs and pin plans.
The regression checks the compiled image and interface against saved digests. No protocol names select compiler
rules. The four digital probes in test/peers/digital.py come from the
companion compiler's experiments/heldout suite.

| Inputs | Rejection or semantic gap | Implementation and pin evidence |
|---|---|---|
| ble_advertising_sync, cec_header_tx, qi_biphase_tx, sd_cmd0_window | Plain burst TX rejected alongside extended codecs | Repeat the existing byte instruction in either bit order. Independent peers check the transmitted frames. |
| sd_4bit_interleaved, sd_parallel_receive | Continuous RX without a delimiter | Repeat SHIFT without cutting packets. Check all four reconstructed bytes for each test pattern. |
| i3c_daa | Final completion and word pulses must differ | Carry the DMA continuation bit through the shifter. Only the last byte signals assignment. Check good and bad address parity. |
| i2c_stretch_controller | Ordinary CLOCK rejected an auxiliary hold | Route hold to the data input, freezing the countdown. Check ACK and STOP with target holds up to 10,000 clocks. |
| packets | Automatic launch, distinct sample edge, packet end and abort | Stop repetition at the DMA marker. Check consecutive packets and cancellation mid-byte. |
| packet_errors, i3c_checked_write | One-word packet boundaries and parity | Check the captured trailer on acceptance. Queue the error with that byte. Test deliberately corrupted traffic. |
| spi_12mhz | Late sample was unsupported | Capture one clock after each shift, including the final bit. The SPI peer delays its replies by one clock. |
| can_window, can_monitor | Equal-run stuffing, CRC15 tail and counted RX | The primary stream engine shares its polynomial XOR and CRC register with other formats. It packs stuffed bits into words and passes the final width to the PE. The independent peer divides the destuffed frame by the generator for payload lengths 0–8. The monitor checks feedback ID capture. |

Run `make temporal-coverage` for all 14 GRID12 plans.

The 1,354-image census is historical. The GRID15 packet importer was retired.
The 1,340 other inputs are outside
the 14-plan replay. The CAN monitor plan checks the ID only. It leaves
arbitration loss, retry and full-frame capture unverified.

### Additional programming fields

CLOCK freezes on a high data input. Tie that input low for free-running
clocks. Serial P2 bit 10 selects delayed sampling, bit 9 enables terminal
word detection (XFER continuation flag or SHIFT sample input), and bit 8
loads the width from TX data bits 3–0 for packed streams. Byte 294 values
0x40, 0x41 and 0x42 select even parity with stop, odd parity, and duplex
packet completion respectively. The checksum mode byte 0x20 selects
MSB-first equal-run coding with a 15-bit tail. The engine starts at the
first zero, inserts a complement after five equal bits, and excludes
stuff bits from the CRC. No extra instruction rows or SRAM macros are used.

On the same flattened SG13 typical standard-cell flow, the recovered
design measures 445,786 µm² excluding SRAM. That adds 5,707 µm² over
440,079 and remains 4,355 µm² below compact reference and 19,986 µm² below
the original chip. This is a synthesis comparison. Physical timing and
post-route area have not been remeasured.

## Conditional transfer scheduling

The frozen suite includes serial sites shared across a transfer and two
delays. The following sequence describes the expected hardware behavior.

For a function-owned duplex transfer of *n* bytes, an existing counter
saturates after *n* − 1 word completions. Its level is already high at the
last word edge, including a one-byte transfer. The compiler checks the limit,
launch, receive length, finish event and both waits in every caller. It
requires exclusive primary endpoints, an unmodified serial descriptor, no
abort and an unobserved final delay output apart from the host. The second
delay must fit in eight bits since the high byte of P2 controls line coding.

| PC | Operation | Transition | Tag |
|---|---|---|---|
| 0 | XFER with P0 | Loop until the counter level is high, then go to 1 | 0 |
| 1 | Wait for finish, DELAY P1 | Go to 2 | 1 |
| 2 | DELAY P2 | Return to 0 | 2 |

The transfer and delays use the same S work register. S byte 30 bit 6 limits
the routed active signal to PC 0. Bit 7 selects completion tags for sticky
host flags independently of the four routed outputs. Both default to zero.
Reusing the duplicate word/done tap for hold completion leaves the serial
pin and clock consumers connected throughout. The final gap needs no route.

On the standard suite 17 ordinary and one split-pad image use this branch.
Together they use 272 programmable PE instances across 84 images, down from
290. The other 66 images are byte-identical. Bare vectors lack host effects
and retain the conservative placement. In the original experiment the two phase controls brought flattened
typical standard-cell area to 445,822 µm². Freeing a site in a mapped program
does not remove a site from the manufactured grid.

`make temporal-prove` checks S transitions against the compiled words.
The register proof assumes the supplied last-word event and codec exclusion.
`make temporal-regression` replays the host schedules at the pins.
