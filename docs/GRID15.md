# GRID15 interconnect

Build with `GRID15` and `LUT_CASCADE` together for the cascade tiles.
The default GDS build uses GRID15 with two 1 KiB edge SRAMs. The
two formats share logical PE IDs, host addresses and the 8,848-bit vector
length. Their routing fields are incompatible. Select the image contract
`mesh_3x5_edgeio_d_grid15` for this build.

The compiler now produces `mesh_3x5_edgeio_d_grid15_dual` exclusively.
Use [the dual-CRC runner](GRID15_CRC_ENGINES.md#usb-at-the-chip-pins)
for new programs. The checked-in single-CRC images below belong to the
existing GDS build. Loading images across these contracts is unsafe.

## Physical positions

Each tile owns its southeast switch. Coordinates increase right and down.
Numbers below are host IDs. The CRC link still joins cells 6 and 7.

```
 L0    L1    T5    T4    H10
 T8    L2    T3    H9    H13
 C6    H7    T12   T11   T14
```

L is logic, T is timer, H is shifter and C is CRC. The placement script
derives switch anchors from tile bounds and ignores the old eight
junction coordinates. This is an initial placement, not a hard fence.

## Selectors

The three horizontal and four vertical lanes per direction use straight
paths and horizontal-to-vertical turns. Each source shares its multicast
prefix. The routing graph is acyclic even before programming.

Switches are row-major and occupy bytes 1026 through 1104 inclusive.
Each switch starts at a byte boundary. Pack E, W, N, S, omitting absent
outputs. Each lane occupies a nibble. Horizontal lanes store only its low
three bits. Code 0 disconnects, 1 through 4 select the owner's locals.
Horizontal codes 5 through 7 continue straight. Vertical codes 5 through
10 turn from E or W, and 11 through 14 continue straight. Missing inputs
read as zero. There are 72 horizontal and 80 vertical tracks, with
536 stored selector bits. Byte 1105 is spare.

All PE sinks use five bits. Codes 0 and 1 are constants, 2 through 5 are
self feedback, 6 through 19 read arrivals in E/W/N/S order, and 20 through
31 read the twelve row-buffered events. Each row contributes one bit per
pad value or enable. Pad field codes still use logical PE IDs.

The two DMA ports independently decode RX and TX at each shifter. Primary
wins a duplicate assignment. The primary stream retains word operations
and tags. The second stream carries bytes. The image builder can move
one polled RX stream to a free second writer, provided the primary writer
is in use and dynamic compare is disabled. Hosts must honor the emitted
stream metadata and split RX memory between the writers. Use
`python3 tools/grid15_images.py --host-rx` for the original polling policy.
Dedicated event, stream and CRC paths preserve cycle timing and do not
consume bit tracks.

## Stream control

The word port owns the receive gate and publishes reader availability,
compare match and compare mismatch. Each west boundary switch receives
these on its three eastbound inputs. Its own PE reads them directly with
sink codes 6, 7 and 8. Other PEs can read them through ordinary tracks.
CRC serial output can be used at the same time as reader availability.

Slot 6 keeps the original host-visible aliases for old images, pads,
capture and sticky flags. Local 0 is CRC OK, local 1 selects availability
or serial output (byte 443 bit 2), and locals 2 and 3 are match and
mismatch. The gate reads the slot's source list using byte 411 bits 1–5.
The older six-bit format uses byte 411 bits 6–7 and byte 412 bits 0–3.
Only the word port stores these fields. The CRC tile owns five inputs,
two results and the serial link to the adjacent shifter.

## Local checks

Run from the RTL root with the sibling compiler checkout available.

```sh
export PATH="$PWD/.venv/bin:$PWD/.tools/oss-cad-suite/bin:$PATH"
make -C test grid15-images
# Compare regenerated cascade images with the checked-in default programs.
diff -r build/grid15/current/cascade experiments/grid_fabric/reorg/grid15
python3 test/check_grid15.py
make -C test SIM=verilator GRID15=1 LUT_CASCADE=1
make -C test SIM=verilator GRID15=1 LUT_CASCADE=1 \
  CHIP_COMPILED="$PWD/build/grid15/current/cascade/compiled_nibble_sw" \
  COCOTB_TEST_FILTER=chip_compiled_programs
```

The builder regenerates cascade images from the current non-cascade
programs. Generate the timing cases with `python3 -m fabric_graph.exhaustive OUT.json --grid15` in the sibling compiler checkout. Use the result as `tools/sta/edges_grid15.json`.

## Protocol coverage and caveats

The 80 passing Verilator regression cases cover the shipped examples in
both image formats. Each example exercises a particular role and workload.
The optional margin tests below probe conditions outside that regression.

### Ethernet RX at 10 Mb/s

At 40 MHz the receiver gets four samples per bit. It now trains on the
preamble. If it observes a short edge interval, it holds the trained phase
through the frame. Otherwise it continues tracking rising edges. This
costs six timers and two logic tiles, up from two timers and one logic tile.

Each row counts three checks at eight starting phases on the regular image.
The checks cover a valid frame, consecutive frames and a bad FCS. Positive
period offset means a slower sender. The peer adds independent uniform
offsets to absolute half-bit boundaries before rounding to the 25 ns
receiver clock. Seed 441 increments once per phase.

| Sender period offset | Jitter bound | Previous | Updated |
| --- | --- | ---: | ---: |
| 0 | 0 | 24/24 | 24/24 |
| 0 | ±2 ns | 18/24 | 24/24 |
| 0 | ±5 ns | 12/24 | 24/24 |
| 0 | ±10 ns | 6/24 | 23/24 |
| +100 ppm | 0 | 24/24 | 24/24 |
| −100 ppm | 0 | 16/24 | 19/24 |
| +100 ppm | ±5 ns | 4/24 | 20/24 |
| −100 ppm | ±5 ns | 4/24 | 18/24 |

**There is no guaranteed ±5 ns tolerance.** At nominal rate, additional
seeds 1234 and 9201 passed 22/24 and 20/24 respectively. Some packets
were truncated. These counts describe deterministic digital tests, not
packet loss probabilities. They exclude analog noise and metastability.

With 512 bytes before FCS at phases 0 and ±10 ns, nominal-rate ±5 ns
improved from 1/3 to 3/3. Both versions passed 3/3 with clean timing at
nominal and +100 ppm, and failed 3/3 at −100 ppm. The default test writer
has a 1,024-byte receive window. A 1,514-byte body plus FCS exceeds it and timed out at zero
phase with no jitter or period offset.
Test a larger or continuously drained buffer before attributing large-frame
failures to clock recovery. RX and TX are separate examples. The receive
path assumes external line conditioning and does not establish negotiation
or collision handling.

Run from the repository root with the simulation environment activated.

```sh
make -C test SIM=verilator COCOTB_TEST_MODULES=cocotb_tests.protocol_margins
```

Defaults are ETH_PERIOD_PPM=0, ETH_JITTER_NS=5 and ETH_SEED=441.
Set ETH_FRAME_BYTES=512 for the separate three-phase test with fixed seeds.
Use COCOTB_TEST_FILTER=ethernet_margin to isolate Ethernet.

### Other protocol examples

* **UART** — The 64-clock 8N1 receiver now votes across three samples.
  It recovered both test bytes with one inverted clock at the center of
  every bit. Longer bursts and other UART configurations remain untested
  by this check.
* **I²C** — The read/write target and stretching firmware now stop
  dequeuing after a controller NACK. A repeated START reads the remaining
  bytes. The dynamic target still needs separate work. An attempted fix
  required four logic tiles with the current mapper and GRID15 has three.
  Controller clock stretching is covered. Multi-controller arbitration
  remains unverified.
* **Low-speed USB** — The archived single-CRC images use CRC16 alone.
  The [dual-CRC target](GRID15_CRC_ENGINES.md#usb-at-the-chip-pins)
  checks token CRC5 and data CRC16 in both directions. Neither version
  filters addresses or endpoints. The OUT example classifies data PIDs
  and cannot distinguish all token types. IN still needs a prearmed reply.
* **SPI target** — The example exercises mode 0, MSB first. Maximum
  asynchronous clock rate and skew tolerance remain uncharacterized.
* **SWD** — The host example transfers raw chunks. The caller handles
  WAIT retries, FAULT recovery and posted reads.
* **CAN** — The held-out Window transmitter exercises an 11-bit ID,
  zero payload, stuffing and CRC15. ACK handling, arbitration and error
  recovery are outside that test.
* **I3C** — The single-target SDR example exercises ENTDAA. Separate
  firmware tests cover IBI and Hot-Join. HDR remains unverified.
