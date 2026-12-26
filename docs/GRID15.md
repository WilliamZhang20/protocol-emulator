# GRID15 interconnect

![GRID15 switch and PE connections](GRID15_LOGICAL.svg)

The default GDS and pin builds use `GRID15` and `LUT_CASCADE` together.
Use only `mesh_3x5_edgeio_d_grid15_dual` images. The earlier single-CRC
format is incompatible despite having the same 8,848-bit length.

## Physical positions

Logical cell IDs in switch order, starting at the top left.

```
 L0    L1    T5    T4    H10
 T8    L2    T3    H9    H13
 H6    H7    T12   T11   T14
```

L is logic, T is timer and H is shifter. H7 supports 16-bit words.
The other four shifters support up to eight bits. The default
[upper_deep placement](GRID15_CRC_ENGINES.md#moving-stream-control-above-the-fabric)
seeds memory and stream control above the fabric and guides CRC registers
above the two SRAMs. Guides are released after global placement.

[Protocol pads, host port and distributed configuration latches](GRID15_IO.svg)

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
536 stored selector bits. Byte 1105 controls the primary packet path.

All PE sinks use five bits. Codes 0 and 1 are constants, 2 through 5 are
self feedback, 6 through 19 read arrivals in E/W/N/S order, and 20 through
31 read the twelve row-buffered events. Each pad value or enable selects one
of eight banks of eight signals, then one bit. Codes 0 and 1 are constants,
2–61 select logical PE locals, and 62–63 are zero. See the
[area and routing comparison](../experiments/transactions/IO.md).

The two DMA ports independently decode RX and TX at each shifter. Primary
wins a duplicate assignment. The primary stream retains word operations
and tags. The second stream carries bytes. The image builder can move
one polled RX stream to a free second writer, provided the primary writer
is in use and dynamic compare is disabled. Hosts must honor the emitted
stream metadata and split RX memory between the writers.

## Stream control

The word port owns the receive gate and publishes reader availability,
compare match and compare mismatch. Each west boundary switch receives
these on its three eastbound inputs. Its own PE reads them directly with
sink codes 6, 7 and 8. Other PEs can read them through ordinary tracks.
CRC serial output can be used at the same time as reader availability.

Slot 6 publishes H6 locals. The independent word gate reads its source
list through byte 392 bits 0–4. The main CRC samples switch 7 and four
northbound tracks from switch 11. The auxiliary CRC samples switch 3.
Both inject onto programmable tracks, which can also carry shifter
events. A CRC route consumes track capacity. Each shifter independently
selects return signals from incoming tracks.

## Primary packet controls

The compiler recognizes three optional integer constants. Set
`GRID15_PAIR_FAULT` to 1–4 for logical pin pairs 0/1 through 6/7. Set
`GRID15_USB_GUARD = 1` to add low-speed framing and optionally
`GRID15_ACK_REPLAY = 1` for the IN endpoint. Old images have zero here.
These features require the corresponding RTL revision.

Byte 1105 defaults to zero. Bit 0 tags a packet if both pins of the
selected pair were high during receive. Bits 4:3 select physical pads
0/1, 2/3, 4/5 or 6/7. The compiler follows the selected logical pair
through split mode. These controls apply to the primary stream only.

Bit 1 selects the 50 MHz low-speed USB profile. It validates SYNC, PID
complement, packet lengths and framing before permitting the CRC match
outputs to trigger a reply. CRC tagging bypasses non-DATA packets.
The width check waits for 48 clocks of SE0 and treats 16 clocks of SE0
while RX is still assembling a byte as truncation. These are sampling
thresholds for the current program. Do not apply them to a different rate.

Bit 2 enables primary IN replay with local echo. Reader active includes
the reserved region, and done indicates ACK. The host cannot overwrite
the region or change reader parameters during that interval. Writer DMA
regions must remain disjoint. An unrelated or malformed packet after
echo restarts the reader. A new IN can therefore use the same data.
Silence keeps the reservation without a separate deadline. Use reset
and reload for cancellation. Firmware owns the endpoint and toggle.

## Local checks

Run from the RTL root with the sibling compiler checkout available.

```sh
export PATH="$PWD/.venv/bin:$PWD/.tools/oss-cad-suite/bin:$PATH"
python3 tools/grid15_images.py --output build/grid15/current
# Compare regenerated cascade images with the checked-in default programs.
diff -r build/grid15/current experiments/grid_fabric/reorg/grid15
python3 test/check_grid15.py
make -C test SIM=verilator GRID15=1 LUT_CASCADE=1
make -C test SIM=verilator GRID15=1 LUT_CASCADE=1 \
  CHIP_COMPILED="$PWD/build/grid15/current/compiled_nibble_sw" \
  COCOTB_TEST_FILTER=chip_compiled_programs
```

The builder compiles the source examples, study workloads and frozen
combination seeds with the native CLI. Set `SPATIAL_FRONTEND` to override
the executable. Regenerate the base routing and CRC input timing rounds
with `python3 tools/sta/grid15_cases.py`.

## Protocol coverage and caveats

The 80 passing Verilator regression cases cover the shipped examples in
both image formats. Each example exercises a particular role and workload.
The optional margin tests below probe conditions outside that regression.

### Ethernet RX at 10 Mb/s

The dual-CRC receiver runs at 50 MHz. It tracks the mandatory transition
in the middle of each Manchester bit. If neither of the two expected
samples has an edge, the previous transition selects a four- or six-clock
interval to correct phase. Three timers and three logic tiles implement
recovery and delimiter detection. Both inputs must go low after TP_IDL.
The RX-only DMA window spans both banks (2,047 bytes), enough
for a 1,514-byte body plus its four-byte FCS. Firmware must drain the
buffer before a second full frame overruns it.

| Test | Result |
| --- | ---: |
| Nominal rate, ±5 ns jitter, seeds 441, 1234 and 9201 | 72/72 |
| Nominal rate, ±10 ns jitter, seeds 441, 1234 and 9201 | 72/72 |
| 1,514 bytes, ±100 ppm, clean edges | 6/6 |
| 1,514 bytes, ±100 ppm, ±5 ns jitter | 6/6 |
| 1,514 bytes, ±100 ppm, ±10 ns jitter | 6/6 |

Short tests check a good frame, consecutive frames and bad FCS at eight
phases. Long tests use phases 0 and ±8 ns at each rate. The peer adds
independent uniform offsets to absolute half-bit boundaries and rounds
to 20 ns clocks. These deterministic digital tests exclude analog noise
and metastability. They establish no guaranteed jitter tolerance.

The compiler retains the previous receiver in
`experiments/timing/ethernet_rx_40mhz.spt`. It passed 23/24 at ±10 ns
with seed 441, but failed all three clean 512-byte trials at −100 ppm.
The 50 MHz receiver holds one decoded bit so the external squelch
can distinguish the end of a packet from another data transition.
RX and TX remain separate and require external line conditioning.

With the simulation environment active and both compiler binaries built,
run from the ASIC checkout.

```sh
ETH_PERIOD_PPM=-100 ETH_JITTER_NS=5 ETH_FRAME_BYTES=1514 \
  experiments/switch_grid/pe_area/ethernet_margin.sh ../protocol-emulator-compiler
```

Omit ETH_FRAME_BYTES for short checks. ETH_SEED defaults to 441.

### Other protocol examples

* **UART** — The 64-clock 8N1 receiver tolerates one inverted sample at
  each bit center. Separate flow-control firmware exercises CTS withdrawal,
  manual and automatic RTS, break and receive periods of 62 and 66 clocks.
  These are individual tests, not a guaranteed baud or noise envelope.
* **I²C** — One target image supports delayed address ACK, early read NACK
  with queued bytes preserved, and per-byte write grants. It derives
  edges locally from SCL and SDA and fits the three logic tiles.
  Host-driven register reads support repeated START and
  bounded stretching. Multi-controller arbitration remains unverified.
* **Low-speed USB** — The archived single-CRC images use CRC16 alone.
  The [dual-CRC target](GRID15_CRC_ENGINES.md#usb-at-the-chip-pins)
  matches the PID and encoded token for address 5, endpoint 1, checks
  data CRC16 and sends NAK on an unarmed IN. The IN sample replays from SRAM. Firmware owns
  endpoint configuration and DATA0/DATA1 sequencing.
* **SPI target** — The protocol experiment handles a mode-zero command and
  an immediate queued response, including recovery after a partial command.
  Maximum asynchronous clock rate and skew tolerance remain uncharacterized.
* **SWD** — The raw primitives are unchanged. An optional host driver handles
  bounded WAIT, sticky error clearing and parity. A scripted posted AP read
  passes. Physical interoperability remains unverified.
* **PS/2** — The flow-control image inhibits between frames. Host policy tests
  cover RESEND, timeout cancellation and reconnection. Mid-frame inhibition remains open.
* **CAN** — The TX probe checks DLC 0 through 8, stuffing and CRC15. A separate
  fixed-rate monitor checks isolated feedback, one missing-ACK retry and
  TX release on an injected dominant ID bit. No continuous bus tracking,
  error confinement or active receiver ACK generation is claimed.

* **I3C** — The single-target SDR example exercises ENTDAA. Separate
  firmware tests cover IBI and Hot-Join. HDR remains unverified.
