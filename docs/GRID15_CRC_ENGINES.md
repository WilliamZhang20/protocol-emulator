# GRID15 peripheral CRC experiments

This study keeps the [five-shifter cb-byte chip](GRID15_CHANNEL_CRC.md),
15 switches, both DMA channels, both SRAMs and the original configurable
CRC. All comparisons use [temporary register guides](GRID15_CRC_PLACEMENT.md).
The connection points stay fixed when the physical placement changes.

## One engine

| Main CRC guide | Inside | PE area inside (µm²) | PE order /22 | Wire (m) | Overflow | Setup (ns) | Hold (ns) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Center strip | 65.1% | 1,167 | 20 | 3.136 | 0 | +1.951 | −0.102 |
| Above left SRAM | 65.8% | 82 | 19 | 3.165 | 0 | +1.134 | −0.111 |
| Above right SRAM | 62.5% | 27 | 21 | 3.146 | 0 | +1.168 | −0.097 |
| Top band | 77.3% | 9,812 | 20 | 3.187 | 0 | +1.009 | −0.097 |

The right SRAM gives the clearest separation from PEs. The center strip
keeps 0.78 ns more setup margin. A 144 × 278 µm box above each SRAM has
about the same area as the original 500 × 80 µm strip. The larger top box
is 850 × 80 µm and avoids the existing edge I/O, host and store guides.
A register guide permits spill outside the box. The plots show actual
standard cell locations and omit unclassified cells and wires.

![Single CRC placements](GRID15_CRC_SITES.png)

## Two engines

A second programmable serial CRC taps switch 3, owned by timer T4.
The main engine still taps switches 7 and 11. The auxiliary engine can
absorb its own bit every cycle, including while the main CRC absorbs
another bit. It accepts a programmable polynomial, seed and residue.
Left alignment supports shorter widths, including CRC5. Its output
choices are registered match, raw MSB and inverted MSB. Both serial
outputs depend only on stored state. Driving an additional predicted
tail created a combinational feedback path through the main CRC in
an earlier prototype. The auxiliary engine therefore suits receive
checks. Keep predicted transmit tails and additive checksums on the
main engine.

| Auxiliary width | Whole-chip synthesis area (µm²) | Increment (µm²) | Increase |
|---|---:|---:|---:|
| None | 469,109 | — | — |
| 16 bits | 474,633 | 5,524 | 1.18% |
| 32 bits | 479,231 | 10,122 | 2.16% |

These are matched LibreLane Yosys synthesis reports, excluding SRAM macro
area. They use a different mapping flow from the standalone datapath study.
The 32-bit option costs another 4,598 µm² over the 16-bit option and can
hold two independent Ethernet-width CRCs.

| Aux | Layout | Main inside | Aux inside | PE area inside (µm²) | PE order /22 | Wire (m) | Overflow | Setup (ns) | Hold (ns) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | Center | 62.5% | 97.8% | 7,329 | 20 | 3.177 | 0 | +2.808 | −0.085 |
| 16 | Sides | 66.0% | 98.0% | 5,301 | 20 | 3.189 | 0 | +1.593 | −0.097 |
| 16 | Roof | 65.9% | 98.7% | 8,832 | 20 | 3.180 | 0 | +1.453 | −0.088 |
| 32 | Center | 61.7% | 96.6% | 5,034 | 18 | 3.199 | 0 | +1.845 | −0.121 |
| 32 | Sides | 66.6% | 96.0% | 4,556 | 20 | 3.242 | 0 | +1.404 | −0.117 |
| 32 | Roof | 68.8% | 97.0% | 5,974 | 18 | 3.211 | 0 | +1.555 | −0.067 |

[Annotated floorplan with PE labels](GRID15_DUAL32_SIDES.png)

For two independent 32-bit streams, take the sides layout to timing repair.
It keeps the most PE area out of the guides among dual designs, at the cost
of the most wire. For a narrower second stream, the 16-bit center layout
has the best setup margin. Setup and hold use the clock path group. The
auxiliary asynchronous reset also introduces recovery and removal checks.

The center layout keeps the main strip and places the auxiliary above the
right SRAM. The sides layout places the main above the left SRAM and the
auxiliary above the right SRAM. The roof layout divides the top band into
500 × 80 and 340 × 80 µm boxes with a 10 µm gap. The ordering score counts
intended horizontal and vertical PE neighbor relationships by area centroid.
It does not test pitch. Each percentage uses the tracked area of its own
engine, including attributed tap logic. PE area is summed over both boxes.

![16-bit auxiliary layouts](GRID15_CRC_DUAL16.png)

![32-bit auxiliary layouts](GRID15_CRC_DUAL32.png)

## Verification and limits

Each result uses one run with the same 20 ns target and typical 1.20 V,
25 °C libraries. Global routing follows CTS directly, skipping post-CTS
setup and hold repair. The stock PDN check warns before the project power
stripe extension. Power connectivity, detailed routing, timing closure and
signoff remain open. Zero global overflow alone does not establish die fit.

The RTL test programs the mesh through configuration writes and injects
events through the edge I/O unit. It compares both states for 1,536 clocks
per width, tests restart and emit priority, and checks the three auxiliary
signals at the neighboring switch. The final 512 clocks absorb on both
engines continuously. The auxiliary uses CRC5, CRC16 and a full-width
profile.

## USB at the chip pins

The compiler's default `grid15-dual` target uses the five-shifter cb-byte
mesh with two 32-bit engines. Its `mesh_3x5_edgeio_d_grid15_dual` images
are incompatible with ordinary GRID15 even though both have 8,848 bits.
The default ASIC and pin runner share the same dual-CRC RTL. Pin tests
do not establish physical timing closure.

The fixed endpoint is address 5, endpoint 1. Over exactly 24 destuffed
bits after SYNC, a width-24 CRC with polynomial 1 and all-ones seed
matches the entire PID and both token bytes, including the five CRC bits.
Changing the address requires recalculating the comparison word.
There is no separate guard for malformed token length.

* **IN** uses the auxiliary engine for the token and main engine for
  the data CRC16 tail. At turnaround the program checks TX availability.
  A spare 16-bit shifter holds SYNC and NAK in register zero and sends
  them when no data is armed.
* **OUT** uses a separate header shifter to keep PID in the token check
  while the data shifter skips it. The main engine matches the token.
  The auxiliary engine checks CRC16. A data reply requires both the
  preceding OUT match and a passing data check.

All six ordinary USB tests passed on wide and split I/O. Both formats
rejected valid tokens for other addresses and endpoints, a wrong PID,
each flipped CRC5 bit and a corrupted OUT data CRC16. The device remained
silent and answered the subsequent valid retry. These separate digital
programs still need endpoint management and duplicate handling in firmware.

With the compiler CLI and native backend rebuilt, activate the ASIC
simulation environment and run from the ASIC checkout. Set
`SPATIAL_FRONTEND` if the CLI is outside the compiler's target/debug.

```sh
experiments/switch_grid/pe_area/usb_crc_pins.sh ../protocol-emulator-compiler
SPATIAL_FORCE_SPLIT=1 experiments/switch_grid/pe_area/usb_crc_pins.sh ../protocol-emulator-compiler
```

The runner copies the production mesh, builds both USB examples and checks
the normal and damaged transactions in a temporary directory. It uses
the current compiler directly. The older channel compiler patch is
only for reproducing the original single-engine study.

## Historical placement experiments

The following recipes refer to the experimental source tree before promotion.
Use the checked-in production sources for the default build.

Starting from the cb-byte mixed directory, use a private copy of the chip
sources, with mesh.v, tile_shifter.v and shifter_pe.v from that directory.
The base JSON is the generated GRID15 configuration before CRC guides.

```sh
study=experiments/switch_grid/pe_area
mixed=build/edge_study/cb-byte/mixed
"$study/dual_crc_test.sh" "$mixed"
python3 "$study/dual_crc.py" "$mixed/mesh.v" 32 > "$PRIVATE/src/mesh.v"
cp "$study/crc_aux.v" "$PRIVATE/src/"
python3 "$study/crc_sites.py" "$BASE" sides > "$PRIVATE/src/sides.json"
```

Use 16 or 32 for the auxiliary width. Use center, sides or roof with a
dual mesh and seq, left, right or top with an unmodified cb-byte mesh.
Run synthesis separately per width. Resume each placement from its own
width's routing-obstruction checkpoint as in the strip study. For each
netlist reuse one audit membership file across all its placements.

```sh
python3 "$study/crc_site_report.py" "$LEF" \
  "CRC32 / sides=$MEMBERS=$DEF" --png sides.png
```

T4 configuration bytes 0–3 hold two insertion bits per outgoing slot
(0 preserves the normal route, 1 selects match, 2 raw, 3 inverted).
Bytes 4–6 pack four five-bit selectors for restart, absorb, emit and data.
Byte 8 starts consecutive little-endian polynomial, seed and residue fields
of W/8 bytes each. These fields end before the timer selectors at byte 24.

## Keeping support logic out of the fabric

The dual CRC32 sides layout keeps the main and auxiliary CRC guides above
the SRAMs. In the original configuration the service zone only seeds
initial positions. Its memory arbitration, stream control and word network
then drift into the middle. The bottom variant temporarily holds 408
service registers within x = 420–1320, y = 4–124 µm. It releases them
before detailed placement.

All other variants below use the same bottom guide and spread 278 edge
I/O registers within y = 620–707 µm. The original edge guide spans 390 µm.
The near, bands, mid and span guides extend it to 610, 770, 940 and
1,210 µm with the host and store immediately to the right. Flip uses
the same 1,210 µm width with the host and store on the left.

| Guides | Interior | Service | Edge I/O | Peak | PE order | Wire (m) | Overflow | Setup (ns) | Hold (ns) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| original | 52,698 | 33,483 | 14,857 | 14,204 | 20/22 | 3.242 | 0 | +1.404 | -0.117 |
| bottom | 27,992 | 9,160 | 14,541 | 9,814 | 19/22 | 3.629 | 0 | +0.996 | -0.084 |
| near | 22,197 | 8,834 | 9,129 | 6,158 | 19/22 | 3.612 | 0 | +1.227 | -0.087 |
| bands | 24,563 | 10,157 | 10,513 | 8,271 | 19/22 | 3.669 | 1 | +0.900 | -0.074 |
| mid | 24,311 | 9,973 | 10,321 | 7,154 | 19/22 | 3.717 | 27 | +1.368 | -0.091 |
| span | 21,106 | 10,082 | 7,849 | 6,126 | 19/22 | 3.834 | 41 | +0.813 | -0.095 |
| flip | 16,910 | 8,904 | 4,881 | 4,945 | 19/22 | 4.063 | 592 | +0.677 | -0.149 |

Interior, service, edge I/O and peak are tracked areas in µm². The interior
runs from (152, 124) to (1572, 620) µm, between the SRAMs and outside the
upper and lower strips. Service and edge I/O are subsets of total interior
support. Peak is the most support area in a 200 × 200 µm window sampled
every 10 µm within the interior. All variants share the same instance
labels and post-obstruction checkpoint. The other setup and hold
limitations above apply. Each configuration was run once.

The near layout cuts interior support by 58%
and peak concentration by 57% relative to the original layout, with zero
global overflow. Wire length grows 11.4% and one fewer PE neighbor pair
is ordered correctly. Compared with bottom alone, near uses 17 mm less
wire and gains 0.23 ns of setup margin. The flip guide gives the smallest
cluster but leaves 592 units of overflow. These results precede hold repair.

![Support placement comparison](GRID15_SUPPORT.png)

Use the same dual CRC32 sources and base config as above. To reproduce
the comparison, generate one configuration per row and run from the
common checkpoint. Omit the support flag to reproduce the original layout.

```sh
python3 "$study/crc_sites.py" "$BASE" sides --support near > "$PRIVATE/src/near.json"
python3 "$study/support_report.py" "$MEMBERS" "$LEF" \
  "Original=$ORIGINAL_DEF" "Bottom=$BOTTOM_DEF" "Near=$NEAR_DEF" \
  --png support.png
```

## Moving stream control above the fabric

The default is `upper_deep` with side CRC guides. Both SRAMs use MX (FS in DEF). Their signal pins at local y = 0 face
up at y ≈ 417 µm. The bank-local cells already cluster near the pins.
The upper variants move the memory, DMA and service seed boxes to
y = 500–620 µm below the existing near I/O strip. The service and DMA
guides hold registers during global placement. Bank cells remain free.
The PE and switch seeds use 150 or 205 µm of top inset with area-sized
rows. The CRC guides and SRAM macros stay fixed.

Compare equal 1,420 × 496 µm fabric windows starting at x = 152 µm.
The bottom-control window starts at y = 124 µm and the upper-control
windows at y = 4 µm. PE and switch percentages measure the share of
each group's area within its window. All three runs had zero global
overflow and 19/22 PE neighbor pairs in order. Each is a single run
before timing repair, using the same timing check as the guide sweep.

| Guide | Interior support (µm²) | Peak (µm²) | PE | Switch | Wire (m) | Setup (ns) | Hold (ns) |
|---|---:|---:|---:|---:|---:|---:|---:|
| near (bottom) | 22,197 | 6,158 | 78.4% | 71.6% | 3.612 | +1.227 | −0.087 |
| upper | 7,756 | 3,081 | 83.8% | 95.4% | 3.623 | +0.984 | −0.072 |
| upper_deep | 7,278 | 2,585 | 83.4% | 95.6% | 3.657 | +0.945 | −0.057 |

![Bottom and upper control placements](GRID15_TOP_SUPPORT.png)

Generate the two added configs with `--support upper` and
`--support upper_deep`. Run the same placement and global route flow.

```sh
python3 "$study/support_report.py" "$MEMBERS" "$LEF" \
  "Bottom=$NEAR_DEF" "Upper=$UPPER_DEF" "Deep=$UPPER_DEEP_DEF" \
  --top-support Upper --top-support Deep --png top-support.png
```

## Timing the near layout with the program loaded

Use the `near` support guides above and a 20 ns clock. The existing
placement table reports the typical corner before repair. In the same
global routing database, the unconstrained switch network at the slow
corner had −9.660 ns setup slack. Its longest path crossed switches
10, 11 and 12, the main CRC connection block and switches 7, 8 and 9
on the way to a shifter. Keep all switch timing arcs when testing an
image. The configuration selects which paths are active.

The dual layout has 2,645 configuration latches. The STA reader now
includes the 279 extra latches for injection, CRC inputs and parameters
and shifter return paths. It also uses byte 392 for the word gate.
The shifter and main CRC parameter flops remain unconstrained.

For a baseline, start from the CTS checkpoint and run global routing.
Two experiments used the same checkpoint and three PVT corners.

* For the hold-only run, resume from the baseline global route at
  `OpenROAD.ResizerTimingPostGRT`. In a private copy of LibreLane's
  `rsz_timing_postgrt.tcl`, omit the two calls that pass `setup_args`
  to repair_timing. Retain the hold calls, placement and rerouting.
  Set GRT_RESIZER_HOLD_SLACK_MARGIN to 0.055 ns,
  GRT_RESIZER_SETUP_SLACK_MARGIN to 0.10 ns and GRT_RESIZER_RUN_GRT
  to true. No timing constraints were removed.
* For full repair, resume at `OpenROAD.ResizerTimingPostCTS` with
  PL_RESIZER_SETUP_SLACK_MARGIN set to 0.10 ns and
  GRT_RESIZER_SETUP_SLACK_MARGIN set to 0.15 ns. Keep both hold
  margins at 0.25 ns. The first global route follows CTS repair.
  Generate this configuration with
  `python3 "$study/crc_sites.py" "$BASE" sides --support near --timing-repair`.

The sweep covers 35 examples, 12 firmware images and the 58 recovered
LUT combinations. Each row gives the worst setup and hold slack across
105 images at the fast, typical and slow corners. These results use
global routing parasitics and the clk path group. They exclude extracted
signoff and the configuration strobe clock.

| Checkpoint | Wire | Overflow | Setup (ns) | Hold (ns) |
| --- | ---: | ---: | ---: | ---: |
| Hold repair and reroute | 3.664 m | 0 | +1.9499 | +0.0018 |
| First global route after CTS repair | 3.796 m | 0 | +2.9422 | +0.2094 |
| After post-route repair | 3.835 m | 0 | +3.6428 | +0.2145 |

At the last checkpoint the full set of **1,347 mapped images** passed
the same six checks per image with the same worst slack. Setup without
any program selected still missed by 0.8914 ns at the slow corner.
OpenROAD reported incomplete setup repair and missing pin routes during
intermediate parasitic estimation. The table uses independent checks
of the saved databases after rerouting. These estimates cannot certify
a new configuration or replace detailed routing and extraction.

To reproduce one measurement use the same LibreLane environment, PDK
mounts and script directory as the resizer. Set RSZ_ENV to that step's
`_env.tcl`, CHECK_ODB to the routed database and SCRIPTS_DIR to the
LibreLane scripts directory. NETLIST must contain the unchanged
configuration latch names and STEM is the image path without `.hex`.

```sh
python3 tools/sta/config_case.py "$NETLIST" "$STEM" case.tcl
PROGRAM="$PWD/case.tcl" openroad -exit -threads 8 \
  experiments/switch_grid/pe_area/routed_timing.tcl
```
