# The switch-grid fabric (exp/switch-grid)

This branch descends from exp/edge-io-c (rev D). It replaces the window
fabric's routing with a switch grid; nothing else changes (PEs, edge io,
word network, host interface). docs/SWITCH_FABRIC.md has the study that
chose it. Define `WINDOW_FABRIC` to build the window fabric from this branch
instead.

## Topology

```
A       A       A       A       A      A = PE, R = switch (8, at the interior
  \   /   \   /   \   /   \   /        intersections, today's window
    R ───── R ───── R ───── R          positions). R──R and R│R are
  / │ \   / │ \   / │ \   / │ \        switch-to-switch links: 3 tracks each
A   │   A   │   A   │   A   │   A      way horizontally, 2 vertically. Each
  \ │ /   \ │ /   \ │ /   \ │ /        A is wired only to the R's at its
    R ───── R ───── R ───── R          corners. No PE-to-PE link.
  /   \   /   \   /   \   /   \
A       A       A       A       A
```

Each switch is an FPGA-style switch block plus connection block:

- **Switch block:** one 5-bit mux per outgoing track. Its inputs are the
  locals of the switch's up-to-4 PEs and arriving tracks: straight on for
  E/W tracks, and E/W turning into N/S for vertical tracks. Turns are X then
  Y only.
- **Connection block:** 6 output muxes, each reading the locals and every
  arriving track. These outputs are all a PE sink can read from the switch.
- **A PE sink** selects among the connection-block outputs of its 1-4 corner
  switches and the edge io events. That is 18-36 entries, against up to 62
  for the window fabric.
- **No combinational loops by construction.** Tracks never turn back from
  N/S to E/W, connection-block outputs feed no switch, and PE locals are
  registered.

Configuration: switch g, slot s at cfg_top [528 + 80g + 5s) (mesh.v has the
slot map). The vector grows from 8208 to 8848 bits. The window-wire bits
[128, 288) are unused.

## Programs

There is no compiler support yet. `experiments/switch_grid/translate.py`
takes each compiled rev D program:

1. decodes its sinks;
2. re-routes every PE-to-PE connection over the switches at the same
   placement, with a negotiated-congestion router;
3. writes `experiments/grid_fabric/reorg/compiled{,_nibble}_sw`, contract
   `mesh_3x5_edgeio_d_sw`.

Each translated configuration is checked symbolically: every sink must
resolve to the same source as before.

**82/82 programs translate, usb included.**

## Results (2026-12-07)

| | Window fabric (rev D) | Switch grid |
|---|---|---|
| Programs routed at today's placement | 82/82 | 82/82 |
| Chip regression (Verilator, chip pins) | pass | 80/80 pass, ethernet_tx_coded included |
| Experimental programs | fast12, i3c fail | fail identically (same messages) |
| Synthesis: mesh | 407.1k µm² | 406.7k µm² |
| Synthesis: config store | 16.5k µm² | 26.1k µm² |
| Synthesis: total | 423.6k µm² | 432.8k µm² (+2.2%) |
| Reach | 3 x 3 neighbourhood + one col XOR 2 hop | any PE to any PE |

The negative control behaves as expected: a translated program run on the
window-fabric RTL fails.

Synthesis used the same flow for both: yosys with the CI liberty, mesh plus
config_store. The smaller sink muxes almost exactly pay for the switch
muxes; what remains is the extra configuration latches.

### First GDS (CI run 47871071008, 3ce99dd; window fabric 47d4602 for reference)

All jobs passed: gds, precheck and gl_test.

| | Window fabric (47d4602) | Switch grid (3ce99dd) |
|---|---|---|
| Standard-cell area | 643,370 µm² | 649,218 µm² (+0.9%) |
| Utilization | 0.614 | 0.619 |
| DRC / LVS / antenna | 0 / 0 / 0 | 0 / 0 / 0 |
| Setup, slow corner (unconfigured signoff) | +1.042 ns | **-5.421 ns** |
| Hold, fast corner | +0.255 ns | +0.245 ns |
| Max-slew violations | 9 (fixed in 2a67fd2) | 12 |
| **Configured STA, 53 programs, worst setup slow** | +4.396 ns (+3.384 at 2a67fd2) | **+2.921 ns (usb)** |
| Configured STA, worst hold fast | +0.255 ns | +0.245 ns |

- **Unconfigured setup is a false path.** The -5.4 ns path is unconfigured:
  it chains track muxes through several switches, a route no program's
  configuration selects. With each program's configuration applied
  (tools/sta/sweep.sh, configuration-store latches as constants), every one
  of the 53 programs meets timing.
  - The cost of the switch hops is about 1.5 ns at the worst program
    against the window fabric.
  - The unconfigured number still fails signoff as CI reports it. A release
    on this fabric needs either signoff constraints or a structure that
    bounds route length, such as a register every N hops.
- **The slew violations are long switch-mux nets.** The selectors of those
  muxes are configuration latches in config_store (bytes 102, 126 and
  others), which the placer puts near the host, away from the switches.
  Holding each switch's selectors near it, for example in a neighbouring
  PE tile, would shorten them.

## Design choices tried (experiments/switch_grid)

| Variant | Routes | Routing area (model) |
|---|---|---|
| 2 tracks per link, 4 PE outputs, sinks read every slot | 80/82 (usb needs re-placement) | +9% |
| Row 0 with 3 tracks and 6 outputs | 82/82 | +25% |
| Uniform 3 / 2 / 6, sinks read every slot | 82/82, but cell lists reach 68 entries (over the limit) | +40% |
| **Uniform 3 / 2 / 6, sinks read only the CB outputs (this branch)** | **82/82** | **+18%** |
| Classic CB straight off the channel, no CB muxes | 81/82 (usb nibble) | -1% |

cb_study.py compares the connection-block choices; translate.py is the
translator.

## Signoff, as FPGA fabrics do it (2026-12-08)

5ea169b's layout run (48018259241) had 0 max-slew violations, because the
merged packet-queue fix removed them. Its unconfigured slow setup was still
-2.84 ns, on chains of track muxes that no program builds. FPGA fabrics
are not signed off through every configuration. Their silicon is timed per
routing segment, and each design is then timed with its own configuration
by a timing-driven router and STA. Canal (Stanford) does the same with
delays on the edges of its routing graph. This branch now works the same
way:

1. **Signoff per hop.** Each track has a kept cell (`switch_track_buf.v`),
   and `mesh_chip.sdc` disables its A->X arc, so signoff times one switch
   hop at a time. Placement and routing (`mesh_chip_pnr.sdc`) still see the
   whole chains.
2. **Every program timed with its configuration, as a CI gate.** The gds
   workflow's `program_sta` job runs `tools/sta/sweep.sh` with
   `STA_GATE=1`. The cut alone would leave long routes untimed, as the old
   actor cut did (-12.5 ns found later). So this job must pass for every
   compiled program: setup and hold at all corners. It keeps the chains
   whole (`STA_SWITCH_CHAINS=full`).
3. **Exhaustive edge check and per-edge delays.** Every node of the
   routing graph has a kept cell (`fabric_tap.v` on the locals the switches
   read, on connection-block outputs and on each sink a tile reads; the
   track cells). The edge list comes from the compiler's `fabric_graph/`,
   the interconnect's single source, copied to `tools/sta/edges_sw.json`.
   `tools/sta/edges.sh` sets each edge's selector by case analysis and
   requires the path between the two cells. The edge exists in the layout
   if and only if that path does. It writes `delays.json` (ns per edge per
   corner) for a timing-driven router. 36 rounds cover 3,880 edges.
   36 sinks no tile reads have no cell: timers read 3 of 6, CRC 5 of 6.

Cost: about 250 buf_1 cells, and one or two buffer delays on each configured
route.

### Pad placement when rebuilding switch-grid images

On the layout from [run 49692584600](https://github.com/WilliamZhang20/protocol-emulator/actions/runs/49692584600),
the path from cell 10's shifter load flag through the run enable to
`uio_oe[0]` missed slow setup by 0.0195 ns in `jtag` and `uart_pair_tx`.
Both images now use edge unit 2 driver A for pad 0. Slow setup slack is
+3.1447 ns for both on that layout.

When regenerating these images, preserve this assignment or recheck
configured STA. To reproduce the move from unit 1 to the unused unit 2,
transfer bits 45:40 (driver A) and 63:52 (value and enable selectors)
of the 80-bit edge record, clearing the source fields. Preserve the input
events and driver B. Update both the hex image and the sparse configuration
writes in the load JSON. Edge records start at byte 996 with a 10-byte
stride. The host writes configuration byte i at address 4096 + i.
