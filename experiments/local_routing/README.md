# Local GRID12 interconnect

This is an opt-in full-chip build with a distinct routing image. The production
manifest, compiler and existing images remain on GRID12. **Do not load an old
image into the local build.** The loader checks length and order only. It
cannot distinguish these two formats.

Run from the repository root with the existing PEak environment.

```sh
make local-check
make local-matrix
make local-area LIBERTY="$LIBERTY"
make local-sweep LIBERTY="$LIBERTY" CASES="sparse paired column snake"
```

`make local-rtl` writes `build/local/fabric.v`. Use the Makefile's LOCAL_RTL
and LOCAL_FLAGS to elaborate the chip. The local file supplies the connection
block and the new array. The existing PE, logic tile, host and SRAM interfaces
are reused. The local targets select four tracks each way, sparse switches
and four three-hop column chains. Setting LOCAL_OPTIONS replaces that selection
with arguments to [build.py](build.py). For example, use
`LOCAL_OPTIONS="--h 3 --v 4 --sparse 1 --topology column"`. The unqualified
Python Layout is the dense switch, single-chain comparison case.

## Runtime wiring

The Tiny Tapeout protocol pins remain fixed at the upper left. All eight logical
pins use the existing four synchronized I/O units, including qualification,
edge detection, host events and open-drain control. Only site 0 sees the 16
registered I/O events. Its four local taps and arriving tracks feed pad data
and enable, filter and CRC selections. The packet monitor and host bit-bang
interfaces retain their direct pin access. No pad coordinates changed.

```text
fixed pins <-> edge I/O
                   |
               +-- 0 --- 1 --- 2 --- 3 --+
               |   |     |     |     |   |
SRAM W <-> DMA +-- 4 --- 5 --- 6 --- 7 --+ DMA <-> SRAM E
               |   |     |     |     |   |
               +-- 8 --- 9 ---10 ---11 --+
```

The default mesh has 136 directed one-bit tracks. Each PE exports four taps.
An ordinary switch has eight choices per outgoing lane. Code 0 disconnects,
1–4 select local taps, 5 continues the same track. On horizontal lanes 6–7
inject service signals. On vertical lanes they select one eastbound or
westbound arrival. There are no reversals or vertical-to-horizontal turns.
The longest path crosses five links with no added registers. Site 0 has
four-bit selectors for pad event injection. Eight tracks leave the corner
and eight return. This bounds distinct simultaneous off-corner I/O nets,
even though there are sixteen event detectors. Multicast can reuse a track.

Each ordinary 16-way PE input sees two constants, four feedback bits, two
tracks from each direction and two service signals. The track pair rotates
with the sink index. Site 0 substitutes I/O events for service signals.
[layout.py](layout.py) specifies each static connection, including the
optional 8/32-way, shared-selector, neighbor, bypass and paired variants.
In the paired variant the outer site owns the switch and the inner site
shares its arrivals. In the 6+6 case only ten of twelve corner arrivals fit
the pad bank. The two highest northbound lanes cannot drive a pad directly.

| Local service slot | West | East |
|---|---|---|
| 0–3 | Host pulses | Host pulses |
| 4–6 | Available, last, space | Same for east DMA |
| 7–10 | Read done, write done, read error, write error | Same for east DMA |
| 11–15 | Match, mismatch, primary match, secondary match, CRC serial | Zero |

Only edge sites see the local DMA status slots. Site 0 uses its service
slots for I/O, and the inner columns retain only the four shared host pulses.
All six edge sites also have the memory tracks described below.

## SRAM attaches to the two outside columns

[Bank and edge datapaths](../../architecture/memory/ports.py) are PEak family closures. The two
1 KiB SRAMs each have a local reader, writer, FIFO pair and host arbiter.
West DMA accepts only 0x000–0x3ff, east only 0x400–0x7ff. A wrong-bank,
zero-length or boundary-crossing request completes with the channel error
set and issues no SRAM access. The host can still address either bank.
The two DMA controllers share no byte crossbar or bank ownership arbiter.
Each side can independently select a read row and a write row.

Bytes stop at the bank. On the fabric side they use the existing one-bit
mesh. The reader holds the FIFO head and emits MSB first. It pops only on
the final accepted bit. The west CRC formatter can supply a partial terminal
word. The writer assembles eight bits MSB first, holds a completed byte
under backpressure and can accept the next bit on the drain cycle. The
sender must respect valid and room. A continuously enabled link carries
one byte per eight clocks. Changing the PE type does not change the port.

| Bank | Sites | Binding values | Inward tracks |
|---|---|---|---|
| West | 0, 4, 8 | 1, 5, 9 | Eastbound |
| East | 3, 7, 11 | 4, 8, 12 | Westbound |

Inward lanes 0–3 at the die edge carry data, valid, last-byte indication
and receive room. Narrow experiments expose only the available lanes.
At site 0, code 15 forwards the inward track east. Other edge switches use
ordinary straight code 5. Any transfer to an interior site consumes mesh
routing resources. The SRAM port never selects a PE role. The existing
host-operated serial mailboxes still belong to S and F and have no DMA input.

The primary checksum engine remains on the west stream. For a tagged frame
the west receive site's taps 0–1 supply the two trailer bits and tap 3 is
the active flag. The secondary page receiver uses two independent edge
assemblers. Raw DMA no longer invokes the serial PE framing logic. Programs
must route timing, data and any framing explicitly.

## Local image contract

Keep the 896-byte ordered stream, hold, clear, busy and release sequence in
[the loader contract](../../architecture/programming/README.md). Each 64-byte site page travels as
a valid token, address and data through registered hops. One clock after a
hop captures the packet it asserts the local write strobe if the page matches.
The existing host store spaces writes so data holds through strobe closure.
Reset and run suppress new writes. The 128-byte tail drains even the longest
twelve-hop path before release. The host still sends 896 writes. The pin
test uses eight clocks per command, or 7,168 clocks for the image body.

- Local selector fields start at page byte 24, least significant bits first.
  Use one four-bit selector per input for the selected build. Export taps,
  F mode bits, instructions, operands and framing keep their old positions.
- Pack switch lane codes by direction east, west, north, south, low nibble
  first. Missing lanes and bypasses have no storage. Sparse switches drop
  the high bit of each nibble except at the corner. For logic sites place
  bytes 0–5 of this vector at page offsets 0–5 and 6–11 at 30–35. For other
  sites use 10–21. Zero unused fields and the retired 768–851 switch region.
- For every edge site, page bytes 36 and 37 contain three four-bit selectors
  in order from the low nibble. They select TX advance, RX capture and RX
  data. Codes 0–1 are constants, 2–5 are the site's four taps, 6–13 are
  lanes 0 and 1 of each arriving direction in E/W/N/S order, 14 is last
  and 15 is room. Advance and capture are synchronous enables.
- Bytes 852–855 bind west TX, west RX, east TX and east RX respectively by
  the one-based site numbers above. Zero or an off-column ID connects no
  port. Only start descriptors for connected ports. The high nibble of
  byte 855 optionally binds a second east RX page to a distinct east row.
- I/O units at 856–895 retain their addresses.
  Each pad selector uses the low four bits of its old six-bit field. Values
  0–1 are constants, 2–5 local taps, then westbound and northbound arrivals.
  Filter, delimiter and CRC tap fields index the same pool without constants.
- Fixed SoC fields still use the staged bus. The chain distributes the tile,
  framing and route pages. These are pipelined byte chains, with local latch
  storage. The six edge ports each use 12 selector bits in previously unused bytes.

## Verification and limits

[kernels.py](kernels.py) defines the PEak behavior. [check.py](check.py)
checks the Python family and compares Magma RTL with SMT. Each switch lane
is proved for arbitrary inputs and route words. The independent checks
exercise every selector code and the configuration hop control states.
[pins_tb.sv](../../architecture/verification/rtl/pins_tb.sv) uses only the public pins. It programs a round trip
through site 10, exercises push-pull and open-drain drive, checks simultaneous
three-byte transfers in opposite directions across the middle row, tests
same-bank loopback at the top and bottom, exercises both east pages, rejects cross-bank descriptors
and rejects an incomplete reload. [sweep.py](sweep.py) lists the 20 configurations. The matrix runs
each pin replay and both switch proofs, sharing proofs of identical kernels.

A single image per configuration establishes hardware operation on those
paths. It does not establish workload routability, placement, physical timing,
or protocol coverage. Those require the new compiler mapping and physical
flow. Synthesis may merge identical pipeline registers across parallel chains.

## Edge-only SRAM area

The sparse four-lane column build maps to **375,605 µm²** with 3,544
configuration latches and 1,727 flip-flops. This saves 7,775 µm² (2.0%)
relative to the previous local build. Both used the SG13 synthesis flow
below. There is no physical wirelength or timing result for this revision.

## Area results before edge-only SRAM attachment

Flattened Yosys 0.67+111 and ABC using SG13 CMOS5L typical 1.20 V at
25 °C, excluding SRAM macros and physical routing. The selected build
keeps all twelve switch locations. The two measurements below used the
previous half-grid DMA design and the same library.

| Build | Standard cells (µm²) | Configuration latches | Flip-flops |
|---|---:|---:|---:|
| Existing GRID12 | 440,946 | 3,714 | 1,713 |
| Local 4H/4V, sparse, column | 383,381 | 3,472 | 1,785 |

The saving is 57,566 µm² (13.1%). The changes include I/O, switch and
connection muxes, payload formatting, control and configuration storage.

The initial screening runs below preceded the final packet metadata and
whole-switch lowering changes. Use them for comparing alternatives within
the screen. Rerun `make local-sweep` for current absolute numbers.

| Parameter varied | Cases in order | Mapped area (µm²) |
|---|---|---|
| Configuration | Snake / row / column | 412,257 / 400,383 / 399,115 |
| Symmetric width, snake | 2 / 3 / 4 / 5 / 6 | 390,280 / 401,197 / 412,257 / 422,820 / 433,344 |
| Asymmetric width, snake | 3H4V / 4H3V | 407,045 / 407,245 |
| Input fan-in, snake | 8 / 16 / 32 | 399,125 / 412,257 / 433,176 |
| Shared input selectors, snake | Four / six | 414,230 / 420,931 |
| Switch type, column | Dense / sparse / paired | 399,115 / 383,326 / 372,942 |
| Direct wiring, column | Straight bypass / neighbor taps | 392,015 / 399,503 |

The shared input variants added a second selection stage. They cost more
than independent 16-way inputs in this mapping. The six-switch experiment
saves area but reduces independently routable links from 136 to 56. The
chosen build preserves the larger mesh until workload mapping can quantify
the loss.

### Physical placement check

The submission in `info.yaml` builds GRID12. For the sparse column experiment,
generate `make local-rtl`, add `GRID12_LOCAL` to the LibreLane defines and
replace `sink_mux.v` and `temporal_grid.v` in the run's Verilog file list with
`build/local/fabric.v`. Keep the same 8×4 pin template and two SRAM locations.
The placement plugin groups `array.switch_P`, `array.route_cfg_P_*` and
`array.track_P_*` together for each site P. Its 12-switch check applies to the
one-switch-per-PE mesh. The paired experiment needs separate placement rules.

Run `python3 tools/mesh_placement.py path/to/*.def` on the DEF after
Project.RestoreObstructions or detailed placement. It reports the Manhattan
distance between the coordinate-wise medians of the PE configuration latches
and switch configuration latches for each site. This measures clustering.
It does not measure routed length or timing. The placer releases the temporary
anchors after global placement.

| Sparse column mesh, global placement | Median gap | Worst gap | Whole-chip HPWL | Weighted congestion |
|---|---:|---:|---:|---:|
| 9 PE anchors, switch in lower right of slot | 191.3 µm | 420.1 µm | 1.405 m | 1.1499 |
| 48 PE anchors, switch at 68% of slot width and mid-height | 77.7 µm | 315.7 µm | 1.563 m | 1.1587 |

The second trial brought the latch groups closer but increased estimated
whole-chip wirelength by 11.2%. Keep the first setting pending routed results.
