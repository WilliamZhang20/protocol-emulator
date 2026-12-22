# Compression and SRAM port placement

## Scope

The control is 6deefde with the LUT_CASCADE configuration and all seven full timers. The RTL changes retain the existing bitstream layout, PE widths, DMA queue depths, bank grants and packet capacity. These measurements predate the logic and edge I/O PEak migration. The control used R0 SRAMs.

LibreLane synthesis reported 447,637 → 438,405 µm² of mapped standard cells (−2.06%). Cell count rose from 32,218 to 32,237. The macros are unchanged and excluded. This measures logic footprint before physical repair, with fixed die dimensions.

| Family | Grid indices | Isolated total before → after, µm² | Change |
|---|---|---:|---:|
| Logic | 0, 1, 2 | 50,205 → 49,425 | −1.55% |
| Timer | 3, 4, 5, 8, 11, 12, 14 | 117,634 → 118,224 | +0.50% |
| CRC | 6 | 26,894 → 25,934 | −3.57% |
| Shifter | 7, 9, 10, 13 | 101,918 → 101,039 | −0.86% |
| DMA and packet accounting | outside tiles | 33,205 → 32,720 | −1.46% |

Tile totals weight rounded isolated mappings for corners, edges and interior cells, including input selectors and local configuration. This isolates the effect of changing the PE connection block. Placement and whole-chip synthesis can change the results. The three edge I/O units were unchanged.

The shifter, timer and CRC cores already use the generated architecture flow. Logic uses the packed cascade. None has a demonstrated area minimum. Narrowing the full timers or changing available routes requires a separate workload and mapping study. In this experiment all 15 tiles keep their original capabilities.

## Design changes

* The eight switches decode banks of four candidate bits. The PE input selectors decode banks of eight. Each local bank comparison serves all the lanes in its bank. Existing graph nodes, selector indices and invalid-input zeros are preserved.
* The word network ignores impossible ready paths and skips collision checks between disjoint reach lists. The slim gate takes data directly from RX and retains its valid check.
* For depth two the write pointer is the read pointer XOR occupancy parity. Synthesis discards the redundant pointer in each reader and writer. Generic depths retain the explicit pointer.
* Packet position equals bytes committed plus occupancy growth since the last start. A two-bit snapshot of the occupancy immediately after a start replaces an eleven-bit accepted-byte counter. A busy start still resets accounting while the writer continues. The signed adjustment for the next packet end ranges from −1 to 3.

A separate Yosys screening flow reported 429,064 → 420,912 µm². Keeping the original selector just on timers grew the latter to 422,077, just on narrow cells to 423,258, and on both to 422,906. The same selector throughout the grid won that screen.

## Why a strip has a cost

The final CI placement grouped word configuration, the skid buffer and compare logic toward the bottom, packet storage in the middle, and writer descriptors closer to the host. The gray color covers multiple owners inferred by connectivity. Packing all this logic along one line makes the connections to the host, SRAMs and four shifters compete for routing capacity.

The first global placement of the compressed design attributed 43,250 µm² to the service group in the thin experiment. Even at 55% utilization that needs about 60 µm over a 1,300 µm width before adding other groups. The current switches route single bits. They can share selector decoding locally. They cannot store packet descriptors or transport a handshaked byte without added state, bandwidth or cycles.

In the table below, central area uses x 490–900 µm inside the y 124–620 µm PE band. Height is the area-weighted 90th minus 10th percentile of support-cell y origins there. Total support covers x 153–1571 µm across the same band. Unknown, repair and physical-only cells are excluded. Ownership is approximate. A narrow band can still contain a lot of logic, and moving some logic outward can leave a tall residual distribution.

The strip experiments held selected sequential cells during global placement only. The baseline kept existing PE, switch, FIFO and edge guidance. In packet, packet state starts at the top. In words, word and skid state start at the bottom. Splitstate combines those. Spread additionally moves host descriptors to the top right. The flip and middle variants change only the SRAM floorplan. The spread suffix applies distributed guidance to that floorplan.

| Layout | PE ρ | Peak switch offset µm | Central height µm | Central area µm² | Grid support µm² | Overflow | GRT seconds | Setup ns | Hold ns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 6deefde baseline | 0.7194 | 111 | 374 | 33,180 | 57,676 | 85 | 52 | −3.823 | 0.238 |
| Compressed | 0.7081 | 83 | 306 | 31,603 | 55,796 | 106 | 50 | −0.889 | 0.219 |
| Packet | 0.7040 | 95 | 306 | 31,531 | 54,744 | 114 | 58 | −0.967 | 0.136 |
| Words | 0.7205 | 106 | 318 | 24,817 | 48,521 | 135 | 116 | −1.054 | 0.238 |
| Splitstate | 0.7132 | 106 | 386 | 22,760 | 48,533 | 175 | 136 | 0.038 | 0.209 |
| Spread | 0.7452 | 67 | 325 | 7,292 | 35,575 | 714 | 642 | −0.323 | 0.136 |
| Thin, 60 µm | 0.6688 | 229 | 442 | 16,281 | 33,445 | — | >720 | — | — |
| Bottom, 108 µm | 0.6940 | 203 | 450 | 16,821 | 34,189 | — | >720 | — | — |
| Flip | 0.7018 | 106 | 329 | 28,381 | 52,558 | 71 | 143 | 0.265 | 0.209 |
| Middle | 0.6956 | 101 | 310 | 31,757 | 54,730 | 95 | 93 | −0.126 | 0.223 |
| Flip + spread | 0.7130 | 98 | 231 | 6,044 | 34,419 | 465 | 888 | −0.747 | 0.092 |
| Middle + spread | 0.7334 | 89 | 276 | 7,347 | 34,423 | 293 | 792 | 0.183 | 0.144 |

Global routing (GRT) is the first pass before repair. Setup and hold are the slow and fast corner minima using global-route estimates. The two forced strips were stopped after 12 minutes at this step. Placement metrics use the post-CTS state in those cases.

The flip with distributed anchors cleared all named packet, descriptor and skid registers from the grid. It left 40 of 44 active address and all 20 arbitration registers in the grid. The gain in central area came with four times the overflow of the compressed control. Use the flip as the starting point for soft placement trials.

## SRAM orientation and latency

Both SRAMs are 146.88 × 336.46 µm. In the standard orientation, the functional pins are on the bottom edge and the manual placement generator keeps the input flops, hold chains, output buffers and clock buffer close to the pins. MX reflects the SRAM vertically and preserves the order along x. The trial mirrors routing obstructions and moves both pin-cell groups onto legal rows above the pins. Both mirrored floorplans passed VPWR and VGND connectivity after Project.ExtendPowerStripes.

| Orientation | Pin y µm | Register to SRAM input flop ns | Read through output buffer ns | Register input setup slack ns | Read setup slack ns |
|---|---:|---:|---:|---:|---:|
| Original | 81.00 | 7.425 | 10.752 | 12.026 | 8.657 |
| MX in place | 417.46 | 7.075 | 10.578 | 12.308 | 8.732 |
| MX near midpoint | 355.50 | 7.131 | 10.592 | 12.343 | 8.805 |

Slow-corner global-route estimates use the worst slack path per group. Data delay subtracts launch clock arrival from data arrival. The endpoints can differ across layouts. The path to the input register includes arbitration, and the read path includes SRAM access. The input table excludes top-level inputs such as ena. Including those paths, worst input setup slack is 9.904, 9.575 and 10.797 ns respectively. These improvements leave the two-cycle read protocol unchanged. Clock routing, switch locality and fabric timing matter more for overall throughput in this experiment.

## Reproduction

From the repository root, set LIB to the IHP sg13cmos5l typical 1.20 V 25 C Liberty file.

```sh
D=experiments/switch_grid/dma_placement
make lint cascade-check gds-config-check stream-test peak-check
bash "$D/check_compression.sh" 6deefde
bash "$D/throughput.sh"
bash "$D/area.sh" "$LIB" 6deefde
bash "$D/area.sh" "$LIB"
python3 experiments/switch_grid/pe_area/connection_area.py "$LIB" 6deefde
make -C test SIM=verilator LUT_CASCADE=1
```

The selector proofs compare all 25 switch inputs for every five-bit select, plus 6- and 8-sink PE variants. Both word-network modes compare architectural state and outputs while excluding internal idle data and reach decodes. The accounting SAT check proves the arithmetic invariants for a legal single step. The simulation compares actual packet outputs and write counts under contention across 7,000 cycles, including restarts at all FIFO occupancies. A separate whole-chip ABC equivalence attempt hit the 210-second timeout. It provided no whole-chip proof.

In a disposable LibreLane 3.1.0.dev3 sandbox, use the merged configuration as src/config_current.json. Run mirror.py and then strips.py with this path as the argument. Start the two MX cases at OpenROAD.Floorplan from the compressed synthesis pre-PNR STA state. Start placement variations at Project.MeshRegions from the corresponding floorplan's Odb.AddRoutingObstructions state. Stop at OpenROAD.GlobalRouting. Use score.py and interior.py as in ARCHITECTURE.md. Stage numbers are 20/22 for post-CTS/global route from MeshRegions, 32/34 from Floorplan. Copy rsta.sh and route_sta.tcl to the sandbox, set PDK_ROOT and LIBRELANE_IMAGE, and run `bash rsta.sh TAG STAGE` there. Check for all 42 SRAM input registers and 16 output buffers.

These are local screens. They exclude global-route timing repair, detailed routing, extracted STA, gate-level simulation and GDS signoff. For this historical comparison start from the 6deefde physical configuration. The updated placement generator targets MX.

## Five-family PEak build

The logic and edge I/O migration adds 752 µm² to the preceding compressed netlist. Standard-cell area is 439,156 µm², down 8,481 µm² (1.89%) from 6deefde. Isolated logic core mapping changed from 5,797 to 5,668 µm². The I/O event core changed from 3,004 to 3,048 µm². The whole-chip remap also changes logic sharing. The input selector comparison above isolates the previous change and should not be added to these numbers.

All five new trials use the same synthesized database and the MX orientation at y = 81 µm. Run `soft.py PATH/TO/config_flip.json` on the merged configuration with original FIFO-only DMA anchors. Existing PE and switch guidance stays in place. The scripts run locally as independent comparisons. The GDS workflow still builds the entire chip in one job.

| Seed choice | PE ρ | Peak switch offset µm | Central height µm | Central area µm² | Grid support µm² | Overflow | GRT seconds | Setup ns | Hold ns |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Flip, existing seeds | 0.7195 | 86 | 306 | 27,247 | 54,437 | 92 | 95 | 0.034 | 0.230 |
| Soft, separated groups | 0.7330 | 90 | 306 | 28,722 | 54,673 | 110 | 148 | 0.167 | 0.240 |
| Packet head held | 0.7299 | 83 | 295 | 29,538 | 56,268 | 108 | 103 | −1.635 | 0.214 |
| Near, groups toward center | 0.7289 | 86 | 310 | 28,793 | 54,604 | 65 | 52 | −1.087 | 0.180 |
| Bank logic near ports | 0.7267 | 88 | 306 | 26,512 | 53,390 | 84 | 102 | −0.914 | 0.234 |

Soft places packet and descriptor state near the upper edge and word-network state near the lower edge as an initial hint. Near moves the hints closer to their destinations. Only the packet-head trial adds temporary sequential anchors. The portside trial moves bank seeds toward the north-facing pins. No soft trial achieved the empty center. The hard constraints that shifted the most support cells had also slowed routing substantially.

### Relative PE sizes

All seven timers use LIVE=0 and RESYNC=2. The isolated core column uses the single module as top with its tile parameters (TILE_LINES=1 for the shifter). The isolated tile column includes connection blocks and configuration, weights the corner, edge and interior counts, and allows synthesis to remove unused functionality. Core and tile measurements are independent mappings. The placed columns include connected cells attributed by `tools/locality/measure.py`, including repair buffers, at global routing on the five-family flip run. They measure cell area, excluding wire metal.

| Family | Count | Standalone core µm² | Isolated tile mean µm² | Placed mean µm² | Placed group µm² |
|---|---:|---:|---:|---:|---:|
| Logic | 3 | 5,668 | 16,531 | 19,845 | 59,534 |
| Timer | 7 | 15,501 | 16,889 | 20,890 | 146,230 |
| Shifter | 4 | 33,854 | 25,260 | 34,278 | 137,110 |
| CRC | 1 | 25,620 | 25,934 | 34,403 | 34,403 |

Three separate edge I/O units each map to 3,048 µm² as standalone cores. They are outside the fifteen grid tiles. A 10% reduction in the timer group would save roughly the area of a 10.7% reduction in the shifter group if the rest of the mapping stayed constant.

### Moving the grid down

For reproduction apply `top.patch` to a scratch copy of the mesh placement plugin. Run `lower.py PATH/TO/config_soft.json` after generating soft seeds. The top inset affects PE slots and the eight junctions during seeding. It imposes no permanent fence. The two anchored cases also hold packet and descriptor registers during global placement.

| Top inset µm | Extra anchors | Mean top row y µm | PE ρ | Max offset µm | Central height µm | Central µm² | Grid support µm² | Overflow | GRT seconds | Setup ns |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0, simple flip | None | 574 | 0.7195 | 86 | 306 | 27,247 | 54,437 | 92 | 95 | 0.034 |
| 80 | None | 574 | 0.7242 | 95 | 321 | 31,877 | 55,646 | 68 | 53 | −0.999 |
| 80 | Packet, descriptors | 550 | 0.7150 | 119 | 416 | 15,608 | 46,501 | 155 | 269 | −1.151 |
| 120 | Packet, descriptors | 551 | 0.7066 | 135 | 340 | 11,990 | 44,153 | 153 | 193 | −0.208 |

The 120 µm case cut central support area 56% compared with the simple flip. Total support in the PE band fell 19%, the vertical span grew 34 µm and peak switch offset increased 49 µm. The initial empty band fills during placement. Retain the simple flip. See [the proposed DMA partition](ARCHITECTURE.md#interface-row-and-bank-placement) for an alternative to adding placement restrictions.

### Routed comparison

Both local replays completed the routing DRC checker with zero violations, reached zero antenna violations and passed the DEF power stripe check using the pinned PDK. The SRAM timing arcs appear in the extracted reports through the macro Liberty models. The flow warns that macro-internal parasitics are unavailable for netlist timing. The standard cells use extracted interconnect. Setup and hold are the worst over nominal, fast and slow at 20 ns.

| Layout | Routed PE ρ | Mean / max switch offset µm | Central µm² | Grid support µm² | Detailed routing | Setup ns | Hold ns |
|---|---:|---:|---:|---:|---:|---:|---:|
| Flip | 0.7235 | 61 / 83 | 27,379 | 54,565 | 5m45s | 3.120 | 0.256 |
| Near | 0.7305 | 62 / 83 | 28,562 | 54,238 | 5m24s | 1.856 | 0.167 |

Near took 20m41s from antenna checking through the routing DRC check, compared with 17m15s for Flip, despite its faster first global route. These local timings exclude synthesis, placement and final signoff. All three pin-level RTL regression tests passed in 1,429 s on the five-family build. The [CRC alternatives](../pe_area/CRC.md) are separate experiments.

Electrical limits remain open. Flip has two slow-corner slew violations at `_34962_/Y` and switch 1 slot 1 track cell input A (3.170 and 3.178 ns against 2.507 ns), and fanouts of 14 and 9 on wire4310/X and fanout4163/X against 8. Near exceeds 0.300 pF at fanout1510/X and edge configuration byte 5 bit 2 latch Q. Its fanout4214/X, fanout3942/X and fanout4890/X have 13, 9 and 9 loads. The generated net names are specific to this mapping. Neither screen establishes GDS signoff, LVS, gate-level simulation or a CI time guarantee.

### Combined release and electrical repair

The build at `732cd73` includes the smaller CRC and PEak SRAM scheduler. The standard-cell area is 436,522 µm² before placement, 2.48% below `6deefde`. The simple MX placement completed its first global route in 46 s with overflow 65. A second placement held packet and descriptor registers near the host. Central support fell from 29,595 to 12,543 µm² but the peak switch offset increased from 91 to 123 µm and slow setup slack fell to −0.175 ns. The release keeps the simple MX placement and all PE and switch guides.

The routed fanout errors were introduced by antenna diodes. Comparing the DEF before and after detailed routing showed extra loads of one, one and five on the affected nets. The additional capacitance violation was an input buffer with one sink and a routing detour around SRAM. The fanout limit stays at eight.

`Project.LateRepair` runs after detailed routing and before the antenna and router DRC checks. It repairs the new loads, strengthens input buffers, and restores horizontal mirroring when cells remain in their rows. It compares terminal membership, position, orientation and cell type to invalidate affected wires. `Project.LateRoute` uses the existing clock spacing rule. In a local replay, preserving horizontal mirroring cut the invalidated wire count from 31,976 to 40. Four buffers were inserted and 18 existing input drivers were upsized. The two steps took about 60 seconds combined on 48 threads. CI duration depends on runner resources.

| Detailed route | PE ρ | Max switch offset µm | Worst setup ns | Worst hold ns | Slew | Fanout | Cap |
|---|---:|---:|---:|---:|---:|---:|---:|
| Before late repair | 0.7056 | 91 | 2.730 | 0.254 | 0 | 3 | 1 |
| After late repair | 0.7053 | 91 | 2.797 | 0.254 | 0 | 0 | 0 |

Run `python3 experiments/switch_grid/dma_placement/check_electrical.py RUN_DIR` after extracted STA. The check reads each configured corner separately. Both layouts passed router DRC and antenna checks. The corrected layout also passed the SRAM stripe connectivity check with the pinned PDK. The local replay ends at extracted STA. GDS, LVS, precheck and configured program timing run in CI.
