# GRID12 architecture

Start with [the 3 × 4 grid](mesh/fabric.py). Each of its four logic,
four timer and four serial sites has a local switch. Protocol pins stay in
the upper-left corner. SRAM and integrity units sit on the two sides.

| Directory | What it owns |
|---|---|
| [mesh](mesh/) | Array wiring, switch tracks, PE connection blocks and service taps |
| [io](io/) | External pads, GPIO events, host commands, packet checks and link state |
| [config](config/) | Boot image, instruction refill and island links |
| [pe](pe/) | Timer and serial execution, byte framing and local instruction pages |
| [logic](logic/) | LUTs and registered feedback |
| [crc](crc/) | Island integrity units and stream checksum |
| [memory](memory/) | SRAM arbitration, bank ports, DMA channels and packet descriptors |

## Follow one clock edge

- [Logic](logic/tile.py) owns eight LUT registers and four host flags.
- [Timer and serial](pe/execute.py) share one instruction format and a
  [register layout](pe/registers.py). Read [the cycle guide](pe/README.md)
  for the order of fetch, execution and writeback.
- [Host link](io/link.py) samples the pins, retains stalled commands and
  updates the address and memory transaction registers.
- [Refill](config/refill.py) tracks each island's cursor, outstanding read and
  five-byte write. The [PE fence](pe/paging.py) stalls a branch into an
  incomplete half.
- [DMA channels](memory/channel.py) track FIFO occupancy and outstanding reads.
  [Segment cursors](memory/segments.py) split transfers at bank boundaries.
- [Integrity units](crc/temporal.py) retain the accumulator, PC and pending
  result. The [stream engine](crc/stream.py) handles byte framing and trailers.

For each clocked model, one call returns the outputs visible before the edge
and commits the next state. See the [PE](verification/check_cycles.py) and
[controller](verification/check_controllers.py) tests for multi-cycle examples.
The [register helper](state.py) allocates storage in the model's constructor.
Only the synthesis and proof adapters inject an arbitrary current value.
The wrappers connect the physical clock, storage arrays and configuration
latches. A combinational kernel has no clock of its own.

[Programming](#revision-7-programming-rules) · [Verification](#verification) ·
[Placement](#receive-path-and-placement) · [Earlier revisions](HISTORY.md) ·
[Experimental interconnect](../experiments/local_routing/README.md)

## GRID12 hardware blocks

| Hardware | Design source | RTL integration |
|---|---|---|
| Top-level wiring | [Tiny Tapeout wrapper](project.v.in), [fabric and peripherals](temporal_soc.v.in) | [Project](../src/project.v), [GRID12 SoC](../src/temporal_soc.v) |
| Packet path | [Serial framing](pe/framing.py), [receive checks](io/packet_policy.py), [DMA descriptors](memory/descriptors.py) | [Packet policy](../src/packet_policy.v), [GRID12 SoC](../src/temporal_soc.v) |
| Host interface | [Link](io/link.py), [commands](io/command.py), [capture](io/capture.py) | [Host](../src/host_interface.v) |
| External I/O | [Pad multiplexing](io/pads.py), [GPIO drivers](io/gpio.py), [event inputs](io/datapath.py) | [Edge I/O](../src/edge_io.v) |
| Configuration | [Stream loader](config/README.md), [write staging](config/stage.py) | [Generated loader](../src/grid12_loader.v) |
| Array and site roles | [Fabric layout](mesh/fabric.py), [feedback](pe/feedback.py), [ports](mesh/ports.py) | [Array](../src/temporal_array.v) |
| Logic PE | [Paired LUTs](logic/) | [Logic tile](../src/tile_logic.v) |
| Timer and serial PEs | [Local control](pe/decode.py), [execution](pe/execute.py), [datapaths](pe/datapath.py), [registers](pe/registers.py) | [Shared core specialized by ROLE](../src/temporal_pe.v) |
| Event switch | [Switch kernel](mesh/switch.py), [wiring](mesh/grid.v.in) | [Event mesh](../src/temporal_grid.v) |
| SRAM islands and DMA | [Stream arbiter](memory/arbiter.py), [FIFO control](memory/channel.py), [ports](memory/ports.py), [segments](memory/segments.py) | [Production memory](../src/temporal_memory.v) |
| Two island integrity units | [PEak controllers](crc/temporal.py), [DMA and switch ports](crc/island.py) | [Production image and routing](crc/temporal.md) |
| Stream checksum | [Shared CRC and framing](crc/stream.py) | [SoC connections](../src/temporal_soc.v) |
| Experimental row network and edge CRCs | [Controllers and lanes](memory/model.py), [edge CRC](crc/edge.py) | [Prototype](memory/rows.sv) · [diagram](memory/sram.svg) |

See the [temporal PE guide](pe/README.md), [safety checks](SAFETY.md)
and [placement profile](placement/profile.py).
See the [measured register and switch locations](placement/grid12.svg).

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
from architecture.verification.lut_vectors import assemble, encode, truth_table
from peak import family
from architecture.logic.tile import paired_tile

# LUT0 samples input 1 XOR input 2 when input 0 is high.
xor = truth_table(lambda a, b, c, d: a ^ b)
lut = encode(xor, pins=('in1', 'in2', 'in3', 'in0'), enable='in0')
cfg = assemble([lut])
f = family.PyFamily()
tile = paired_tile(f)()
nibble = f.BitVector[4]
def edge(pins):
    return tile(f.BitVector[344](cfg), f.BitVector[8](pins), nibble(0), nibble(0),
                f.Bit(1), f.Bit(1), f.Bit(0))

assert int(edge(0b011)) == 0 and int(tile.q) == 1
assert int(edge(0)) == 1 and int(tile.q) == 1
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
| Python | [paired_tile](logic/tile.py) | Execute concrete instructions and inspect state |
| Symbolic | [tile and rtl](verification/prove_logic.py) | Prove every binary configuration, input and state against the production tile |
| Hardware | [paired_step](logic/tile.py) | Expose current and next register values for [Magma](peak_lower.py) |

## Editing the chip

Change the PEak models listed in the [block index](#grid12-hardware-blocks), then run
`make temporal-rtl` to regenerate the chip. [The generator](generate.py) and [block registry](blocks.py)
pair the kernels with their wrappers. Never edit generated files under `src/`.

A protocol change normally needs only a new compiler image. A new hardware
operation can also require changes to the register or interface templates.
These still describe wiring, storage, FIFO pointers and handshake logic.
The chip shell and [physical bindings](physical/cells.py) are also generated.
`make temporal-generated-check` rejects changed or extra RTL in `src/` and
checks the submission manifest. The SRAM black box is simulation and
synthesis support and is excluded from the submission list.

Run `make temporal-prove` for the symbolic checks.
Run `make temporal-check` for regeneration, prototype comparisons, routing
and a configuration-bus traversal of the 12-site array.

See the [PEak row-memory investigation](memory/README.md) for the isolated
controller comparisons, workload traces and service guarantees.

## Verification inputs

The [fixtures](fixtures/) contain frozen 896-byte images, host interfaces
and test plans. [The image reader](verification/images.py) verifies and
unpacks them for simulation. It performs no placement or routing.
The native MLIR backend lives in `../protocol-emulator-compiler/backend/grid12`.
See [instruction refill](config/pages.md) for the streaming ABI.

### Programmable packet checks

[Packet policy](io/packet_policy.py) takes an eight-byte rule from the boot image.
Regenerate older packet profiles before using this layout.

| Byte | Meaning |
|---|---|
| 102–103 | Prefix value and reply byte |
| 104 | Minimum duration in bits 5–0, idle line pair in bits 7–6 |
| 105 | Early limit in bits 5–0, forbidden pair in bits 7–6 |
| 106 | Four two-bit classes indexed by the second byte’s low two bits |
| 107 | Minimum and maximum indices in low and high nibbles |
| 108 | Fixed last index in bits 3–0. Bits 4–7 enable prefix, complement, duration and forbidden-pair checks |
| 109 | Prefix comparison mask |

Serial site byte 17 selects the two-bit prefix and inverted fill (bit 2).
Byte 18 holds alignment parity choices. Byte 299 of the image selects the
equal-run threshold in bits 2–0 and tail width in bits 7–3.

## Revision 7 programming rules

Recompile images for revision 7. [Load all 896 bytes](config/README.md)
in order, including zeros. Clear invalidates the previous image and arms
the loader. A partial image cannot release the array.
The host replay checks the revision in
both the mesh and load files. A T tile supports external phase correction.
An S tile supports all eight opcodes. Its timer and serializer share one
16-bit work register. Use separate sites for concurrent operations. Only
T supports sample-corrected CLOCK. The compiler reserves T when a clock
uses the sample input. S supports Manchester and NRZI with one line code
per configuration.

All eight temporal stores now hold 80 bits. The default mode has four
resident words. [Instruction refill](config/pages.md) uses two alternating
pairs with host or SRAM delivery. The flattened SG13 typical area measured
474,416 µm² with the stateful PEak cores, registered row links and island parameter registers, up
4.1% from 455,573 µm² with shared refill data. These estimates exclude SRAM macros and routing.

The standalone area probe and the LibreLane synthesis step use different
mapping flows. Compare the same stage across branches. With the stateful PEak cores,
the final LibreLane Yosys report gives **522,050 µm²**, excluding both
SRAM macros. The GDS job for the preceding pushed revision
[`d5c3a04`](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/52420885168/job/162156368355)
reported 483,660 µm². Global overflow was zero there, yet the detailed
router still reported 8,147 violations after its eighth optimization
iteration and the job reached six hours. In comparison,
[`exp/switch-grid`](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/48338497563/job/148426073408)
finished with 511,105 µm². Track detailed routing violations and elapsed
time alongside mapped area.

## Verification

See [event delivery and progress](SAFETY.md) for proof boundaries, compiler
contracts and counterexamples. The entire 14-output switch function is one
PEak closure with twelve physical instances.

Run `python3 -m architecture.verification.prove_migration --controllers-from ed6d111`
with Yosys on PATH to compare the host link, stream CRC and both DMA directions
against the design before the controller refactor. The check compares outputs
and next state from arbitrary shared register values at FIFO depths 1, 2, 3,
4 and 8. It requires the reference commit in your Git history.

`make temporal-progress` specializes the production array for all 18 standard
phased SPI images and checks an inductive word boundary, including a symbolic
16-bit remaining count, TX stalls, RX sampling, CS release and the return to
idle. The proof starts at the edge I/O event outputs. It requires legal host
start and finish sequencing and room for a previous unread byte by the next
completion. The waiting state is stable indefinitely if finish never arrives.
These checks cover the routed SPI phases, excluding host and pad timing.

Following [Donovick et al., §§3.3–3.4](https://theory.stanford.edu/~barrett/pubs/DMD%2B26.pdf),
the same PEak family closures run as Python functions, produce SMT formulas
and lower through Magma/CIRCT. For the PEs, generated Verilog connects the state registers to the PEak transition.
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
             West island    East island
                L0 --- T1 ---- L2 --- T3
                 |      |       |      |
SRAM0 <-> DMA0--S4 --- L5 ---- T6 --- S7--DMA1 <-> SRAM1
           |     |      |       |      |    |
          CRC0--S8 --- T9 ---- L10 -- S11--CRC1
```

GPIOs enter at switches 0, 1 and 4. Horizontal links span both islands
on all three rows. Each label denotes a PE and its own switch.
DMA and CRC mesh ports attach to the switch. The CRC units can also
observe their own DMA byte streams.

Each site owns 64 bytes. L uses the existing paired LUT30 layout. T and S each have a local PC and four persistent words. Bytes 0–9 contain
a little-endian 80-bit integer, with PC 0 in its least significant 20 bits.
Bytes 24–30 hold nine six-bit fields with four-bit pin selectors in order (six local event
names, clear, data, sample). Bytes 31–32 contain four output indices
into the 16-entry result vector in [the tile wrapper](mesh/array.v.in). Bytes 48–53 contain P0 through P2. P3 initializes from P0 while held and accepts live parameter writes. Only the refill port can update instructions during RUN.

| Bits | Field |
|---|---|
| 19–17 | WAIT, DELAY, COUNT, STREAK, CLOCK, TIMEOUT, SHIFT or XFER |
| 16–14, 13–11, 10–8 | Launch, advance, predicate (0 never, 1 always, 2–7 local events) |
| 7–6, 5–4 | True and false target PC |
| 3–2, 1–0 | Operand index and pulse tag |

The 12 switch boxes drive 118 one-bit track muxes. Nine horizontal links
carry three lanes each way (54 muxes), and eight vertical links carry
four lanes each way (64 muxes). The switch at site p owns seven bytes at 768 + 7p. Each lane takes
one nibble in east, west, north, south order. Unused boundary lanes have no track buffers. Horizontal-first routing has no reverse turns or combinational
cycles. Switch source IDs 0 and 1 are constants, 2–5 local outputs, 6–19
arrivals, 20–58 external events. DMA and integrity return pools use
this convention. A route never adds a registered hop.

Only S0, S1 and S4 receive the 16 upper-left I/O events directly. Source
selectors 20–31 and 52–55 read zero at other sites. Recompile older images
that used these selectors remotely. The router reserves PE paths first,
then routes remote I/O over available tracks. Each injection site has three
4-bit event selectors in otherwise unused west fields 3–5 (S0 and S4) or
north fields 6–8 (S1). For channel i in 0–2, east lane i uses code 8 and
south lane i uses code 15 to inject the selected event. Both directions
can share a channel. S4 retains separate DMA arrivals. Forwarding DMA and
I/O on the same link consumes distinct lanes. The switch configuration
still occupies 84 bytes, with 463 stored bits. Pad drive selection is
unchanged.

## Chip integration

`GRID12=1` in test/Makefile selects the new fabric at elaboration. Its
`mesh_3x4_temporal` image is 896 bytes including switch and endpoint
configuration. The SRAM, host registers, nibble protocol and sticky flags
retain their register addresses. Bytes 852–855 select TX0, RX0, TX1 and RX1.
The four 80-bit edge I/O blocks start at byte 856. Columns 0–1 own port 0
and columns 2–3 own port 1. Physical SRAM address bit 10 selects the bank.

All four serial-capable PEs sit on the two outer columns. The west byte
port reaches sites 4 and 8. The east port reaches 7 and 11. Each port
uses local ready/valid bytes for codecs and multi-bit transfers. The
second east receive page has an independent two-way selection. West
trailer and active status use a two-site selector. Interior sites have
no DMA byte binding. Direct bit transfers continue through switches 4
and 7 without consuming a serial PE. The compiler checks site ownership
for both directions and both pages.

Each island contains a reader, writer and round-robin host port. A command
crossing row 1023 becomes two sequential segments. Each segment owns its
reader or writer until the local FIFO drains. A remote endpoint transfers
ready/valid bytes with the owning island. No SRAM address crosses per beat.
The allocator places concurrent readers in distinct banks and does the same
for writers. The runtime must honor the allocated ranges to guarantee
forward progress with indefinitely stalled streams.

From the repository root run the following with the virtual environment
active.

```sh
make temporal-check temporal-synth-check
python3 -m architecture.verification.images architecture/fixtures/compiled_sw build/grid12/compiled_sw
CHIP_PROGRAM=uart make -C test GRID12=1 SIM=verilator
```

Run `python -m architecture.fixtures` to verify all 98 compiled images and interfaces.
Run `make temporal-regression` to build and replay both host formats.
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

[Registered row links, detailed placement from run 3251394](placement/grid12.svg) ·
[Historical placement guides](placement/anchors.svg)

GRID12 uses 36 temporary configuration guides per site plus 75% of each
tile's working registers, rounded up. The placement script identifies the
registers by the Q nets that survive flattening. Shared configuration data,
host parameter inputs and corner I/O are excluded. Each temporal site
contributes nine latches from each instruction half. On L sites, select
one bit per distinct configuration byte before repeating any byte. The
previous random sample put the center of L2 configuration 202 µm from
its switch. Spreading the same 36 guides reduced that to 77 µm.
The switch guides
and upper-left I/O zone stay in place through global placement. All these
guides are released before legalization.

At 72% target density, all twelve PE state and configuration centers were
nearest their own switch. 599 of 664 named PE state registers were nearest
their own switch. State skew was 39.7 µm across rows and 30.2 µm down
columns. Switch skew was 3.8 and 4.8 µm respectively. The two CRC centers
were (200, 204) and (1524, 189) µm. The I/O center was (365, 650) µm.

The west and east playback cursors were at (558, 601) and (1189, 601) µm.
Their row stages descend through y = 423, 255 and 91 µm. The placement
script uses physical switch latch names, since two switches now share one
local configuration byte. It also resolves flattened row register aliases
and places each parameter register group in the middle of its island.

| Instruction data at detailed placement | Shared bus | Row links |
|---|---:|---:|
| Data trees | 8 | 64 |
| PEs per tree | 8 | 1 |
| Maximum leaf loads | 130 | 11 |
| Maximum half-perimeter span | 1,964 µm | 402 µm |

Run `python3 tools/refill_wires.py --check PLACED.def` to trace instruction
latch inputs through buffers and check cursor and row order. The spans above
use cell locations. Add `--lengths lengths.rpt` with OpenROAD output from
`report_wire_length -net * -global_route -file lengths.rpt` to measure the
global routing estimate for each group of trees.

Only the 304 pad latches and 36 edge registers receive upper-left I/O
guides. Following shared boot nets had pulled 317 unrelated registers
and latches into that corner. The post-CTS global routes with corrected
ownership gave the following results.

| Target density | Estimated wirelength (m) | Total overflow | Grid check |
|---|---:|---:|---|
| 66% | 4.310 | 18 | PE 2 configuration misplaced |
| 68% | 4.284 | 12 | PE 2 configuration misplaced |
| 70% | 4.248 | 27 | Pass |
| 72% | 4.174 | 0 | Pass |

At 72%, instruction data trees accounted for 41.0 mm of global routing
and the row registers drove another 45.6 mm, including boot and status.
The shared instruction data trees previously accounted for 96.0 mm.
These groups exclude logic before the first driver. The flow stopped
at global routing. Setup repair reported RSZ-0062 with a 1.5 ns target
margin. Detailed routing and extracted timing remain to be checked.

### Repair area at 72% placement density

These runs start from the same placement before design repair. Area excludes
both SRAM macros and includes clock and timing repair. Wirelength and
overflow are from the first global route, before antenna and post-route repair.

| Hold repair margin | Wire repair threshold | Repair buffers | Standard cells (µm²) | Wire (m) | Overflow |
|---|---:|---:|---:|---:|---:|
| 0.25 ns | 400 µm | 9,195 | 648,381 | 4.174 | 0 |
| 0.08 ns | 400 µm | 7,435 | 619,641 | 4.156 | 2 |
| 0.08 ns | 650 µm | 6,253 | 607,806 | 4.073 | 4 |

On the pre-refactor netlist, the first and third rows above produced
the following detailed-route markers after post-route timing repair.
Iteration 0 is the initial detailed route. These are intermediate counts.

| Hold margin / wire threshold | Initial | Iteration 3 | Iteration 5 | Metal2 at iteration 5 |
|---|---:|---:|---:|---:|
| 0.25 ns / 400 µm | 64,115 | 22,791 | 12,196 | 8,503 |
| 0.08 ns / 650 µm | 56,517 | 14,315 | 5,727 | 4,140 |

At 650 µm, extending the global router from 50 to 100 iterations reduced
overflow from four tracks to one near (601, 227) µm and increased estimated
wirelength to 4.105 m. The flow keeps 50 iterations because it repeats
global routing during repair.

The 650 µm threshold controls when OpenROAD inserts repeaters. The clock
period, uncertainty, fanout limit of eight and electrical checks stay fixed.
With signoff constraints and placement parasitics after CTS repair, the
650 µm run had +0.08 ns fast hold and −0.32 ns slow setup, compared with
+0.25 ns and −1.47 ns originally. Check routed timing before signoff.
Both PE and switch placement checks passed. Each instruction payload bit
still reaches one PE with at most eleven leaf loads.

**Historical density sweep with the shared bus**

| Target density | Global wirelength (m) | Total overflow | State nearest own switch |
|---|---:|---:|---:|
| 58% | 4.847 | 430 | 92.8% |
| 62% | 4.573 | 839 | 93.7% |
| 64% | 4.567 | 661 | 93.1% |
| 66% | 4.464 | 595 | 93.7% |
| 68% | 4.502 | 937 | 94.6% |
| 70% | 4.496 | 829 | 93.8% |
| 72% | 4.501 | 801 | 94.0% |

Every global route in that sweep had congestion. The 64% baseline also put the PE 1
configuration center closer to another switch. These results do not
establish detailed routability or timing closure.

Run `python3 -m architecture.placement.profile --run RUN /tmp/profile.json`
to audit guide counts, SRAM clearance and release. Run
`python3 tools/mesh_placement.py --check --svg grid.svg PLACED.def`
after detailed placement to check grid order, state drift, nearest switch,
I/O and integrity locations. The plot shows configuration latches and
named register outputs. It omits combinational gates and wiring.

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

Run `make temporal-i3c` to replay the checked-in GRID12 image. The peer sweeps all twelve starting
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

## Detailed routing

The global router reserves 44% of Metal2 and 5% of Metal3 capacity via
`GRT_LAYER_ADJUSTMENTS`. This steers vertical wires toward Metal4 and
leaves room for local pin access on Metal2. Keep the global overflow
report and detailed short and spacing counts separate. A zero-overflow
global route can still contain detailed violations.

The layer sweep used the same post-CTS database and the 650 µm repair
threshold on the pre-refactor netlist. Both runs entered detailed routing
with five tracks of global overflow. Reserving more Metal2 reduced shorts
and total vias. Typical post-global-route hold slack fell from 0.161 ns
to 0.131 ns. These are intermediate estimates before extraction.

| Metal2 reserve | Initial shorts on Metal2 | Initial vias | Initial markers | Iteration 1 | Iteration 5 |
|---|---:|---:|---:|---:|---:|
| 28% | 23,144 | 337,881 | 56,517 | 40,888 | 5,727 |
| 44% | 14,259 | 331,250 | 43,588 | 27,474 | 3,339 |

OpenROAD writes a DRC report every five iterations. Pass completed
raw reports from one `drt-run-*` directory in iteration order. For example,
run `python3 -m architecture.placement.pressure "$dir"/*.drc-5.rpt "$dir"/*.drc-10.rpt`. It groups marker centers into 50 µm squares and counts
markers with identical rules, layers, sources and centers across reports.
The exported marker count can differ from the optimizer’s internal count.
Use the final DRC, LVS and extracted timing checks for signoff.
