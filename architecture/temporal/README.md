# GRID12 local execution

Run `make temporal-rtl` to emit the PEak controller and register wrapper.
Run `make temporal-check` for regeneration, prototype comparisons, routing
and a configuration-bus traversal of the 12-site array. The 3×5 chip
remains the default compatibility reference. Select the 3×4 chip explicitly
with the temporal targets below.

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
python -m architecture.temporal.lower build/grid12/compiled_sw ../protocol-emulator-compiler/examples/{uart,spi}.spt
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

The primary receive stream can compare each accepted byte before a one-entry
gate. Bytes 290–293 hold the value, mask, gate tap and capture tap. The latter
two bytes use bit 6 to enable the function and bits 0–5 to select a PE output.
Selectors 50 and 51 carry registered match and mismatch events. An optional
second page endpoint occupies the upper nibble of byte 855. The two pages
reserve the last 512 bytes of bank 1.

`python -m architecture.temporal.physical --mapped build/grid12/mapped.v build/grid12/physical.json`
checks the region names, island zones and SRAM pin placements against a mapped
netlist from `make temporal-area LIBERTY=...`. This checks membership before
placement. Actual region occupancy and timing require the physical flow.

```sh
d=$PWD/build/grid12/run
python -m architecture.temporal.corpus experiments/grid_fabric/reorg/grid15/compiled_sw "$d"
GRID12=1 CHIP_COMPILED="$d" CHIP_CONTRACT=mesh_3x4_temporal python tools/precommit_sim.py --jobs 8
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
file. The [compact measurements](../../experiments/transactions/sequencer/README.md)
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

All eight stores together contain 640 resettable configuration latches.
At 27.216 µm² each they occupy 17,418 µm² before decode. The existing
single-port 1 KiB macro measures 146.88 × 336.46 µm, or about 49,420 µm².
A shared macro would also require local buffering or arbitration when
multiple PCs change together. The stores remain local so coincident
transitions have no port conflict.

LibreLane run 3225960 reduced synthesis area from 467,062 to 461,529 µm².
Typical pre-placement setup slack changed from −4.93 to −5.23 ns.
The latter path starts at rst_n and ends at uio_out[5] through high-fanout
control nets. The numbers precede buffering and routing. Timing remains open.
