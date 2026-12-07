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

Timing is measured by the GDS run and by the configured STA sweep per
program, not estimated here.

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
