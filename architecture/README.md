# GRID12 local execution

## GRID12 hardware blocks

| Hardware | Design source | RTL integration |
|---|---|---|
| Chip, host and pads | [Top level](../src/project.v), [host commands](host/command.py), [stream control](soc/streams.py), [packet policy](soc/policy.py) | [GRID12 SoC](../src/temporal_soc.v) |
| Configuration | [Stream loader](config/README.md), [write staging](config/stage.py) | [Generated loader](../src/grid12_loader.v) |
| Array and site roles | [Fabric layout](interconnect/fabric.py), [feedback](pe/feedback.py), [ports](interconnect/ports.py) | [Array](../src/temporal_array.v) |
| Logic PE | [Paired LUTs](logic/) | [Logic tile](../src/tile_logic.v) |
| Timer, serial and flexible PEs | [Local control](pe/control.py), [execution](pe/execute.py), [datapaths](pe/datapath.py), [registers](pe/control.v.in) | [Shared core specialized by ROLE](../src/temporal_pe.v) |
| Event switch | [Switch kernel](interconnect/switch.py), [wiring](interconnect/grid.v.in) | [Event mesh](../src/temporal_grid.v) |
| SRAM islands and DMA | [Stream arbiter](../src/stream_bank.v), [transfers](memory/dma.py), [segments](memory/segments.py) | [Production memory](../src/temporal_memory.v) |
| Stream checksum | [Shared CRC and framing](crc/stream.py) | [SoC connections](../src/temporal_soc.v) |
| Experimental row network and edge CRCs | [Controllers and lanes](memory/model.py), [edge CRC](crc/edge.py) | [Prototype](memory/rows.sv) · [diagram](memory/sram.svg) |

The [compiler](compiler/mapping.py), [safety checks](SAFETY.md)
and [placement profile](placement/profile.py) operate across blocks.
See the [measured anchor locations](placement/anchors.svg).

## Logic tile

Start with the [paired logic tile](logic/tile.py). Its `paired_tile` definition
implements one rising edge. It reads the current registers and inputs, selects
four visible outputs, and computes the next eight LUT registers and four host
flags. The [instruction layout](logic/isa.py) names the available sources for
each pin. The [LUT function](logic/datapath.py) is shared with the production
generator.

### Try a two-cycle program

Install the [pinned Python 3.9 environment](requirements.txt).
From the repository root run

```sh
.tools/peak39/bin/python - <<'PY'
from architecture.logic.isa import assemble, encode, truth_table
from architecture.logic.tile import cycle

# LUT0 samples input 1 XOR input 2 when input 0 is high.
xor = truth_table(lambda a, b, c, d: a ^ b)
lut = encode(xor, pins=('in1', 'in2', 'in3', 'in0'), enable='in0')
cfg = assemble([lut])
first = cycle(cfg, pins=0b011)
second = cycle(cfg, pins=0, q=first.next_q, h=first.next_h)
assert (first.outputs, first.next_q) == (0, 1)
assert (second.outputs, second.next_q) == (1, 1)
PY
```

The first edge stores a one. The second cycle exposes it and holds the
register because input 0 is low. The LUT address is A + 2B + 4C + 8D.
LUT k rotates the six data inputs and four host flags by k. Register feedback,
inputs 6 and 7, and enable selectors do not rotate. Tile bit 248 selects
inputs 6 and 7 in place of 4 and 5 for enable codes 5 and 6. Output j uses
Q[j+4] if bit 240+j is set, otherwise Q[(j+1) mod 4] if bit 244+j is set,
otherwise Q[j].

### How one definition is used

| Interpretation | Entry point | What it checks or produces |
|---|---|---|
| Python | [cycle](logic/tile.py) | Execute concrete instructions and inspect state |
| Symbolic | [tile and rtl](logic/prove.py) | Prove every binary configuration, input and state against the production tile |
## Editing the chip

Change the PEak models listed in the [block index](#grid12-hardware-blocks), then run
`make temporal-rtl` to regenerate the chip. [The generator](generate.py) and [block registry](blocks.py)
pair the kernels with their wrappers. Never edit generated files under `src/`.

A protocol change normally needs only a new compiler image. A new hardware
operation can also require changes to the register or interface templates.
These still describe wiring, storage, FIFO pointers and handshake logic.
The chip shell, configuration latches and masks, physical buffers and SRAM
wrappers are separate integration sources.

Run `make temporal-prove` for the symbolic checks.
Run `make temporal-check` for regeneration, prototype comparisons, routing
and a configuration-bus traversal of the 12-site array.

See the [PEak row-memory investigation](memory/README.md) for the isolated
controller comparisons, workload traces and service guarantees.

## Compiler inputs

The checked-in [GRID12 fixtures](fixtures/) contain logical programs, interfaces, expected digests
and test plans. The compiler builds 896-byte images on demand and encodes host loads with [image.py](compiler/image.py).
They run without the Spatial toolchain. [mapping.py](compiler/mapping.py)
places actors directly on all twelve sites, including all four logic PEs.

For fresh `.spt` source, the external Spatial frontend still exports a
three-logic-site packet format. The [input decoder](../tools/spatial/spatial_input.py)
is confined to importing that format. A frontend resource rejection is
inconclusive about GRID12 fit. Additional GRID12 actors can enter after import.
A sibling `.temporal.json` with `{"qualify_outputs":[1]}` requests a logic
site for pad 1. The [qualification pass](compiler/outputs.py) delays a change
until two consecutive samples agree. Use it only on always-enabled open-drain
outputs with sufficient setup margin. A single-clock pulse is suppressed.

## Revision 3 programming rules

Recompile images for revision 3. [Load all 896 bytes](config/README.md)
in order, including zeros. Clear invalidates the previous image and arms
the loader. A partial image cannot release the array.
The host replay checks the revision in
both the mesh and load files. A T tile supports external phase correction.
An F tile has a full-width counter, ordinary clock generation, delay,
timeout, counting and serial instructions. Its CLOCK instruction has no
phase correction circuit. The compiler reserves T when a clock uses the
sample input. A mixed F program cannot combine CLOCK and a nonzero sample
binding. Both S and F support Manchester and NRZI. Select one line code
per configuration. Manchester half-phase and NRZI polarity use one shared
register. TX and RX share the run-length update function within each PE.

The 20-bit instruction interface and depth of four are unchanged. The S
opcodes WAIT, SHIFT and XFER encode as 000, 110 and 111. Each S store
omits bit 18 and supplies bit 19 in both positions. This preserves all
legal S words and saves twelve physical latches across the array.

## Verification

See [event delivery and progress](SAFETY.md) for proof boundaries, compiler
contracts and counterexamples. The entire 14-output switch function is one
PEak closure with twelve physical instances.

`make temporal-progress` specializes the production array for all 18 standard
phased SPI images and checks an inductive word boundary, including a symbolic
16-bit remaining count, TX stalls, RX sampling, CS release and the return to
idle. The proof starts at the edge I/O event outputs. It requires legal host
start and finish sequencing and room for a previous unread byte by the next
completion. The waiting state is stable indefinitely if finish never arrives.
These checks cover the routed SPI phases, excluding host and pad timing.

Following [Donovick et al., §§3.3–3.4](https://theory.stanford.edu/~barrett/pubs/DMD%2B26.pdf),
the same PEak family closures run as Python functions, produce SMT formulas
and lower through Magma/CIRCT. The sequential wrapper is still Verilog.
The proofs cover the following boundaries.

- `make temporal-prove` compares the three PE execution kernels with independent
  Z3 equations and the actual emitted Verilog via Yosys SMT2. It also checks
  instruction selection at all PCs, clock updates outside ordinary expiry,
  sync priority on expiry, serial polarity, stuffing state, reset and
  coincident launch/completion at the register boundary. Configuration
  outputs are free inputs to these one-step proofs.
- `make temporal-rtl-proof` runs the independent SAT checks on the emitted
  kernels without the Python PEak environment.
- `make temporal-check` adds regeneration, concrete PEak tests, reference
  traces, placement rules, memory stalls and the array traversal.


The [loader proof](verification/prove_loader.py) covers contiguous writes and release.
These properties leave arbitrary sequences of host
transactions and whole-protocol timing to the chip tests. They do not
establish equivalence of the entire chip for arbitrary programs.

## Physical addresses

Rows read west to east. Physical site number is the configuration cell,
starting at zero in the northwest. Columns 0–1 and 2–3 are separate islands.

```
L T | S L
S L | F T
T F | L S
```

Each site owns 64 bytes. L uses the existing paired LUT30 layout. T, S
and F each have a local PC and four persistent words. Bytes 0–9 contain
a little-endian 80-bit integer, with PC 0 in its least significant 20 bits.
Bytes 24–30 hold nine six-bit source selectors in order (six local event
names, clear, data, sample). Bytes 31–32 contain four output indices
from compiler.OUTPUTS. Bytes 48–53 contain P0 through P2. P3 initializes from P0 while held and accepts live parameter writes. Configuration writes are gated off while running.

| Bits | Field |
|---|---|
| 19–17 | WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT or XFER |
| 16–14, 13–11, 10–8 | Launch, advance, predicate (0 never, 1 always, 2–7 local events) |
| 7–6, 5–4 | True and false target PC |
| 3–2, 1–0 | Operand index and pulse tag |

The 12 switch boxes drive 118 one-bit track muxes. Nine horizontal links
carry three lanes each way (54 muxes), and eight vertical links carry
four lanes each way (64 muxes). The switch at site p owns seven bytes at 768 + 7p. Each lane takes
one nibble in east, west, north, south order. Absent lanes have no
storage. Horizontal-first routing has no reverse turns or combinational
cycles. Global selectors 0 and 1 are constants, 2–5 local outputs, 6–19
arrivals, 20–61 external events. L and temporal sink numbers share
this convention. A route never adds a registered hop.

## Chip integration

`GRID12=1` in test/Makefile selects the new fabric at elaboration. Its
`mesh_3x4_temporal` image is 896 bytes including switch and endpoint
configuration. The SRAM, host registers, nibble protocol and sticky flags
retain their register addresses. Bytes 852–855 select TX0, RX0, TX1 and RX1.
The four 80-bit edge I/O blocks start at byte 856. Columns 0–1 own port 0
and columns 2–3 own port 1. Physical SRAM address bit 10 selects the bank.

Each island contains a reader, writer and round-robin host port. A command
crossing row 1023 becomes two sequential segments. Each segment owns its
reader or writer until the local FIFO drains. A remote endpoint transfers
ready/valid bytes with the owning island. No SRAM address crosses per beat.
The allocator places concurrent readers in distinct banks and does the same
for writers. The runtime must honor the allocated ranges to guarantee
forward progress with indefinitely stalled streams.

From the repository root run the following with the virtual environment
active. Supply the native Spatial tool with `--frontend` if it is off PATH.

```sh
make temporal-check temporal-synth-check
python -m tools.spatial.importer build/grid12/compiled_sw ../protocol-emulator-compiler/examples/{uart,spi}.spt
CHIP_PROGRAM=uart make -C test GRID12=1 SIM=verilator
```

For a coverage inventory, use a fresh output directory. The report includes
all input images, including explicit lowering failures. A successful mapping
still requires pin replay. Run `make temporal-regression` to build and replay both host formats.
The regression fails on any rejected input and runs the two experimental
programs alongside the ordinary tests. Use `make temporal-full` to include
the long real-time Ethernet TX sessions in both host formats. The loader
checks the layout string in both metadata files. Regenerate older images
when the site order changes.

Externally delimited bursts support four queued packet descriptors. Serial
PEs can Manchester encode, apply NRZI and insert or consume stuffed bits.
A shared checksum unit accepts bytes from one stream or follows routed
bit events. It handles 16- and 32-bit reflected checksums. The primary
reader can reserve its SRAM range through acknowledgement and replay it
on a retry. Bytes 295–303 configure the checksum, byte 310 selects packet
policy, bytes 311–313 hold the header match and bytes 314–316 select taps.

The compiler folds two fixed one-shots into one local program when every
host launch waits for both completion flags in order. SPI uses this to
hold for eight clocks and then enforce a four-clock gap. Remaining native
formats outside the fixture set can still be rejected. Use `--vectors` only for a
placement inventory of bare images with no host API or DMA reservations.

## Receive path and placement

[Placement drawing from run 3228405](placement/anchors.svg) ·
[Proposed SRAM connections](memory/sram.svg)

The debug placement run held 77 PE latches and 418 switch latches across
all twelve sites, then released them without moving their origins. The
previous guides placed 67 anchor footprints inside the SRAMs in run 3225960.
All rows now share four 349 µm columns spanning x = 164–1560 µm. The DEF
audit checks both macro footprints and every anchored latch before release.
These are temporary placement guides. The macro placements remain fixed.

Run 3228405 stopped after anchor release. OpenROAD reported VPWR and VGND
grid connectivity warnings, low target density and high configuration-reset
fanout. Routing and timing closure remain open. This run uses the production
memory strip. The two proposed edge controllers still need placement zones.


The primary receive stream can compare each accepted byte before a one-entry
gate. Bytes 290–293 hold the value, mask, gate tap and capture tap. The latter
two bytes use bit 6 to enable the function and bits 0–5 to select a PE output.
Selectors 50 and 51 carry registered match and mismatch events. An optional
second page endpoint occupies the upper nibble of byte 855. The two pages
reserve the last 512 bytes of bank 1.

`python -m architecture.placement.profile --mapped build/grid12/mapped.v build/grid12/physical.json`
checks the region names, island zones and SRAM pin placements against a mapped
netlist from `make temporal-area LIBERTY=...`. This checks membership before
placement. Actual region occupancy and timing require the physical flow.

```sh
make temporal-regression
```

## Offset bursts and fractional clocks

Run `make temporal-i3c SPATIAL=/path/to/spatial` to compile the checked-in
Spatial example and its companion profile. The peer sweeps all twelve starting
offsets of a 25-cycle, six-bit clock pattern at 50 MHz. The tests observe the
pins at the sampling edge and again during the high interval. Discovery uses
the slower clock in the source program.

An externally clocked serial descriptor with bit 5 set holds the first bit
through the launch edge, registers subsequent output transitions and repeats
on a ready word. With an internal pace, bit 5 selects the first interval in P2.
P2 bit 15 independently enables a continuous burst until clear. Byte 294
selects the external packet boundary in bits 0–3 and enables it in bit 4.

The example starts with ordinary eight-bit discovery frames. Its arm function
writes a nine-bit burst descriptor and enables the receiver guard on the
same LUT PE that samples direction. TX appends the stream's more-data bit
to each byte. The queued byte count determines when TX stops. The n argument
remains for source compatibility. This example models single-target discovery
and private SDR transfers. It does not check write parity or implement HDR.

Use `--run <LibreLane run directory>` with the physical profile generator to
check fixed PE and switch anchors in the global placement DEF and their
release in the following restore step.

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

## Local selector optimization

Timer, serial and flexible tiles now use the same banked input mux as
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
.tools/peak39/bin/python -m architecture.pe.storage \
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

## reference coverage recovery

The original survey used 1,354 already-mapped reference images. Revision 2
initially placed 1,340. All 1,289 combination images passed, leaving 14
rejections among 65 other images. All 14 were rejected during decoding
or lowering, before the placer could measure resource pressure.

The compiler places 1,354/1,354. See the [recovered pin contracts](SAFETY.md#recovered-pin-contracts)
for current behavioral coverage and the [SRAM drawing](memory/sram.svg) for the
separate row-network experiment. To check behavior, we rebuilt the 14 exceptions from
Spatial sources, compared their hex files byte for byte with the survey,
and replayed their host operations and pin assertions on both fabrics.
The [native fixtures](regressions/) include the original load sequence,
mesh metadata, hex image and test plan. No protocol names select compiler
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

For the full placement census, run
`python -m tools.spatial.corpus --vectors --require-all IMAGES NEW_OUTPUT`
with the original survey directory. The 1,340 other inputs are outside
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

[phases.py](compiler/phases.py) owns the one-shot lifetime checks and the optional
cross-role schedule. Native decoding supplies the actor graph, host effects,
DMA endpoints and output uses. Placement tries the fused graph first. Only
a physical placement or routing conflict selects the original graph again.
The program, tap aliases and host flag mapping are selected together.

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

The transfer and delays use the same F work register. F byte 30 bit 6 limits
the routed active signal to PC 0. Bit 7 selects completion tags for sticky
host flags independently of the four routed outputs. Both default to zero.
Reusing the duplicate word/done tap for hold completion leaves the serial
pin and clock consumers connected throughout. The final gap needs no route.

On the standard suite 17 ordinary and one split-pad image use this branch.
Together they use 272 programmable PE instances across 84 images, down from
290. The other 66 images are byte-identical. Bare vectors lack host effects
and retain the conservative placement. The two F controls bring flattened
typical standard-cell area to 445,822 µm². Freeing a site in a mapped program
does not remove a site from the manufactured grid.

Run `python -m architecture.verification.check_phases` for eligibility, encoding
and fallback checks. `make temporal-prove` checks the emitted F transitions
against the compiled words. The register proof assumes the supplied last-word
event and the codec exclusion above. The host schedule and wire behavior are
checked separately by the compiler tests and the two pin replays.
